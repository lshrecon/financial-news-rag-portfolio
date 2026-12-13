"""Offline historical statistics and Python graph integration checks."""
from contextlib import chdir
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import pandas as pd

import app
from data_paths import DEMO as ARCHIVE
from history_stats import summarize_history
from history_rank import words


class Summary(unittest.TestCase):
    def test_empty_uses_nulls(self):
        summary = summarize_history([])
        for key in ("n", "up", "down", "flat", "spy_n", "peak_n"):
            self.assertEqual(summary[key], 0)
        self.assertFalse(summary["concentrated"] or summary["small_sample"])
        for key in ("up_pct", "down_pct", "flat_pct", "mean_pct", "median_pct",
                    "min_pct", "max_pct", "mean_excess_pp", "peak_month"):
            self.assertIsNone(summary[key])

    def test_even_median_direction_and_partial_benchmark(self):
        rows = [dict(start_date=f"2025-{i:02d}-01", pct_change=v, excess_pp=e)
                for i, (v, e) in enumerate([(1, -2), (-2, None), (5, 3), (0, None)], 1)]
        self.assertEqual(summarize_history(rows), dict(
            n=4, up=2, down=1, flat=1, up_pct=50, down_pct=25, flat_pct=25,
            mean_pct=1, median_pct=.5, min_pct=-2, max_pct=5, spy_n=2, mean_excess_pp=.5,
            small_sample=True, peak_month="2025-04", peak_n=1, concentrated=False))

    def test_warning_thresholds_and_latest_peak_tie(self):
        rows = [dict(start_date=f"2025-0{1+i//5}-0{1+i%5}", pct_change=0) for i in range(10)]
        full = summarize_history(rows)
        self.assertEqual((full["peak_month"], full["peak_n"]), ("2025-02", 5))
        self.assertTrue(full["concentrated"])
        self.assertFalse(full["small_sample"])
        self.assertTrue(summarize_history(rows[:9])["small_sample"])
        self.assertFalse(summarize_history(rows[:4])["concentrated"])
        self.assertTrue(summarize_history(rows[:5])["concentrated"])


class GraphHistory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(app.load_pipeline.cache_clear)
        with chdir(app.HERE), patch("data_paths.get_data_dir", return_value=ARCHIVE):
            cls.ns = app.load_pipeline(ARCHIVE)

    def doc(self, day, name, ticker="QQQ"):
        title = f"{ticker} 나스닥 {name}"
        return self.ns["Document"](page_content=title, metadata={
            "title": title, "date": str(day)[:10] + "T21:00:00Z", "url": f"https://example.org/{name}"})

    def prices(self, days, missing=()):
        return pd.DataFrame([(ticker, day, 100 + i * factor)
                             for ticker, factor in (("QQQ", 2), ("SPY", 1))
                             for i, day in enumerate(days) if ticker != "SPY" or i not in missing],
                            columns=["ticker", "date_kst", "adj_close"])

    def history(self, docs, prices, ticker="QQQ", **kwargs):
        ranked = [(doc, 1 / (i + 1)) for i, doc in enumerate(docs)]
        rank = Mock(return_value=ranked)
        price = Mock(wraps=self.ns["get_price_window"])
        with patch.dict(self.ns, LOCAL_DOCS=docs, rank_history=rank, price_df=prices, get_price_window=price):
            _, _, rows = self.ns["summarize_historical_etf_reactions"](
                ticker, ticker + " 나스닥", "2025-11-07", horizon_sessions=2,
                as_of="2025-12-01", include_evidence=True, **kwargs)
        rank.assert_called_once()
        self.assertEqual(price.call_count, len(rows))
        return rows

    def test_intersections_dedup_and_exact_spy_pairs(self):
        days = pd.bdate_range("2025-02-03", periods=8)
        docs = [self.doc(days[d], i) for i, d in enumerate((7, 1, 0, 1, 2, 3, 5))]
        rows = self.history(docs, self.prices(days, missing=(3,)))
        self.assertEqual([r["start_date"] for r in rows], [str(days[i].date()) for i in (5, 3, 1)])
        self.assertEqual(len(rows[-1]["sources"]), 2)
        self.assertAlmostEqual(rows[0]["spy_pct"], 100 * 2 / 105)
        self.assertAlmostEqual(rows[0]["excess_pp"], 100 * (4 / 110 - 2 / 105))
        self.assertEqual(summarize_history(rows)["spy_n"], 1)
        self.assertIsNone(rows[1]["spy_pct"])
        self.assertIsNone(rows[2]["excess_pp"])

    def test_continue_beyond_thirty_ranked_docs_and_stop_at_valid_limit(self):
        days = pd.bdate_range("2025-02-03", periods=80)
        docs = [self.doc(d, i) for i, d in enumerate(days)]
        rows = self.history(docs, self.prices(days))
        self.assertEqual(len(rows), 30)
        self.assertEqual(rows[0]["start_date"], str(days[58].date()))
        self.assertEqual(rows[-1]["start_date"], str(days[0].date()))

    def test_browser_keywords(self):
        self.assertEqual(list(words("S&P 500과 나스닥에서는 금리인하 관련 ETF 뉴스 알려줘")),
                         ["sp500", "나스닥", "금리", "인하"])

    def test_local_history_corpus_and_ties(self):
        early = self.doc("2025-09-01", "반도체")
        later = self.doc("2025-09-03", "반도체")
        # Distinct URLs keep this tie-break check separate from URL deduplication.
        later.metadata["url"] = "https://example.org/later"
        wrong_topic = self.doc("2025-09-04", "금값")
        too_recent = self.doc("2025-11-01", "반도체")
        rank = Mock(wraps=self.ns["rank_history"])
        with patch.dict(self.ns, LOCAL_DOCS=[early, later, wrong_topic, too_recent], rank_history=rank):
            found = self.ns["find_similar_news"]("QQQ 나스닥 반도체", "2025-11-07",
                                                ticker="QQQ", question="QQQ 반도체", as_of="2025-11-07")
        self.assertEqual(rank.call_args.args[0], [early, later])
        self.assertEqual(found, [later, early])

    def test_spy_is_never_its_own_benchmark(self):
        days = pd.bdate_range("2025-02-03", periods=8)
        rows = self.history([self.doc(days[1], 0, "SPY")], self.prices(days), "SPY")
        self.assertIsNone(rows[0]["spy_pct"])
        self.assertIsNone(rows[0]["excess_pp"])

    def test_cutoff_hides_later_closes(self):
        prices = self.prices(pd.to_datetime(["2025-09-01", "2025-10-01", "2025-11-10"]))
        self.assertEqual(self.history([self.doc("2025-09-01", "old")], prices), [])

    def test_pending_graph_api_and_saved_report(self):
        docs = [self.doc(day, i) for i, day in enumerate(("2025-11-07", "2025-09-05", "2025-09-15"))]
        with patch.object(app, "get_data_dir", return_value=ARCHIVE), patch.dict(self.ns, LOCAL_DOCS=docs):
            state = self.ns["ask"]("QQQ", news_as_of="2025-11-07", as_of="2025-11-07", lookback_days=7)
            response = app.analyze(dict(question="QQQ", mode="fast", horizon=3, lookbackDays=7,
                                        newsDate="2025-11-07", priceDate="2025-11-07"))
        self.assertEqual(state["etf_stats"], {})
        summary = response["stocks"][0]["historical_stats"]
        self.assertEqual(summary["n"], 2)
        self.assertEqual(summary["spy_n"], 2)
        self.assertEqual(summary, state["price_window_status"]["QQQ"]["historical_stats"])
        self.assertIn("표본 부족", response["answer"])
        with tempfile.TemporaryDirectory() as folder:
            logs = self.ns["save_run_logs"](state, out_dir=folder)
            meta = json.loads(Path(logs["meta_json"]).read_text(encoding="utf8"))
            self.assertEqual(len(meta["pending_history"]["QQQ"]), 2)
            report = Path(self.ns["save_report_md"](state, out_dir=folder)).read_text(encoding="utf8")
            for text in ["중앙값", "SPY 대비 평균", "표본 부족", "https://example.org/2"]:
                self.assertIn(text, report)


if __name__ == "__main__":
    unittest.main()
