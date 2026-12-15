"""Offline checks of article provenance in ask(), reports, and the stable API."""
from contextlib import chdir
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import app
from data_paths import DEMO as ARCHIVE
from evidence_review import REVIEW_NOTICE, review_evidence, review_lines
from history_stats import summarize_history
from source_evidence import article_source


PORTAL = "https://fixture.naver.com/portal/test"
ORIGINAL = "https://publisher.example/news/42"
DATE = "2025-10-23T16:00:00Z"


class EvidenceReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(app.load_pipeline.cache_clear)
        with chdir(app.HERE), patch("data_paths.get_analysis_dir", return_value=ARCHIVE):
            cls.ns = app.load_pipeline(ARCHIVE)

    def review(self, hits, ticker="QQQ", history=()):
        window = {"status": "complete", "horizon_sessions": 3,
                  "event_sources": [article_source(hit) for hit in hits],
                  "historical_stats": summarize_history(history)}
        return review_evidence(ticker, hits, window, self.ns["_hit_text"])

    def test_link_categories_and_unsafe_originals(self):
        hits = [
            {"url": ORIGINAL, "original_url": ORIGINAL},
            {"url": PORTAL, "original_url": "https://secret@publisher.example/news"},
            {"url": "https://naver.com.example/1", "original_url": "javascript:alert(1)"},
            {"url": "file:///local", "original_url": "https://bad URL"},
        ]
        review = self.review(hits)
        articles = review["articles"]
        self.assertEqual([a["link_kind"] for a in articles], ["original", "portal", "saved", "missing"])
        self.assertIsNone(articles[0]["saved_url"])
        self.assertEqual([a["original_url"] for a in articles], [ORIGINAL, None, None, None])
        notes = "\n".join(review_lines(review))
        for label in ("원문 주소", "포털 링크만 있음", "저장 링크만 있음", "유효한 링크 없음"):
            self.assertIn(label, notes)
        self.assertNotIn("secret", json.dumps(review))
        self.assertNotIn("javascript:", notes)

    def test_article_and_ticker_specific_checks_use_complete_excerpt(self):
        hits = [{"title": "QQQ의 수익률", "text": "주가 " * 180 + "SPY"},
                {"title": "기타 소식", "text": "나스닥"},
                {"title": "UltraPro QQQ (TQQQ)", "text": "레버리지"}]
        qqq = self.review(hits)
        self.assertEqual([a["code_match"] for a in qqq["articles"]], ["title", "indirect", "other_product"])
        self.assertTrue(qqq["articles"][2]["weak_relevance"])
        self.assertFalse(qqq["articles"][0]["weak_relevance"])
        self.assertTrue(qqq["articles"][1]["weak_relevance"])
        self.assertIn("주의", "\n".join(review_lines(qqq)))
        spy = self.review(hits[:1], "SPY")
        self.assertEqual(spy["articles"][0]["code_match"], "excerpt")
        self.assertEqual(spy["articles"][0]["source_id"], qqq["articles"][0]["source_id"])

    def test_portal_in_original_field_is_not_a_publisher(self):
        review = self.review([{"url": PORTAL, "original_url": PORTAL}])
        article, = review["articles"]
        self.assertEqual(article["link_kind"], "portal")
        self.assertEqual(article["saved_url"], PORTAL)
        self.assertIsNone(article["original_url"])

    def test_observation_limits_reuse_interval_counts(self):
        history = [{"start_date": f"2025-01-{day:02d}", "pct_change": 1.0} for day in range(1, 6)]
        review = self.review([{"title": "QQQ"}], history=history)
        notes = "\n".join(review_lines(review))
        for label in ("가격 관측 완료", "n=5", "표본 부족", "시기 편중(2025-01 시작 5건)"):
            self.assertIn(label, notes)

    def test_ask_report_and_logs_keep_original_out_of_public_result(self):
        def run(original):
            row = SimpleNamespace(title="QQQ 기술주", description="시장 흐름", published_at_utc=DATE,
                                  naver_link=PORTAL, original_link=original)
            with patch.dict(self.ns, LOCAL_DOCS=[self.ns["_row_to_doc"](row)]):
                state = self.ns["ask"]("QQQ", as_of="2025-11-14", news_as_of="2025-11-07", lookback_days=30)
                return state, app._public_response(self.ns, state, "QQQ", "fast", 30)

        state, response = run(ORIGINAL)
        baseline, previous_response = run("")
        self.assertEqual(response, previous_response)
        self.assertEqual(state["price_window_status"], baseline["price_window_status"])
        self.assertNotIn("evidence_review", response)
        self.assertNotIn(ORIGINAL, json.dumps(response))
        review = state["evidence_review"]["QQQ"]
        article, = review["articles"]
        self.assertEqual((article["original_url"], article["saved_url"]), (ORIGINAL, PORTAL))
        self.assertEqual(article["source_id"], state["etf_stats"]["QQQ"]["event_sources"][0]["source_id"])
        with TemporaryDirectory() as folder:
            report = Path(self.ns["save_report_md"](state, folder)).read_text("utf8")
            meta = json.loads(Path(self.ns["save_run_logs"](state, folder)["meta_json"]).read_text("utf8"))
        self.assertEqual(meta["evidence_review"], state["evidence_review"])
        for expected in (REVIEW_NOTICE, ORIGINAL, PORTAL, article["source_id"], "제목에 종목 코드", "n=0"):
            self.assertIn(expected, report)

    def test_pending_and_empty_reset(self):
        hit = {"date": DATE, "title": "QQQ 기술주", "text": "QQQ"}
        state = {"question": "QQQ", "reranked_hits": [hit], "as_of": DATE}
        with patch.dict(self.ns, LOCAL_DOCS=[]):
            result = self.ns["attach_price_context"](state)
        review = result["evidence_review"]["QQQ"]
        self.assertEqual(review["price_status"], "awaiting_observations")
        self.assertIn("가격 관측 보류 (기사 이후 종가 0/3개)", "\n".join(review_lines(review)))
        self.assertEqual(result["etf_stats"], {})
        stale = {**state, **result, "reranked_hits": []}
        self.assertEqual(self.ns["attach_price_context"](stale)["evidence_review"], {})
        self.assertEqual(self.ns["init_today"](stale)["evidence_review"], {})


if __name__ == "__main__":
    unittest.main()
