"""Check time-zone boundaries independently of the real news dataset."""
from datetime import date, timedelta, timezone
import unittest

import pandas as pd
from price_windows import market_timestamp, _cached_timestamp


class TimestampCacheTests(unittest.TestCase):
    def setUp(self):
        _cached_timestamp.cache_clear()
        self.addCleanup(_cached_timestamp.cache_clear)

    def test_boundaries_and_timezone_are_separate(self):
        early = "2025-11-02T05:30:00Z"
        late = "2025-11-02T06:30:00Z"
        self.assertEqual(market_timestamp(early).hour, 1)
        self.assertEqual(market_timestamp(late).hour, 1)
        self.assertEqual(market_timestamp(late) - market_timestamp(early), timedelta(hours=1))
        self.assertEqual(market_timestamp(early, market_tz="Asia/Seoul").hour, 14)
        end = market_timestamp("2025-03-09")
        self.assertEqual(end, market_timestamp(date(2025, 3, 9)))
        self.assertEqual(end + pd.Timedelta(1, unit="ns"), pd.Timestamp("2025-03-10T04:00:00Z"))
        self.assertEqual(_cached_timestamp.cache_info().hits, 2)

    def test_unstable_or_invalid_timestamps_do_not_accumulate(self):
        for value in ("now", "2025-02-30", "NaT", "2025-01-03T07:00:00"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                market_timestamp(value)
        zone = timezone(timedelta(hours=9), name="America/New_York")
        t = pd.Timestamp("2025-07-03T20:00:00", tz=zone)
        self.assertEqual(market_timestamp(t).hour, 7)
        self.assertEqual(_cached_timestamp.cache_info().currsize, 0)
        self.assertEqual(_cached_timestamp.cache_info().maxsize, 32768)
