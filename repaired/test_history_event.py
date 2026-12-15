"""Offline title and excerpt checks across BM25, FAISS, the graph and the local API."""
from contextlib import chdir
from importlib.util import find_spec
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import app
from data_paths import DEMO as ARCHIVE
from history_event import history_event, resolve_history_event
from history_rank import rank_history
from rate_events import classify_event


MEMBERSHIP = {"id": "nasdaq_membership", "label": "나스닥100 구성 종목 변경"}
MARKET = "QQQ 나스닥 마감"
GAIN = "나스닥은 2% 올랐다"
LOSS = "나스닥은 3% 하락했다"
RATE_BODY = GAIN + ". 연준 금리 인하 기대"


class HeadlineEvents(unittest.TestCase):
    def test_turns_and_replay_cache_isolation(self):
        title = "다우 급락 딛고 반등…나스닥 1.4% 하락"
        for enabled, expected in [(True, "dow_up"), (False, "dow_down"), (True, "dow_up")]:
            self.assertEqual(history_event(title, "DIA", turns=enabled)["id"], expected)
            self.assertEqual(resolve_history_event(title, "", "QQQ", turns=enabled)["id"], "nasdaq_down")
        self.assertIsNone(resolve_history_event(title, "", "DIA", {"kind": "expected"}))
        self.assertEqual(history_event("미국 CPI 발표, " + title, "DIA")["id"], "cpi")

    def test_turns_and_exact_evidence(self):
        path = Path(__file__).parent / "evaluation" / "event_turn_cases.json"
        for ticker, title, body, expected, basis in json.loads(path.read_text(encoding="utf8")):
            with self.subTest(ticker=ticker, title=title, body=body):
                event = resolve_history_event(title, title + "\n\n" + body, ticker)
                self.assertEqual(event, resolve_history_event(title, body, ticker))
                self.assertEqual((event or {}).get("id"), expected)
                self.assertEqual(event.get("basis", "title") if event else None, basis)
                if basis == "excerpt":
                    self.assertTrue(event["evidence"])
                    self.assertIn(event["evidence"], body)
                else:
                    self.assertEqual(event, history_event(title, ticker))

    def test_reversal_comparison_uses_new_direction(self):
        from history_event import matches_history_event
        title = "다우 급락 딛고 반등…나스닥 1.4% 하락"
        for check, match in [("다우 상승", True), ("다우 하락", False)]:
            ref = history_event(check, "DIA")
            self.assertEqual(matches_history_event(title, title, "DIA", None, ref), match)
            self.assertEqual(matches_history_event(check, check, "DIA", None, history_event(title, "DIA")), match)

    def test_market_headlines(self):
        path = Path(__file__).parent / "evaluation" / "event_development_cases.json"
        for symbol, title, expected in json.loads(path.read_text(encoding="utf8")):
            with self.subTest(ticker=symbol, title=title):
                self.assertEqual((history_event(title, symbol) or {}).get("id"), expected)

    def test_normalization_and_scope(self):
        self.assertEqual(history_event("나스닥１００  지수\t신규 편입", "qqq"), MEMBERSHIP)
        self.assertEqual(history_event("미국 ＣＰＩ 발표", "QQQ")["id"], "cpi")
        self.assertEqual(history_event("US CPI release", "QQQ")["id"], "cpi")
        self.assertEqual(history_event("국제유가 급락", "XLE")["id"], "oil_down")
        self.assertNotEqual(history_event("국제유가 급등", "XLE"), history_event("국제유가 급락", "XLE"))
        self.assertIsNone(history_event("QQQ 나스닥 반등", "QQQ"))
        self.assertIsNone(history_event("", "QQQ"))
        self.assertIsNone(history_event(None, None))

    def test_rate_class_has_priority_even_if_only_in_the_excerpt(self):
        headline = "미국 CPI 발표"
        rate = classify_event(headline, "연준 금리 인하 기대")
        self.assertEqual(rate["kind"], "expected")
        self.assertIsNone(history_event(headline, "QQQ", rate))
        self.assertIsNone(resolve_history_event(headline, RATE_BODY, "QQQ", rate))
        self.assertIsNone(resolve_history_event(MARKET, GAIN, "QQQ", rate))
        self.assertIsNone(resolve_history_event(MARKET, RATE_BODY, "QQQ"))

    def test_excerpt_cases_and_title_priority(self):
        folder = Path(__file__).parent / "evaluation"
        files = ["event_excerpt_cases.json", "event_excerpt_cases18.json",
                 "event_excerpt_cases19.json", "event_excerpt_cases20.json"]
        cases = [row for name in files for row in json.loads((folder / name).read_text(encoding="utf8"))]
        for ticker, title, body, expected, basis in cases:
            with self.subTest(ticker=ticker, title=title, body=body):
                event = resolve_history_event(title, body, ticker)
                self.assertEqual(resolve_history_event(title, title + "\n\n" + body, ticker), event)
                self.assertEqual((event or {}).get("id"), expected)
                self.assertEqual(event.get("basis", "title") if event else None, basis)
                if basis == "excerpt":
                    self.assertIsNone(history_event(title, ticker))
                    self.assertTrue(event["evidence"])
                    self.assertIn(event["evidence"], body)
                else:
                    self.assertEqual(event, history_event(title, ticker))
                    self.assertNotIn("evidence", event or {})

    def test_same_headline_different_excerpts(self):
        for body, expected in [(GAIN, "nasdaq_up"), (LOSS, "nasdaq_down"), (GAIN, "nasdaq_up")]:
            with self.subTest(body=body):
                event = resolve_history_event(MARKET, body + ".", "QQQ")
                self.assertEqual(event["id"], expected)
                self.assertEqual(event["evidence"], body)

    def test_mixed_assets(self):
        title = "금값과 은값 마감 시세"
        body = "금값이 1% 올랐으며 은값은 2% 내렸다."
        self.assertEqual(resolve_history_event(title, body, "GLD")["id"], "gold_up")
        self.assertEqual(resolve_history_event(title, body, "SLV")["id"], "silver_down")

    def test_opposite_directions_in_either_order(self):
        assets = {
            "GLD": ("금값은", "gold"), "SLV": ("은값은", "silver"),
            "XLE": ("국제 유가는", "oil"), "BITO": ("비트코인은", "bitcoin"),
            "SPY": ("S&P500은", "sp500"), "DIA": ("다우는", "dow"), "QQQ": ("나스닥은", "nasdaq")
        }
        for left, (a, first) in assets.items():
            for right, (b, second) in assets.items():
                if left == right:
                    continue
                title = f"{a[:-1]} 및 {b[:-1]} 시세"
                for x, y, dx, dy in [("올랐지만", "내렸다", "up", "down"),
                                     ("하락했지만", "상승했다", "down", "up")]:
                    head, tail = f"{a} 1% {x}", f"{b} 2% {y}"
                    body = f"{head}, {tail}."
                    for code, expected, proof in [(left, f"{first}_{dx}", head),
                                                  (right, f"{second}_{dy}", tail)]:
                        with self.subTest(body=body, ticker=code):
                            event = resolve_history_event(title, body, code)
                            self.assertIsNotNone(event)
                            self.assertEqual((event["id"], event["evidence"]), (expected, proof))

    def test_multi_asset_evidence_and_history_selection(self):
        from history_event import matches_history_event
        title = "QQQ 나스닥과 SPY S&P500 거래 동향"
        body = "나스닥은 1% 올랐지만 S&P500은 0.5% 하락했다."
        for ticker, proof, up in [("QQQ", "나스닥은 1% 올랐지만", True),
                                  ("SPY", "S&P500은 0.5% 하락했다", False)]:
            event = resolve_history_event(title, body, ticker)
            self.assertEqual(event["evidence"], proof)
            for direction, expected in [("올랐다", up), ("내렸다", not up)]:
                past = f"나스닥과 S&P500이 모두 {direction}."
                self.assertEqual(matches_history_event(title, past, ticker, None, event), expected)

    def test_first_sentence_and_unicode_boundary(self):
        full_lead = "📈" * (240 - len(GAIN)) + GAIN
        self.assertEqual(resolve_history_event(MARKET, full_lead + ".", "QQQ")["evidence"], GAIN)
        self.assertIsNone(resolve_history_event(MARKET, full_lead + "가 하락했다.", "QQQ"))
        self.assertIsNone(resolve_history_event("", GAIN, "QQQ"))
        self.assertIsNone(resolve_history_event(MARKET, "첫 문장이다. " + GAIN + ".", "QQQ"))


class EventPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(app.load_pipeline.cache_clear)
        with chdir(app.HERE), patch("data_paths.get_analysis_dir", return_value=ARCHIVE):
            cls.ns = app.load_pipeline(ARCHIVE)

    def doc(self, title, day="2025-11-06", body=""):
        return self.ns["Document"](page_content=(title + "\n\n" + body).strip(),
                                   metadata={"title": title, "date": day + "T16:00:00Z",
                                             "url": f"https://example.org/{day}"})

    def setUp(self):
        self.primary = self.doc("QQQ 미국 CPI 발표")
        self.wrong = [
            self.doc("QQQ 나스닥100 지수 신규 편입", "2025-09-02", "미국 CPI 발표"),
            self.doc("QQQ 나스닥 반등", "2025-08-01", "미국 CPI 발표"),
            self.doc("", "2025-09-04", "QQQ 미국 CPI 발표"),
            self.doc("QQQ 미국 CPI 발표에 연준 금리 인하 전망", "2025-09-05"),
            self.doc("XLE 미국 CPI 발표", "2025-09-08"),
            self.doc("QQQ 미국 CPI 발표", "2025-10-30"),
        ]
        self.match = self.doc("QQQ US CPI release", "2025-09-18")
        # An unrelated earlier candidate must not reserve a URL needed by a match.
        self.wrong[0].metadata["url"] = self.match.metadata["url"]
        self.docs = self.wrong + [self.match]

    def check_first_match(self, **settings):
        price = Mock(wraps=self.ns["get_price_window"])
        with patch.dict(self.ns, LOCAL_DOCS=self.docs, get_price_window=price, **settings):
            _, changes, rows = self.ns["summarize_historical_etf_reactions"](
                "QQQ", self.primary.page_content, self.primary.metadata["date"],
                as_of="2025-11-14", top_k=1, include_evidence=True)
        self.assertEqual(price.call_count, 1)
        self.assertEqual(len(changes), 1)
        row, = rows
        source, = row["sources"]
        self.assertEqual(source["title"], self.match.metadata["title"])

    def test_bm25_corpus_and_final_filter_before_dedup_and_prices(self):
        # Deliberately return the whole list to exercise the final gate separately.
        rank = Mock(return_value=[(doc, 1 / i) for i, doc in enumerate(self.docs, 1)])
        self.check_first_match(rank_history=rank)
        self.assertEqual(rank.call_args.args[0], [self.match])

    @unittest.skipUnless(find_spec("faiss") and find_spec("langchain_community"), "optional FAISS backend")
    def test_faiss_scans_past_higher_ranked_mismatches(self):
        from langchain_community.vectorstores import FAISS
        from langchain_core.embeddings import Embeddings

        class OrderedEmbeddings(Embeddings):
            def embed_documents(self, texts):
                return [[float(i)] for i in range(len(texts))]

            def embed_query(self, text):
                return [0.0]

        index = FAISS.from_documents(self.docs, OrderedEmbeddings())
        self.check_first_match(vectorstore=index)

    def test_direct_call_uses_first_line_and_allows_omitted_ticker(self):
        with patch.dict(self.ns, LOCAL_DOCS=[self.match, self.wrong[1]]):
            found = self.ns["find_similar_news"]("QQQ 미국 CPI 발표\n\n나스닥100 지수 신규 편입",
                                                 "2025-11-06", as_of="2025-11-14")
        self.assertEqual(found, [self.match])

    def tied_events(self, *docs):
        state = self.ns["init_today"](dict(question="QQQ", news_as_of="2025-11-07", as_of="2025-11-14"))
        state["reranked_hits"] = [self.ns["_doc_to_hit"](d, 1, "bm25") for d in docs]
        with patch.dict(self.ns, LOCAL_DOCS=self.docs):
            result = self.ns["attach_price_context"](state)
        self.assertEqual(result["reranked_hits"], state["reranked_hits"])
        return result["etf_stats"]["QQQ"]

    def test_tied_sources_must_agree_with_primary(self):
        other = self.doc("QQQ 나스닥100 지수 신규 편입")
        rate = self.doc("QQQ 미국 CPI 발표에 연준 금리 인하 전망")
        compatible = self.doc("QQQ US CPI release")
        stats = self.tied_events(self.primary, other, rate, compatible)
        self.assertEqual([s["title"] for s in stats["event_sources"]],
                         [self.primary.metadata["title"], compatible.metadata["title"]])
        self.assertEqual(stats["history_event"]["id"], "cpi")
        self.assertEqual(stats["historical_stats"]["n"], 1)
        for title in ("QQQ 나스닥 반등", ""):
            with self.subTest(title=title):
                unclassified = self.doc(title, body="QQQ 미국 CPI 발표")
                broad = self.tied_events(unclassified, self.primary, rate)
                self.assertIsNone(broad["history_event"])
                self.assertEqual(len(broad["event_sources"]), 1)
                self.assertGreater(broad["historical_stats"]["n"], 1)

    def test_excerpt_evidence_belongs_to_each_current_and_historical_source(self):
        peer = "나스닥은 전일 대비 1% 상승했다"
        past = "나스닥은 0.8% 올랐다"
        self.docs = [
            self.doc(MARKET, "2025-09-18", past + "."),
            self.doc(MARKET, "2025-08-01", LOSS + "."),
            self.doc("QQQ 나스닥 상승", "2025-07-02", LOSS + "."),
            self.doc(MARKET, "2025-09-26", RATE_BODY),
        ]
        primary = self.doc(MARKET, body=GAIN + ".")
        opposite = self.doc(MARKET, body=LOSS + ".")
        compatible = self.doc("QQQ 나스닥 장중 시세", body=peer + ".")
        stats = self.tied_events(primary, opposite, compatible)
        self.assertEqual(stats["history_event"]["id"], "nasdaq_up")
        self.assertEqual(stats["history_event"]["basis"], "excerpt")
        self.assertEqual([s["event_evidence"] for s in stats["event_sources"]], [GAIN, peer])
        self.assertEqual(stats["historical_stats"]["n"], 2)
        sources = [s for row in stats["historical_evidence"] for s in row["sources"]]
        self.assertCountEqual([s["title"] for s in sources], [MARKET, "QQQ 나스닥 상승"])
        self.assertEqual(next(s for s in sources if s["title"] == MARKET)["event_evidence"], past)
        self.assertNotIn("event_evidence", next(s for s in sources if s["title"] != MARKET))
        reversed_stats = self.tied_events(opposite, primary, compatible)
        self.assertEqual(reversed_stats["history_event"]["id"], "nasdaq_down")
        self.assertEqual([s["event_evidence"] for s in reversed_stats["event_sources"]], [LOSS])
        row, = reversed_stats["historical_evidence"]
        source, = row["sources"]
        self.assertEqual(source["event_evidence"], LOSS)

    def test_rate_mention_in_candidate_excerpt_does_not_override_matching_title(self):
        candidate = self.doc("QQQ 미국 CPI 발표", "2025-09-18", "연준 금리 인하 전망")
        with patch.dict(self.ns, LOCAL_DOCS=[candidate, self.wrong[3]]):
            found = self.ns["find_similar_news"](self.primary.page_content, "2025-11-06",
                                                 ticker="QQQ", as_of="2025-11-14")
        self.assertEqual(found, [candidate])

    def test_cross_language_candidates_follow_lexical_matches_only_in_strict_mode(self):
        headline = "Financials drop 2%"
        lexical = self.doc("Financials fall", "2025-07-02")
        early = self.doc("금융주 하락", "2025-08-06")
        later = self.doc("은행주 급락", "2025-09-18")
        docs = [early, later, lexical, self.doc("은행주 급등", "2025-09-26")]
        with patch.dict(self.ns, LOCAL_DOCS=docs):
            found = self.ns["find_similar_news"](headline, "2025-11-06", ticker="XLF", as_of="2025-11-14")
        self.assertEqual(found, [lexical, later, early])
        self.assertEqual([d for d, _ in rank_history(docs, headline)], [lexical])
        self.assertEqual(rank_history(docs, "ETF"), [])
        self.assertEqual(rank_history([early, later], "ETF", include_unmatched=True), [(later, 0), (early, 0)])

    def test_pending_reference_and_no_relaxation_in_api_or_report(self):
        primary = self.doc("QQQ 나스닥100 지수 신규 편입")
        with patch.object(app, "get_data_dir", return_value=ARCHIVE), patch.dict(
                self.ns, LOCAL_DOCS=[primary, self.match, self.wrong[1]]):
            state = self.ns["ask"]("QQQ", news_as_of="2025-11-07", as_of="2025-11-07", lookback_days=7)
            response = app.analyze(dict(question="QQQ", mode="fast", horizon=3, lookbackDays=7,
                                        newsDate="2025-11-07", priceDate="2025-11-07"))
        stock, = response["stocks"]
        self.assertEqual(stock["status"], "awaiting_observations")
        self.assertEqual(stock["history_event"], MEMBERSHIP)
        self.assertEqual(state["price_window_status"]["QQQ"]["history_event"], MEMBERSHIP)
        self.assertEqual(stock["historical_evidence"], [])
        self.assertEqual(stock["historical_stats"]["n"], 0)
        self.assertEqual(state["historical_excess"]["QQQ"]["n"], 0)
        self.assertNotIn("QQQ", state["consistency_scores"])
        self.assertIn(MEMBERSHIP["label"], response["answer"])
        with tempfile.TemporaryDirectory() as folder:
            report = Path(self.ns["save_report_md"](state, out_dir=folder)).read_text(encoding="utf8")
        self.assertIn(MEMBERSHIP["label"], report)
        self.assertIn("비교 가능한 과거 구간이 없습니다", report)

    def test_unclassified_report_explains_broader_search(self):
        primary = self.doc("QQQ 나스닥 반등", body="미국 CPI 발표")
        with patch.dict(self.ns, LOCAL_DOCS=[primary, self.match, self.wrong[1]]):
            state = self.ns["ask"]("QQQ", news_as_of="2025-11-07", as_of="2025-11-14", lookback_days=7)
        self.assertIsNone(state["price_window_status"]["QQQ"]["history_event"])
        self.assertEqual(state["etf_stats"]["QQQ"]["historical_stats"]["n"], 2)
        with tempfile.TemporaryDirectory() as folder:
            report = Path(self.ns["save_report_md"](state, out_dir=folder)).read_text(encoding="utf8")
        self.assertIn("서로 다른 사건이 포함될 수 있습니다", report)
        self.assertNotIn("과거 유사", report)


if __name__ == "__main__":
    unittest.main()
