"""Offline checks of the same-session comparison and its notebook exports."""
from contextlib import chdir
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pandas as pd

import app
from aligned_comparison import COMPARISON_NOTICE, aligned_comparisons, comparison_lines
from data_paths import DEMO as ARCHIVE
from price_windows import event_price_window


# The New York close shifts from 21:00 to 20:00 UTC across this weekend.
DAYS = ["2025-03-07", "2025-03-10", "2025-03-11", "2025-03-12"]
EVENT = DAYS[0] + "T21:00:00Z"
CUTOFF = DAYS[3] + "T20:00:00Z"
QQQ = list(zip(DAYS, [100, 105, 110, 90]))
SPY = list(zip(DAYS, [200, 204, 210, 230]))


def prices(peer=SPY, anchor=QQQ):
    rows = [(ticker, date, price) for ticker, quotes in (("QQQ", anchor), ("SPY", peer))
            for date, price in reversed(quotes)]
    return pd.DataFrame(rows, columns=["ticker", "date_kst", "adj_close"])


def window(ticker="QQQ", event=EVENT, cutoff=CUTOFF):
    return event_price_window(prices(), ticker, event, as_of=cutoff, horizon_sessions=2)


class SameSessions(unittest.TestCase):
    def compare(self, data, reference=None, cutoff=CUTOFF):
        return aligned_comparisons(data, {"QQQ": reference or window()}, "QQQ SPY", as_of=cutoff)["QQQ"]

    def test_each_article_has_its_own_reference_and_return_direction(self):
        windows = {"QQQ": window(), "SPY": window("SPY", DAYS[1])}
        groups = aligned_comparisons(prices(), windows, "시장 동향", as_of=CUTOFF)
        first, second = groups["QQQ"], groups["SPY"]
        self.assertEqual(first["session_dates"], DAYS[:3])
        self.assertEqual(second["session_dates"], DAYS[1:])
        self.assertEqual([r["ticker"] for r in first["rows"]], ["QQQ", "SPY"])
        self.assertEqual([r["ticker"] for r in second["rows"]], ["SPY", "QQQ"])
        self.assertEqual(first["rows"][0]["difference_pp"], 0)
        self.assertAlmostEqual(first["rows"][1]["difference_pp"], -5)
        self.assertAlmostEqual(second["rows"][1]["difference_pp"], (90 / 105 - 230 / 204) * 100)
        self.assertEqual(second["rows"][1]["start_price"], 105)
        self.assertIn("-5.00%p", "\n".join(comparison_lines(first)))

    def test_only_direct_supported_codes_can_add_peers_without_an_article(self):
        for query in ("QQQ qqq", "QQQ QQQM SPY2", "QQQ 나스닥 S&P 500 금값"):
            self.assertEqual(aligned_comparisons(prices(), {"QQQ": window()}, query, as_of=CUTOFF), {})
        self.assertEqual(aligned_comparisons(prices(), {}, "QQQ SPY", as_of=CUTOFF), {})
        result = aligned_comparisons(prices(), {"QQQ": window()}, "spy와 GLD, SPY", as_of=CUTOFF)
        self.assertEqual(list(result), ["QQQ"])
        self.assertEqual([(r["ticker"], r["status"]) for r in result["QQQ"]["rows"]],
                         [("QQQ", "complete"), ("GLD", "missing"), ("SPY", "complete")])

    def test_pending_article_does_not_hide_quotes_in_an_earlier_complete_window(self):
        windows = {"QQQ": window(), "SPY": window("SPY", DAYS[2])}
        result = aligned_comparisons(prices(), windows, "QQQ SPY", as_of=CUTOFF)
        self.assertEqual(result["SPY"]["status"], "awaiting_observations")
        self.assertEqual(result["SPY"]["rows"], [])
        self.assertEqual(result["QQQ"]["rows"][1]["end_price"], 210)
        self.assertAlmostEqual(result["QQQ"]["rows"][1]["difference_pp"], -5)

    def test_absent_endpoints_different_middle_sessions_and_bad_quotes(self):
        cases = [
            ([], "missing"), (SPY[1:], "missing"), (SPY[:2] + SPY[3:], "missing"),
            (SPY[:1] + SPY[2:], "misaligned"),
            ([SPY[0], ("2025-03-08", 222), *SPY[2:]], "misaligned"),
            ([*SPY, ("2025-03-08", 222)], "misaligned"),
            ([*SPY, SPY[1]], "invalid"), ([*SPY, SPY[2]], "invalid"),
        ]
        for bad in (0, -1, float("inf"), float("nan"), "none", True):
            cases.append(([SPY[0], (DAYS[1], bad), *SPY[2:]], "invalid"))
        for peer, expected in cases:
            with self.subTest(peer=peer):
                result = self.compare(prices(peer))
                self.assertEqual(result["status"], "complete")
                row = result["rows"][1]
                self.assertEqual(row["status"], expected)
                for key in ("start_price", "end_price", "pct_change", "difference_pp"):
                    self.assertIsNone(row[key])
                self.assertIn("SPY 비교 보류", "\n".join(comparison_lines(result)))
                json.dumps(result, allow_nan=False)

    def test_pending_and_no_prior_close_never_produce_comparison_values(self):
        early = DAYS[2] + "T19:59:59Z"
        for reference, cutoff, expected in (
            (window(cutoff=early), early, "awaiting_observations"),
            (window(event="2025-03-07T20:59:59Z"), CUTOFF, "no_prior_close"),
            (window(), early, "mismatch"),
            ({**window(), "as_of": early}, early, "mismatch"),
        ):
            with self.subTest(expected=expected):
                result = self.compare(prices(), reference, cutoff)
                self.assertEqual(result["status"], expected)
                self.assertEqual(result["rows"], [])
                self.assertNotIn("start_date", result)
                self.assertNotIn("%", "\n".join(comparison_lines(result)))
        at_close = DAYS[2] + "T20:00:00Z"
        result = self.compare(prices(), window(cutoff=at_close), at_close)
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["rows"][1]["end_price"], 210)

    def test_anchor_is_reconciled_with_article_and_price_series(self):
        reference = window()
        for key, wrong in dict(ticker="SPY", event_at=DAYS[1], event_sources=[{"date": DAYS[1]}],
                               start_date=DAYS[1], end_date=DAYS[3], start_price=99, end_price=109,
                               start_close_at=DAYS[1], n_points=2, horizon_sessions=1,
                               pct_change=float("inf"), status="awaiting_observations").items():
            with self.subTest(key=key):
                result = self.compare(prices(), {**reference, key: wrong})
                self.assertEqual(result["status"], "mismatch")
                self.assertEqual(result["rows"], [])
        for anchor in (QQQ[1:], QQQ[:1] + QQQ[2:], [*QQQ, QQQ[2]], [QQQ[0], (DAYS[1], 0), *QQQ[2:]]):
            self.assertEqual(self.compare(prices(anchor=anchor))["status"], "mismatch")


class NotebookComparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(app.load_pipeline.cache_clear)
        with chdir(app.HERE), patch("data_paths.get_analysis_dir", return_value=ARCHIVE):
            cls.ns = app.load_pipeline(ARCHIVE)

    def test_peer_without_own_article_in_ask_report_and_logs_only(self):
        title = "QQQ 시장 동향"
        doc = self.ns["Document"](page_content=title, metadata={"title": title, "date": EVENT})
        question = "QQQ와 SPY 수익률 비교해 줘"
        with patch.dict(self.ns, LOCAL_DOCS=[doc], price_df=prices()):
            state = self.ns["ask"](question, as_of=CUTOFF, horizon_sessions=2)
        self.assertEqual(state["matched_etfs"], ["QQQ"])
        comparison = state["aligned_comparisons"]["QQQ"]
        self.assertEqual(comparison["session_dates"], DAYS[:3])
        self.assertAlmostEqual(comparison["rows"][1]["difference_pp"], -5)
        public = app._public_response(self.ns, state, question, "fast", 0)
        previous = {k: v for k, v in state.items() if k != "aligned_comparisons"}
        self.assertEqual(public, app._public_response(self.ns, previous, question, "fast", 0))
        self.assertNotIn("aligned_comparisons", public)
        self.assertEqual([stock["ticker"] for stock in public["stocks"]], ["QQQ"])
        self.assertNotIn("같은 거래일 ETF 비교", public["answer"])
        with TemporaryDirectory() as folder:
            report = Path(self.ns["save_report_md"](state, folder)).read_text("utf8")
            meta = json.loads(Path(self.ns["save_run_logs"](state, folder)["meta_json"]).read_text("utf8"))
        self.assertEqual(meta["aligned_comparisons"], state["aligned_comparisons"])
        for label in (COMPARISON_NOTICE, "QQQ 기준", "2025-03-07 ~ 2025-03-11", "SPY", "-5.00%p"):
            self.assertIn(label, report)
        stale = {**state, "reranked_hits": []}
        for name in ("init_today", "attach_price_context"):
            self.assertEqual(self.ns[name](stale)["aligned_comparisons"], {})


if __name__ == "__main__":
    unittest.main()
