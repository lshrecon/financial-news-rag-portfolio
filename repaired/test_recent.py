"""Offline checks for news windows and independent historical examples."""
from contextlib import chdir
from datetime import datetime, timedelta
import unittest
from unittest.mock import Mock, patch

import app
from data_paths import DEMO as ARCHIVE


class RecentNews(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(app.load_pipeline.cache_clear)
        with chdir(app.HERE), patch("data_paths.get_data_dir", return_value=ARCHIVE):
            cls.ns = app.load_pipeline(ARCHIVE)
        cls.request = dict(question="QQQ", mode="fast", horizon=3,
                           newsDate="2025-11-07", priceDate="2025-11-07", lookbackDays=7)

    def setUp(self):
        self.enterContext(patch.object(app, "get_data_dir", return_value=ARCHIVE))

    def doc(self, title, date, extra=""):
        return self.ns["Document"](page_content=(title + "\n" + extra).strip(),
                                   metadata={"date": date, "title": title,
                                             "url": "https://example.org/" + title})

    def test_invalid_windows(self):
        for value in (-7, 1, 14, "30", 7.0, None, False):
            with self.subTest(value=value), self.assertRaises(app.RequestError):
                app.validate(dict(self.request, lookbackDays=value))

    def test_ny_calendar_dates_before_ranking(self):
        for end, days, start, until in (
            ("2025-03-12", 7, "2025-03-06T05:00:00Z", "2025-03-13T04:00:00Z"),
            ("2025-11-07", 7, "2025-11-01T04:00:00Z", "2025-11-08T05:00:00Z"),
            ("2025-11-07", 30, "2025-10-09T04:00:00Z", "2025-11-08T05:00:00Z"),
        ):
            start_at = datetime.fromisoformat(start)
            until_at = datetime.fromisoformat(until)
            values = [start_at - timedelta(seconds=1), start_at, until_at - timedelta(seconds=1), until_at]
            docs = [self.doc(f"QQQ {i}", dt.isoformat()) for i, dt in enumerate(values)]
            with self.subTest(end=end, days=days), patch.dict(self.ns, LOCAL_DOCS=docs):
                state = self.ns["init_today"]({"question": "QQQ", "lookback_days": days,
                                               "news_as_of": end, "as_of": "2025-11-14"})
                with patch.dict(self.ns, _bm25_rank=Mock(return_value=[])) as ns:
                    rank = ns["_bm25_rank"]
                    ns["retrieve_bm25"](state)
                    self.assertEqual(rank.call_args.args[0], docs[1:3])

    def test_today_tightens_recent_lower_bound(self):
        state = self.ns["init_today"]({"question": "오늘 QQQ", "lookback_days": 7,
                                       "news_as_of": "2025-11-07", "as_of": "2025-11-14"})
        self.assertFalse(self.ns["_in_scope"]({"date": "2025-11-07T14:59:59Z"}, state))
        self.assertTrue(self.ns["_in_scope"]({"date": "2025-11-07T15:00:00Z"}, state))

    def test_no_silent_fallback(self):
        docs = [self.doc("QQQ 과거 기사", "2025-10-22T14:00:00Z")]
        with patch.dict(self.ns, LOCAL_DOCS=docs):
            actual = app.analyze(self.request)
            self.assertEqual(actual["reason"], "no_recent_match")
            self.assertEqual((actual["hits"], actual["stocks"]), ([], []))
            request = dict(self.request)
            del request["lookbackDays"]
            classic = app.analyze(request)
            self.assertEqual(len(classic["hits"]), 1)
            self.assertEqual(classic, app.analyze(dict(self.request, lookbackDays=0)))

    def test_pending_has_topic_matched_past_but_no_current_stats(self):
        docs = [
            self.doc("QQQ 연준 금리 인하 기대", "2025-11-07T22:00:00Z"),
            self.doc("나스닥 연준 금리 인하 전망", "2025-09-18T16:00:00Z"),
            self.doc("나스닥 금리 동결", "2025-09-05T16:00:00Z"),
            self.doc("나스닥 연준 금리 인하 기대", "2025-10-09T16:00:00Z"),
            self.doc("원유 연준 금리 인하 기대", "2025-09-12T16:00:00Z"),
        ]
        with patch.dict(self.ns, LOCAL_DOCS=docs):
            q = self.ns["ask"]("QQQ 금리 인하", news_as_of="2025-11-07", as_of="2025-11-07",
                               lookback_days=7, horizon_sessions=3)
            self.assertEqual(q["etf_stats"], {})
            self.assertEqual(q["price_reactions"], [])
            response = app.analyze(dict(self.request, question="QQQ 금리 인하"))
        self.assertEqual(len(response["hits"]), 1)
        stock = response["stocks"][0]
        self.assertEqual(stock["status"], "awaiting_observations")
        self.assertIsNone(stock["pct_change"])
        history = stock["historical_evidence"]
        self.assertEqual(len(history), 1)
        self.assertEqual([s["title"] for s in history[0]["sources"]], ["나스닥 연준 금리 인하 전망"])
        self.assertEqual(stock["event_class"]["kind"], "expected")
        self.assertEqual(history[0]["event_class"], stock["event_class"])
        self.assertLessEqual(datetime.fromisoformat(history[0]["end_close_at"]),
                             datetime.fromisoformat(stock["event_at"]))

    def test_direct_mention_survives_ranking_and_bge(self):
        aliases = [self.doc(f"나스닥 전망 {i}", "2025-11-07T18:00:00Z") for i in range(90)]
        direct = self.doc("QQQ 전망", "2025-11-04T15:00:00Z", "전망 " * 40)
        body = self.doc("증시 전망", "2025-11-05T15:00:00Z", "QQQ 동향")
        model = Mock()
        model.compute_score.side_effect = lambda pairs, **kwargs: {
            "colbert+sparse+dense": list(range(len(pairs)))}
        for mode in ("fast", "bge"):
            with self.subTest(mode=mode), patch.object(app, "local_bge", return_value=model), \
                    patch.dict(self.ns, LOCAL_DOCS=aliases + [body, direct]):
                response = app.analyze(dict(self.request, mode=mode))
                self.assertEqual([h["title"] for h in response["hits"][:2]], ["QQQ 전망", "증시 전망"])
                self.assertEqual(response["stocks"][0]["event_selection"], "latest_direct_title_match")
                self.assertEqual(len(response["relatedPool"]), 80)
        model.compute_score.assert_called_once()


if __name__ == "__main__":
    unittest.main()
