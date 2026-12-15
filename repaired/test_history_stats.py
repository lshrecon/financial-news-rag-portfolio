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
from history_stats import EXCESS_NOTICE, describe_excess, summarize_excess, summarize_history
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


class ExcessDistribution(unittest.TestCase):
    @staticmethod
    def row(gap, month="2025-01"):
        return dict(start_date=month + "-02", pct_change=-1 + gap, spy_pct=-1, excess_pp=gap)

    def test_no_pairs_never_means_equal(self):
        for rows in ([], [dict(start_date="2025-01-02", pct_change=-1)]):
            stats = summarize_excess(rows)
            self.assertEqual(stats["total"], stats["excluded"])
            for key in ("n", "above", "equal", "below", "peak_n"):
                self.assertEqual(stats[key], 0)
            for key in ("above_pct", "equal_pct", "below_pct", "mean_pp",
                        "median_pp", "min_pp", "max_pp", "peak_month"):
                self.assertIsNone(stats[key])
            self.assertFalse(stats["small_sample"] or stats["concentrated"])
            self.assertNotIn("%", describe_excess("QQQ", stats))
            self.assertEqual(describe_excess("SPY", stats), "")

    def test_distribution_uses_only_valid_pairs_and_full_precision(self):
        rows = [self.row(x) for x in (0, .001, -.001, 2)]
        stats = summarize_excess([*rows, {**self.row(10), "spy_pct": None}])
        self.assertEqual(stats, dict(total=5, n=4, excluded=1, above=2, equal=1, below=1,
                                     above_pct=50, equal_pct=25, below_pct=25, mean_pp=.5,
                                     median_pp=.0005, min_pp=-.001, max_pp=2, small_sample=True,
                                     peak_month="2025-01", peak_n=4, concentrated=False))
        self.assertEqual(summarize_excess(rows[:3])["median_pp"], 0)

    def test_bad_or_inconsistent_values_are_excluded(self):
        for key in ("pct_change", "spy_pct", "excess_pp"):
            for value in (None, True, False, "1", float("nan"), float("inf"), -float("inf")):
                self.assertEqual(summarize_excess([{**self.row(1), key: value}])["n"], 0)
        bad = {**self.row(0), "excess_pp": 1.1e-8}
        near = {**self.row(0), "excess_pp": 1e-8}
        stats = summarize_excess([bad, near])
        self.assertEqual((stats["n"], stats["above"], stats["above_pct"]), (1, 1, 100))

    def test_warnings_use_valid_dates_only(self):
        valid = [self.row(1, f"2025-0{1 + i // 5}") for i in range(10)]
        incomplete = [{**self.row(0, "2025-03"), "spy_pct": None}] * 12
        stats = summarize_excess(valid + incomplete)
        self.assertEqual((stats["peak_month"], stats["peak_n"]), ("2025-02", 5))
        self.assertTrue(stats["concentrated"])
        self.assertFalse(stats["small_sample"])
        partial = summarize_excess(valid[:4] + incomplete)
        self.assertFalse(partial["concentrated"])
        self.assertTrue(partial["small_sample"])
        self.assertTrue(summarize_excess(valid[:5] + incomplete)["concentrated"])


class GraphHistory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(app.load_pipeline.cache_clear)
        with chdir(app.HERE), patch("data_paths.get_analysis_dir", return_value=ARCHIVE):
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

    def test_spy_interior_gap_only_excludes_the_affected_pair(self):
        days = pd.bdate_range("2025-02-03", periods=8)
        docs = [self.doc(days[i], i) for i in (0, 3)]
        data = self.prices(days)
        interior = (data.ticker == "SPY") & (data.date_kst == days[1])
        broken = [data[~interior], pd.concat([data, data[interior]], ignore_index=True)]
        for value in (True, "101", None, 0, -1, float("nan"), float("inf")):
            invalid = data.astype({"adj_close": object})
            invalid.loc[interior, "adj_close"] = value
            broken.append(invalid)
        for frame in broken:
            rows = self.history(docs, frame)
            self.assertEqual(len(rows), 2)
            self.assertAlmostEqual(rows[1]["pct_change"], 4)
            self.assertIsNone(rows[1]["spy_pct"])
            self.assertIsNone(rows[1]["excess_pp"])
            self.assertAlmostEqual(rows[0]["spy_pct"], 100 * 2 / 103)
            self.assertEqual(summarize_excess(rows)["n"], 1)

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
        paired = state["historical_excess"]["QQQ"]
        self.assertEqual(paired, summarize_excess(state["historical_evidence"]["QQQ"]))
        self.assertEqual(paired["n"], 2)
        self.assertNotIn("historical_excess", response["stocks"][0])
        for name in ("init_today", "attach_price_context"):
            self.assertEqual(self.ns[name]({**state, "reranked_hits": []})["historical_excess"], {})
        self.assertIn("표본 부족", response["answer"])
        with tempfile.TemporaryDirectory() as folder:
            logs = self.ns["save_run_logs"](state, out_dir=folder)
            meta = json.loads(Path(logs["meta_json"]).read_text(encoding="utf8"))
            self.assertEqual(len(meta["pending_history"]["QQQ"]), 2)
            self.assertEqual(meta["historical_excess"], state["historical_excess"])
            report = Path(self.ns["save_report_md"](state, out_dir=folder)).read_text(encoding="utf8")
            self.assertIn(EXCESS_NOTICE, report)
            self.assertIn(describe_excess("QQQ", paired), report)
            spy_only = {**state, "historical_excess": {"SPY": summarize_excess([])}}
            hidden = Path(self.ns["save_report_md"](spy_only, out_dir=folder)).read_text(encoding="utf8")
            self.assertNotIn(EXCESS_NOTICE, hidden)
            for text in ["중앙값", "SPY 대비 평균", "표본 부족", "https://example.org/2"]:
                self.assertIn(text, report)


if __name__ == "__main__":
    unittest.main()
