"""합성 ETF 자료를 사용하는 오프라인 회귀 검사. 외부 호출과 모델 추론은 차단한다."""
from copy import deepcopy
import csv
from datetime import datetime
import json
import os
from pathlib import Path
import socket
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from data_paths import DEMO
from topic_match import matches_topic, topic_terms
from source_evidence import ArticleDeduplicator, headline_key

HERE = Path(__file__).resolve().parent
REQUEST = dict(question="금리 인하 나스닥 QQQ ETF",
               news_as_of="2026-12-03T21:00:00Z", as_of="2026-12-11T22:00:00Z")


def load_pipeline():
    notebook = json.loads((HERE / "LangGraph.ipynb").read_text(encoding="utf8"))
    ns = {"__name__": "rag_check"}
    for cell in notebook["cells"]:
        tags = cell.get("metadata", {}).get("tags", [])
        if cell["cell_type"] != "code" or set(tags) & {"example", "export"}:
            continue
        exec(compile("".join(cell["source"]), "cell_" + cell["id"], "exec"), ns)
        if "settings" in tags:
            ns["USE_BGE"] = False
            cfg = ns["CFG"]
            cfg.use_naver = cfg.use_dense = cfg.use_llm = cfg.use_macro = False
            cfg.embedding_backend = cfg.reranker_backend = "disabled"
    return ns


class Regression(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cwd = Path.cwd()
        os.chdir(HERE)
        cls.addClassCleanup(os.chdir, cwd)
        cls.network = []
        for obj, method in [(socket, "getaddrinfo"), (socket, "create_connection"),
                            (socket.socket, "connect"), (socket.socket, "connect_ex")]:
            guard = patch.object(obj, method, side_effect=AssertionError("network disabled"))
            cls.network.append(guard.start())
            cls.addClassCleanup(guard.stop)
        with patch("data_paths.get_analysis_dir", return_value=DEMO):
            cls.ns = load_pipeline()
        # 합성 CSV는 링크가 비어 있다. 테스트 안에서만 출처별 식별자를 부여한다.
        for index, doc in enumerate(cls.ns["LOCAL_DOCS"]):
            doc.metadata["url"] = f"https://example.invalid/fixture/{index}"
        cls.q = cls.ns["ask"](**REQUEST)

    @classmethod
    def tearDownClass(cls):
        for method in cls.network:
            method.assert_not_called()

    def test_state_and_times(self):
        q = self.q
        keys = {"price_reactions", "macro_context", "etf_profile", "news_impact_analysis",
                "consistency_score", "consistency_comment"}
        self.assertTrue(keys.issubset(q))
        self.assertEqual(q["etf_profile"]["ticker"], "QQQ")
        self.assertEqual(q["macro_context"], {})
        self.assertIsNone(q["consistency_score"])
        self.assertIn(q["historical_block"], q["final_answer"])
        count = len(q["fused_hits"])
        self.assertLessEqual(count, 80)
        self.assertEqual(len({h["url"] for h in q["fused_hits"]}), count)
        self.assertTrue(all(matches_topic(h["text"], topic_terms(REQUEST["question"]))
                            for h in q["fused_hits"]))
        self.assertEqual(len(q["reranked_hits"]), 12)
        for stage in ("bm25_hits", "fused_hits", "reranked_hits"):
            self.assertEqual(len({headline_key(h) for h in q[stage]}), len(q[stage]))
        self.assertTrue(all(datetime.fromisoformat(h["date"]) <= datetime.fromisoformat(q["news_as_of"])
                            for h in q["fused_hits"]))
        self.assertEqual(q["matched_etfs"], ["QQQ"])
        self.assertIn(q["news_impact_analysis"], q["final_answer"])

    def test_syndicated_story_backfills_next_hit(self):
        documents = self.ns["LOCAL_DOCS"]
        headline = self.q["reranked_hits"][0]["title"]
        first = next(doc for doc in documents if doc.metadata["title"] == headline)
        second = deepcopy(first)
        second.metadata["url"] = "https://example.invalid/reprint"
        copies = [first, second]
        with patch.dict(self.ns, LOCAL_DOCS=copies + [d for d in documents if d is not first]):
            preview = self.ns["ask"](**REQUEST)["reranked_hits"]
        self.assertEqual(len(preview), 12)
        self.assertEqual(len({headline_key(h) for h in preview}), 12)
        self.assertEqual(sum(h["title"] == headline for h in preview), 1)
        self.assertTrue(all(matches_topic(h["text"], topic_terms(REQUEST["question"])) for h in preview))
        other = next(d for d in documents if d.metadata["title"] != headline)
        ranked = [(copies[0], 1.), (copies[1], .95), (other, .9)]
        unique = list(self.ns["_unique_docs"](ranked, 2, set()))
        self.assertEqual(unique, [ranked[0], ranked[2]])
        hits = [self.ns["_doc_to_hit"](doc, score, "bm25") for doc, score in ranked]
        state = {"bm25_hits": [hits[0], hits[2]], "dense_hits": [hits[1]]}
        with patch.object(self.ns["CFG"], "ensemble_topN", 2):
            fused = self.ns["fuse_results"](state)["fused_hits"]
        self.assertEqual([h["title"] for h in fused], [headline, other.metadata["title"]])

    def test_headlines_follow_new_york_day_and_preserve_market_signs(self):
        seen = ArticleDeduplicator()
        def accept(url, title, hour):
            return seen.accept({"url": url, "title": title, "date": hour + ":00:00Z"})
        self.assertTrue(accept("a", "나스닥…0.64%↓", "2024-11-14T23"))
        self.assertFalse(accept("b", "나스닥 ... 0.64%↓", "2024-11-15T01"))
        self.assertTrue(accept("c", "나스닥…0.64%↓", "2024-11-15T05"))
        self.assertTrue(accept("d", "나스닥…0.64%↑", "2024-11-15T05"))
        self.assertFalse(accept("d", "다른 제목", "2024-11-15T05"))
        self.assertTrue(accept("e", "", "2024-11-15T05"))
        self.assertTrue(accept("f", "", "2024-11-15T05"))

    def test_price_and_history_against_csv(self):
        stats = self.q["etf_stats"]["QQQ"]
        with (DEMO / "price_long_3y.csv").open(encoding="utf-8-sig") as fh:
            prices = {r["date_kst"]: float(r["adj_close"]) for r in csv.DictReader(fh) if r["ticker"] == "QQQ"}
        start, end = stats["current_window"]
        self.assertAlmostEqual(stats["current_change"], (prices[end] / prices[start] - 1) * 100)
        self.assertEqual(sorted(prices).index(end) - sorted(prices).index(start), 3)
        self.assertTrue(stats["historical_evidence"])
        for item in stats["historical_evidence"]:
            self.assertLessEqual(datetime.fromisoformat(item["end_close_at"]), datetime.fromisoformat(stats["event_at"]))
            self.assertTrue(item["sources"])

    def test_ticker_alias_and_headline_priority(self):
        state = self.ns["init_today"]({**REQUEST, "question": "QQQ"})
        hits = self.ns["retrieve_bm25"](state)["bm25_hits"]
        self.assertTrue(hits)
        self.assertTrue(all("QQQ" in self.ns["extract_etfs_from_text"](h["text"]) for h in hits))
        state["reranked_hits"] = [
            {"date": "2025-11-05T12:00:00Z", "title": "비트코인", "text": "나스닥도 언급"},
            {"date": "2025-11-04T12:00:00Z", "title": "나스닥 상승", "text": "나스닥"},
        ]
        with patch.dict(self.ns, find_similar_news=lambda *a, **kw: []):
            result = self.ns["attach_price_context"](state)
        self.assertEqual(result["etf_stats"]["QQQ"]["event_sources"][0]["title"], "나스닥 상승")

    def test_today_cannot_use_archive_or_previous_query(self):
        q = self.ns["ask"]("오늘 경제 뉴스와 영향받을만한 ETF 알려줘", as_of="2026-12-12T09:00:00+09:00")
        self.assertEqual(q["reranked_hits"], [])
        self.assertEqual(q["price_reactions"], [])
        self.assertEqual(q["etf_stats"], {})
        self.assertEqual(q["web_status"], "disabled")
        self.assertNotIn("QQQ", q["final_answer"])
        with self.assertRaises(ValueError):
            self.ns["ask"]("QQQ", as_of="2025-10-01", news_as_of="2025-10-02")

    def test_rewrite_and_bge_scores(self):
        n = len(self.q["fused_hits"])
        def scores(pairs, **kwargs):
            self.assertEqual(len(pairs), n)
            self.assertTrue(all(query == "다시 쓴 질문" for query, _ in pairs))
            return {k: list(range(n)) for k in ("dense", "sparse", "colbert", "sparse+dense", "colbert+sparse+dense")}
        state = {**self.q, "rewritten_question": "다시 쓴 질문"}
        with patch.dict(self.ns, bge_m3=SimpleNamespace(compute_score=scores)):
            result = self.ns["rerank_results"](state)
        self.assertEqual([r["rerank_score"] for r in result["reranked_hits"]], list(reversed(range(n)))[:12])
        with self.assertRaises(ValueError):
            self.ns["bge_score_list"]({"colbert+sparse+dense": [1]}, 80)

    def test_topic_gate_and_metals_in_pipeline(self):
        for query in ("QQQ 분배금", "QQQ 금리 동결", "QQQ 화성탐사선 착륙"):
            q = self.ns["ask"](**{**REQUEST, "question": query})
            self.assertFalse(q["reranked_hits"])
            self.assertFalse(q["price_reactions"])
        for query, ticker in (("금 뉴스", "GLD"), ("은 뉴스", "SLV")):
            q = self.ns["ask"](**{**REQUEST, "question": query})
            self.assertEqual(q["matched_etfs"], [ticker])
        self.assertNotIn("GLD", self.ns["extract_etfs_from_text"]("최근 국제금융동향"))

    def test_rrf_and_cutoff(self):
        def hit(url):
            return {"url": url, "score": 1.}
        state = {"dense_hits": [hit("a"), hit("b")], "bm25_hits": [hit("b"), hit("b"), hit("c")]}
        with patch.object(self.ns["CFG"], "ensemble_topN", 1), patch.object(self.ns["CFG"], "rrf_k", 2):
            hits = self.ns["fuse_results"](state)["fused_hits"]
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["url"], "b")
        self.assertAlmostEqual(hits[0]["score"], 1/3 + 1/4)

    def test_web_failures_are_distinct_and_redacted(self):
        def error(**kw):
            raise RuntimeError("never_log_this")
        api = self.ns["retrieve_web"]
        with patch.object(self.ns["CFG"], "use_naver", True):
            with patch.dict(self.ns, _naver_news_search=error):
                result = api(self.q)
                self.assertEqual(result, {"web_hits": [], "web_status": "error_RuntimeError"})
            with patch.dict(self.ns, _naver_news_search=lambda **kw: {"items": []}):
                self.assertEqual(api(self.q)["web_status"], "empty_response")
            with patch.dict(os.environ, {"NAVER_CLIENT_ID": "", "NAVER_CLIENT_SECRET": ""}):
                self.assertEqual(api(self.q)["web_status"], "missing_credentials")

    def test_report_without_today_and_logs(self):
        state = dict(self.q)
        expected_day = state.pop("today")
        with tempfile.TemporaryDirectory() as folder:
            report = Path(self.ns["save_report_md"](state, out_dir=folder)).read_text(encoding="utf8")
            self.assertIn(state["news_as_of"], report)
            self.assertIn(state["etf_stats"]["QQQ"]["event_sources"][0]["url"], report)
            self.assertIn(expected_day, report)
            logs = self.ns["save_run_logs"](state, out_dir=folder)
            meta = json.loads(Path(logs["meta_json"]).read_text(encoding="utf8"))
            self.assertEqual(meta["config"]["fusion_method"], "rrf")
            self.assertEqual(meta["counts"]["reranked"], 12)


if __name__ == "__main__":
    unittest.main(verbosity=2)
