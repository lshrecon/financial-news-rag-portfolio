"""Check how relevance tiers feed the offline notebook and price comparison."""
from contextlib import chdir
import unittest
from unittest.mock import Mock, patch

import app
from data_paths import DEMO as ARCHIVE


class RelevancePipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(app.load_pipeline.cache_clear)
        with chdir(app.HERE), patch("data_paths.get_data_dir", return_value=ARCHIVE):
            cls.ns = app.load_pipeline(ARCHIVE)

    def test_recent_aliases_respect_explicit_tickers_and_all_time_mode(self):
        requested = self.ns["_requested_tickers"]
        self.assertEqual(requested(dict(question="나스닥", lookback_days=7)), {"QQQ", "TQQQ"})
        self.assertEqual(requested(dict(question="나스닥 QQQ", lookback_days=30)), {"QQQ"})
        self.assertEqual(requested(dict(question="나스닥", lookback_days=0)), set())

    def test_tiers_before_candidate_cutoff_and_after_reranking(self):
        def doc(title, body, day):
            return self.ns["Document"](page_content=title + "\n\n" + body,
                                       metadata={"title": title, "date": f"2025-11-{day:02d}T16:00:00Z"})

        mentions = [doc(f"금리 인하 속 인기 종목 {i}", "QQQ, SPY, XLK", 7) for i in range(85)]
        index = doc("금리 인하에 나스닥100 반등", "지수 변동", 5)
        unrelated = doc("QQQ 금리 동결", "ETF 소식", 6)
        docs = [unrelated, *mentions, index]
        # Deliberately put the relevant article last in both lexical and BGE scores.
        ranked = [(d, 1 / (i + 1)) for i, d in enumerate(docs)]
        model = Mock()
        model.compute_score.side_effect = lambda pairs, **kwargs: {
            "colbert+sparse+dense": [0 if text.startswith(index.metadata["title"]) else 1
                                     for _, text in pairs]}
        for days, mode in ((7, "fast"), (30, "bge")):
            with self.subTest(days=days, mode=mode), patch.object(app, "get_data_dir", return_value=ARCHIVE), \
                    patch.object(app, "local_bge", return_value=model), \
                    patch.dict(self.ns, LOCAL_DOCS=docs, _bm25_rank=lambda *args: list(ranked)):
                response = app.analyze(dict(question="QQQ 금리 인하", mode=mode, horizon=3,
                                            newsDate="2025-11-07", priceDate="2025-11-07", lookbackDays=days))
                self.assertEqual(response["hits"][0]["title"], index.metadata["title"])
                self.assertEqual(len(response["relatedPool"]), 80)
                self.assertNotIn(unrelated.metadata["title"], [h["title"] for h in response["relatedPool"]])
                stock, = response["stocks"]
                self.assertEqual(stock["event_selection"], "latest_title_match")
                self.assertEqual(stock["event_sources"][0]["title"], index.metadata["title"])
        model.compute_score.assert_called_once()

    def test_multi_ticker_ties_are_resolved_per_event(self):
        select = self.ns["_select_event"]
        a = dict(title="나스닥100 발표", text="GLD도 언급")
        b = dict(title="나스닥100 변경", text="GLD도 언급")
        c = dict(title="금값 급등", text="QQQ도 언급")
        d = dict(title="매수 순위", text="QQQ와 GLD")
        candidates = [(1, a), (2, b), (2, c), (3, d)]

        def tiers(ticker, title, text):
            if title == d["title"]:
                return 4
            target = "QQQ" if "나스닥" in title else "GLD"
            return 1 if ticker == target else 3

        with patch.dict(self.ns, relevance_tier=tiers):
            ranked = self.ns["_prioritize_recent"]([d, c, b, a], dict(question="GLD QQQ", lookback_days=7))
            self.assertEqual(ranked, [c, b, a, d])
            self.assertEqual(select("QQQ", candidates, True), (2, [b], "latest_title_match"))
            self.assertEqual(select("GLD", candidates, True), (2, [c], "latest_title_match"))
            self.assertEqual(select("GLD", [(1, a)], True), (1, [a], "latest_direct_body_match"))
        with patch.dict(self.ns, relevance_tier=Mock(side_effect=AssertionError("all time used tiers"))):
            self.assertEqual(select("QQQ", candidates, False), (2, [b], "latest_title_match"))


if __name__ == "__main__":
    unittest.main()
