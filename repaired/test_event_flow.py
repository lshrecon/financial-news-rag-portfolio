"""Offline article-centered flow checks, including the notebook and its exports."""
from contextlib import chdir
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pandas as pd

import app
from data_paths import DEMO as ARCHIVE
from event_flow import FLOW_NOTICE, event_flows, flow_lines
from price_windows import event_price_window


# New York switches from UTC-5 to UTC-4 between Friday and Monday.
DAYS = [f"2025-03-{n:02}" for n in (4, 5, 6, 7, 10, 11, 12)]
VALUES = [70, 100, 108, 110, 104, 99, 120]
EVENT = "2025-03-07T21:00:00Z"
CUTOFF = "2025-03-12T20:00:00Z"
EARLY = "2025-03-11T19:59:59Z"


def prices(*, days=range(7), values=VALUES, peer=False):
    rows = [("QQQ", DAYS[i], values[i]) for i in reversed(days)]
    if peer:
        rows.extend(("SPY", day, 200 + i) for i, day in enumerate(DAYS))
    return pd.DataFrame(rows, columns=["ticker", "date_kst", "adj_close"])


def window(data, event=EVENT, cutoff=CUTOFF, ticker="QQQ"):
    return event_price_window(data, ticker, event, as_of=cutoff, horizon_sessions=2)


def flow(data, *, event=EVENT, cutoff=CUTOFF, reference=None):
    if reference is None:
        reference = window(data, event, cutoff)
    result = event_flows(data, {"QQQ": reference}, as_of=cutoff)
    json.dumps(result, allow_nan=False)
    return result["QQQ"]


class EventFlow(unittest.TestCase):
    def assert_empty_side(self, side, status):
        self.assertEqual(side, dict(status=status, start_date=None, end_date=None,
                                    start_price=None, end_price=None, pct_change=None))

    def test_symmetric_sides_per_selected_ticker_across_dst(self):
        data = prices(peer=True)
        windows = {"QQQ": window(data), "SPY": window(data, DAYS[4], ticker="SPY")}
        result = event_flows(data, windows, as_of=CUTOFF)
        qqq = result["QQQ"]
        self.assertEqual(qqq["baseline_date"], DAYS[3])
        self.assertEqual(qqq["baseline_price"], 110)
        self.assertEqual(result["SPY"]["baseline_date"], DAYS[4])
        self.assertEqual(qqq["points"], [
            dict(offset=i - 3, date=DAYS[i], price=VALUES[i]) for i in range(1, 6)])
        self.assertEqual((qqq["available_pre_sessions"], qqq["available_post_closes"]), (2, 2))
        self.assertAlmostEqual(qqq["pre"]["pct_change"], 10)
        self.assertAlmostEqual(qqq["post"]["pct_change"], -10)
        for key in ("status", "start_date", "end_date", "start_price", "end_price", "pct_change"):
            self.assertEqual(qqq["post"][key], windows["QQQ"][key])
        self.assertEqual(event_flows(data, {}, as_of=CUTOFF), {})
        self.assertEqual(list(event_flows(data, {"QQQ": windows["QQQ"]}, as_of=CUTOFF)), ["QQQ"])

    def test_last_observed_close_at_or_before_publication(self):
        for event, baseline in (("2025-03-07T20:59:59Z", 2), (EVENT, 3), ("2025-03-09", 3),
                                ("2025-03-10T15:59:59-04:00", 3), ("2025-03-10T20:00:00Z", 4)):
            with self.subTest(event=event):
                item = flow(prices(), event=event)
                self.assertEqual(item["baseline_date"], DAYS[baseline])
                self.assertEqual(item["post"]["end_date"], DAYS[baseline + 2])

    def test_partial_post_does_not_look_ahead_or_shorten_the_return(self):
        item = flow(prices(peer=True), cutoff=EARLY)
        truncated = prices(peer=True)
        self.assertEqual(item, flow(truncated[truncated.date_kst <= DAYS[4]], cutoff=EARLY))
        self.assertEqual(item["status"], "awaiting_observations")
        self.assertEqual(item["available_post_closes"], 1)
        self.assertEqual(item["points"][-1]["date"], DAYS[4])
        self.assertAlmostEqual(item["pre"]["pct_change"], 10)
        self.assert_empty_side(item["post"], "awaiting_observations")
        self.assertIsNone(item["direction"])
        self.assertIn("종가 관측 대기 (1/2)", "\n".join(flow_lines(item)))
        self.assertEqual(flow(prices(), cutoff="2025-03-11T20:00:00Z")["status"], "complete")

    def test_partial_pre_does_not_hide_post(self):
        item = flow(prices(days=range(2, 7)))
        self.assert_empty_side(item["pre"], "insufficient_history")
        self.assertEqual(item["available_pre_sessions"], 1)
        self.assertEqual(item["points"][0]["offset"], -1)
        self.assertEqual(item["status"], "complete")
        self.assertAlmostEqual(item["post"]["pct_change"], -10)
        self.assertIsNone(item["direction"])

    def test_union_dates_at_either_edge_are_visible_only_after_close(self):
        data = prices(days=range(2, 5), peer=True)
        early = flow(data, cutoff=EARLY)
        self.assert_empty_side(early["pre"], "missing")
        self.assert_empty_side(early["post"], "awaiting_observations")
        later = flow(data, cutoff=CUTOFF)
        self.assert_empty_side(later["post"], "missing")
        self.assertEqual(later["points"], early["points"])
        self.assertEqual([p["offset"] for p in later["points"]], [-1, 0, 1])

    def test_union_gaps_stop_only_the_affected_side(self):
        for absent, side, available in ((1, "pre", 1), (2, "pre", 0), (4, "post", 0), (5, "post", 1)):
            with self.subTest(absent=DAYS[absent]):
                item = flow(prices(days=[i for i in range(7) if i != absent], peer=True))
                self.assert_empty_side(item[side], "missing")
                other = "pre" if side == "post" else "post"
                self.assertEqual(item[other]["status"], "complete")
                self.assertEqual(item["status"], item["post"]["status"])
                self.assertEqual(len(item["points"]), 3 + available)
                self.assertEqual(item["points"][0 if side == "pre" else -1]["offset"],
                                 -available if side == "pre" else available)
                self.assertIsNone(item["direction"])

    def test_absent_or_invalid_baseline_does_not_move_it(self):
        cases = [(flow(prices(days=[0, 1, 2, 4, 5, 6], peer=True)), "missing"),
                 (flow(prices(days=[], peer=True)), "missing"),
                 (flow(prices(), event="2025-03-04T20:59:59Z"), "no_prior_close")]
        for item, status in cases:
            self.assertEqual(item["status"], status)
            self.assertIsNone(item["baseline_date"])
            self.assertEqual(item["points"], [])
            self.assert_empty_side(item["pre"], "unavailable")
            self.assert_empty_side(item["post"], "unavailable")
            self.assertNotIn("%", "\n".join(flow_lines(item)))

    def test_invalid_or_duplicate_pre_close_cannot_be_skipped(self):
        reference = window(prices())
        bad = [prices(days=[0, 1, 2, 2, 3, 4, 5, 6])]
        for value in (True, 0, -1, float("inf"), float("nan"), "oops", None):
            bad.append(prices(values=[*VALUES[:2], value, *VALUES[3:]]))
        for data in bad:
            item = flow(data, reference=reference)
            self.assert_empty_side(item["pre"], "invalid")
            self.assertEqual(item["points"][0]["offset"], 0)
            self.assertEqual(item["post"]["status"], "complete")
            self.assertIsNone(item["direction"])

    def test_direction_uses_only_complete_sides_and_handles_flat_prices(self):
        for first, last, expected in ((90, 120, "both_up"), (120, 90, "both_down"),
                                      (90, 90, "up_then_down"), (120, 120, "down_then_up"),
                                      (110, 120, "flat_before"), (120, 110, "flat_after"),
                                      (110, 110, "flat_both")):
            values = [70, first, 106, 110, 102, last, 119]
            self.assertEqual(flow(prices(values=values))["direction"], expected)

    def test_mismatched_article_or_price_window_fails_closed(self):
        data = prices()
        reference = window(data)
        self.assertEqual(event_flows(data, {"QQQ": None}, as_of=CUTOFF)["QQQ"]["status"], "mismatch")
        for key, value in dict(status="awaiting_observations", ticker="SPY", event_at="2025-03-07T16:00:00",
                               event_sources=[], start_date=DAYS[1], end_date=DAYS[6], start_price=100,
                               end_price=0, horizon_sessions=True, pct_change=float("nan"), as_of=EARLY,
                               n_points=4, end_close_at=DAYS[5]).items():
            with self.subTest(key=key):
                item = flow(data, reference={**reference, key: value})
                self.assertEqual(item["status"], "mismatch")
                self.assertEqual(item["points"], [])
        stale = [prices(days=[0, 1, 2, 3, 3, 4, 5, 6]),
                 prices(values=[*VALUES[:4], -1, *VALUES[5:]]),
                 data.assign(date_kst=pd.to_datetime(data.date_kst, utc=True))]
        for bad in stale:
            self.assertEqual(flow(bad, reference=reference)["status"], "mismatch")
        pending = window(data, cutoff=EARLY)
        for wrong in ({"event_sources": [{"date": DAYS[5]}]}, {"available_post_event_closes": 2},
                      {"available_post_event_closes": True}, {"available_post_event_closes": None},
                      {"status": "complete"}, {"end_price": 99}, {"event_at": CUTOFF}):
            item = flow(data, cutoff=EARLY, reference={**pending, **wrong})
            self.assertEqual(item["status"], "mismatch")
            self.assertEqual(item["points"], [])
        with self.assertRaises(ValueError):
            event_flows(data, {"QQQ": reference}, as_of="2025-03-12T16:00:00")


class SpyBenchmark(unittest.TestCase):
    def assert_empty(self, item, status):
        self.assertEqual(item, dict(status=status, pct_change=None, excess_pp=None, prices=[]))

    def test_same_dates_across_dst_and_full_precision(self):
        data = prices(peer=True)
        item = flow(data)
        benchmark = item["benchmark"]
        self.assertEqual(benchmark["ticker"], "SPY")
        for key, first in (("pre", 201), ("post", 203)):
            side = benchmark[key]
            self.assertEqual(side["status"], "complete")
            self.assertEqual(side["prices"], [first, first + 1, first + 2])
            self.assertAlmostEqual(side["pct_change"], 200 / first)
            self.assertAlmostEqual(side["excess_pp"], item[key]["pct_change"] - 200 / first)
        self.assertEqual(flow(data.sample(frac=1, random_state=1)), item)
        # A separate SPY news item must not change the dates of this comparison.
        windows = {"QQQ": window(data), "SPY": window(data, DAYS[4], ticker="SPY")}
        other = event_flows(data, windows, as_of=CUTOFF)
        self.assertEqual(other["QQQ"], item)
        self.assertNotEqual(other["SPY"]["baseline_date"], item["baseline_date"])

    def test_loss_can_still_outperform_and_equal_returns_are_zero(self):
        data = prices(peer=True)
        data.loc[data.ticker == "SPY", "adj_close"] = [70, 100, 108, 110, 99, 88, 121]
        item = flow(data)
        self.assertEqual(item["benchmark"]["pre"]["excess_pp"], 0)
        self.assertAlmostEqual(item["benchmark"]["post"]["excess_pp"], 10)
        self.assertLess(item["post"]["pct_change"], 0)
        self.assertIn("같은 기간 SPY -20.00% · SPY 대비 +10.00%p", "\n".join(flow_lines(item)))

    def test_missing_spy_or_missing_endpoint_and_middle_never_use_other_dates(self):
        original = flow(prices())
        for key in ("pre", "post"):
            self.assert_empty(original["benchmark"][key], "missing")
        for absent in range(1, 6):
            with self.subTest(absent=absent):
                data = prices(peer=True)
                item = flow(data[(data.ticker != "SPY") | (data.date_kst != DAYS[absent])])
                for key, affected in (("pre", absent <= 3), ("post", absent >= 3)):
                    self.assertEqual(item[key], original[key])
                    if affected:
                        self.assert_empty(item["benchmark"][key], "missing")
                    else:
                        self.assertEqual(item["benchmark"][key]["status"], "complete")
                self.assertIn("SPY 비교 보류(해당 구간에 종가 누락)", "\n".join(flow_lines(item)))

    def test_ambiguous_and_invalid_spy_isolated_to_one_side(self):
        for date, affected, other in [(DAYS[2], "pre", "post"), (DAYS[4], "post", "pre")]:
            data = prices(peer=True)
            selected = (data.ticker == "SPY") & (data.date_kst == date)
            bad = [pd.concat([data, data[selected]], ignore_index=True)]
            for value in (True, float("nan"), float("inf"), 0, -1, "oops", "103", None):
                changed = data.astype({"adj_close": object})
                changed.loc[selected, "adj_close"] = value
                bad.append(changed)
            for frame in bad:
                item = flow(frame, reference=window(data))
                self.assertEqual(item["direction"], "up_then_down")
                self.assert_empty(item["benchmark"][affected], "invalid")
                self.assertEqual(item["benchmark"][other]["status"], "complete")
                self.assertIn("SPY 비교 보류(중복 거래일", "\n".join(flow_lines(item)))

    def test_unavailable_sides_and_spy_itself(self):
        data = prices(peer=True)
        item = flow(data, cutoff=EARLY)
        self.assertEqual(item["benchmark"]["pre"]["status"], "complete")
        self.assert_empty(item["benchmark"]["post"], "unavailable")
        self.assertEqual("\n".join(flow_lines(item)).count("SPY 대비"), 1)
        short = flow(data[data.date_kst >= DAYS[2]])
        self.assert_empty(short["benchmark"]["pre"], "unavailable")
        self.assertEqual(short["benchmark"]["post"]["status"], "complete")
        mismatch = flow(data, reference={**window(data), "pct_change": 99})
        for cutoff in (EARLY, CUTOFF):
            spy = window(data, cutoff=cutoff, ticker="SPY")
            self_flow = event_flows(data, {"SPY": spy}, as_of=cutoff)["SPY"]
            self.assertNotIn("SPY 대비", "\n".join(flow_lines(self_flow)))
            for key in ("pre", "post"):
                self.assert_empty(self_flow["benchmark"][key], "self")
                self.assert_empty(mismatch["benchmark"][key], "unavailable")


class NotebookFlow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(app.load_pipeline.cache_clear)
        with chdir(app.HERE), patch("data_paths.get_analysis_dir", return_value=ARCHIVE):
            cls.ns = app.load_pipeline(ARCHIVE)

    def test_ask_report_logs_reset_and_public_contract(self):
        question = "QQQ 수익률 알려줘"
        title = "QQQ 시장 동향"
        doc = self.ns["Document"](page_content=title, metadata={"title": title, "date": EVENT})
        with patch.dict(self.ns, LOCAL_DOCS=[doc], price_df=prices(peer=True)):
            state = self.ns["ask"](question, as_of=CUTOFF, horizon_sessions=2)
            with patch.dict(self.ns, event_flows=lambda *a, **kw: {}):
                baseline = self.ns["ask"](question, as_of=CUTOFF, horizon_sessions=2)
        self.assertEqual(state["event_flows"], {"QQQ": flow(prices(peer=True))})
        for key in ("reranked_hits", "final_answer", "price_window_status", "etf_stats"):
            self.assertEqual(state[key], baseline[key])
        public = app._public_response(self.ns, state, question, "fast", 0)
        self.assertEqual(public, app._public_response(self.ns, baseline, question, "fast", 0))
        self.assertNotIn("event_flows", public)
        with TemporaryDirectory() as folder:
            report = Path(self.ns["save_report_md"](state, folder)).read_text("utf8")
            meta = json.loads(Path(self.ns["save_run_logs"](state, folder)["meta_json"]).read_text("utf8"))
        self.assertEqual(meta["event_flows"], state["event_flows"])
        for label in ("기사 전후 가격 흐름", FLOW_NOTICE, "기사 이전 2거래일", "기사 이후 2거래일",
                      "+10.00%", "-10.00%", "상승 → 하락",
                      "같은 기간 SPY +1.00% · SPY 대비 +9.00%p",
                      "같은 기간 SPY +0.99% · SPY 대비 -10.99%p"):
            self.assertIn(label, report)
        for name in ("init_today", "attach_price_context"):
            self.assertEqual(self.ns[name]({**state, "reranked_hits": []})["event_flows"], {})


if __name__ == "__main__":
    unittest.main()
