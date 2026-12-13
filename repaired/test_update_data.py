"""수동 갱신 회귀 검사. 임시 CSV와 모의 응답만 사용한다."""
from contextlib import redirect_stderr, redirect_stdout
import csv
from datetime import datetime, timezone
from io import StringIO
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import pandas as pd
import requests

import build_html
import data_paths
import update_data as updater


NOW = datetime.fromisoformat("2025-11-17T22:00:00+00:00")  # 월요일 뉴욕 장 마감 후
ITEM = dict(title="<b>경제</b> 전망 &amp; 금리", description="물가  <b>상승</b>",
            pubDate="Mon, 17 Nov 2025 21:00:00 +0900", link="https://news.example/1",
            originallink="https://publisher.example/1")


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz)


def response(items, *, start=1, total=None, status=200):
    return SimpleNamespace(status_code=status, json=lambda: {
        "start": start, "total": len(items) if total is None else total, "items": items})


def contents(folder):
    return {name: (folder / name).read_bytes() for name in updater.FILES}


class TestUpdate(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.capture = StringIO()
        self.enterContext(redirect_stdout(self.capture))
        self.enterContext(redirect_stderr(self.capture))
        self.env_file = self.folder / ".env"
        self.enterContext(patch.dict(os.environ, NAVER_CLIENT_ID="dummy", NAVER_CLIENT_SECRET="fake-123"))
        self.enterContext(patch.multiple(updater, STORE=self.folder / "snapshots", ENV_FILE=self.env_file,
                                         datetime=Clock, TOPICS=("경제", "금리")))
        self.enterContext(patch.object(updater.time, "sleep"))
        self.enterContext(patch.object(updater, "get_data_dir", return_value=self.folder))
        self.published = []
        self.enterContext(patch.object(updater, "publish_snapshot",
                                       side_effect=lambda stage: self.published.append(contents(stage))))
        self.get = self.enterContext(patch.object(requests, "get", return_value=response([ITEM])))
        self.download = Mock()
        self.enterContext(patch.dict(sys.modules, yfinance=SimpleNamespace(download=self.download)))
        self.enterContext(patch("socket.getaddrinfo", side_effect=AssertionError("network disabled")))

        self.prices = pd.DataFrame({symbol: [92., 97., 101.] for symbol in updater.TICKERS},
                                   index=pd.to_datetime(["2025-11-13", "2025-11-14", "2025-11-17"]))
        self.download.return_value = pd.concat({"Adj Close": self.prices, "Close": self.prices * 2}, axis=1)
        with (self.folder / updater.PRICE_FILE).open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(updater.PRICE_FIELDS)
            for ticker in updater.TICKERS:
                writer.writerows([("2025-11-13", ticker, "100"), ("2025-11-14", ticker, "102")])
        profiles = "".join(f"{ticker},{ticker} ETF\n" for ticker in updater.TICKERS)
        (self.folder / "etf_profile.csv").write_text("ticker,name\n" + profiles, encoding="utf-8")
        with (self.folder / updater.NEWS_FILE).open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(updater.NEWS_FIELDS)
            writer.writerow(("2025-11-14T11:00:00+00:00", "경제", "경제", "", "",
                             "https://news.example/0", "", '"경제"'))
        self.original = contents(self.folder)

    def run_update(self, source, *, success=True):
        self.assertEqual(updater.main(["--source", source]), 0 if success else 1, self.capture.getvalue())
        self.assertEqual(contents(self.folder), self.original)
        self.assertNotIn("fake-123", self.capture.getvalue())
        if not success:
            self.assertEqual(self.published, [])

    def published_rows(self, name):
        return list(csv.DictReader(StringIO(self.published[0][name].decode("utf-8-sig"))))

    def test_refresh_both_once_with_adjusted_history_and_timezones(self):
        self.run_update("all")
        self.assertEqual(len(self.published), 1)
        self.assertEqual(self.published[0]["etf_profile.csv"], self.original["etf_profile.csv"])
        self.assertTrue(self.published[0][updater.NEWS_FILE].startswith(self.original[updater.NEWS_FILE]))
        old, new = self.published_rows(updater.NEWS_FILE)
        self.assertEqual(old["title"], "경제")
        self.assertEqual(new["published_at_utc"], "2025-11-17T12:00:00+00:00")
        self.assertEqual((new["title"], new["description"]), ("경제 전망 & 금리", "물가 상승"))
        self.assertEqual(self.get.call_count, 2)
        self.assertFalse(self.get.call_args.kwargs["allow_redirects"])
        self.assertEqual(self.get.call_args.kwargs["params"]["query"], '"금리" "경제"')
        self.assertFalse(self.download.call_args.kwargs["auto_adjust"])
        self.assertEqual(self.download.call_args.kwargs["start"], "2025-11-13")
        self.assertEqual(self.download.call_args.kwargs["end"], "2025-11-18")
        prices = self.published_rows(updater.PRICE_FILE)
        self.assertEqual(len(prices), 13 * 3)
        self.assertEqual(float(prices[0]["adj_close"]), 92.)
        self.assertEqual(prices[-1]["date_kst"], "2025-11-17")

    def test_news_only_deduplicates_and_filters(self):
        self.get.return_value = response([
            ITEM, dict(ITEM, link="https://news.example/2"),
            dict(ITEM, title="경제 기사", link="https://news.example/0", originallink=""),
            dict(ITEM, title="금리 설명", link="https://sports.naver.com/3", originallink="")])
        self.run_update("news")
        self.assertEqual(len(self.published_rows(updater.NEWS_FILE)), 2)
        self.assertEqual(self.published[0][updater.PRICE_FILE], self.original[updater.PRICE_FILE])
        self.download.assert_not_called()

    def test_pagination_failure_never_publishes_first_page(self):
        self.get.side_effect = [response([ITEM] * 100, total=101), response([], status=429)]
        self.run_update("all", success=False)
        self.assertEqual(self.get.call_args.kwargs["params"]["start"], 101)
        self.download.assert_not_called()

    def test_bad_news_responses_are_rejected_without_leaking_credentials(self):
        for problem in (response([]), response([ITEM], total=7), response([], status=401),
                        response([dict(ITEM, pubDate="Fri, 14 Nov 2025 12:00:00 +0000")]),
                        response([dict(ITEM, pubDate="Tue, 18 Nov 2025 12:00:00 +0000")]),
                        response([dict(ITEM, link="https://news.example/0")]),
                        response([dict(ITEM, title="")]), response([dict(ITEM, link="javascript:bad")]),
                        requests.ConnectionError("fake-123")):
            with self.subTest(problem=type(problem)):
                self.get.side_effect = [problem, problem]
                self.run_update("news", success=False)

    def test_credentials_are_loaded_only_when_required(self):
        del os.environ["NAVER_CLIENT_SECRET"]
        self.run_update("all", success=False)
        self.get.assert_not_called()
        self.download.assert_not_called()
        self.env_file.write_text('NAVER_CLIENT_ID="from_file"\nNAVER_CLIENT_SECRET="fake-123"\n',
                                 encoding="utf-8")
        self.run_update("news")
        self.assertEqual(self.get.call_args.kwargs["headers"]["X-Naver-Client-Id"], "dummy")
        self.assertNotIn("NAVER_CLIENT_SECRET", os.environ)

    def test_prices_only_before_market_close(self):
        self.download.return_value = {"Adj Close": self.prices.iloc[:2]}
        with patch.object(Clock, "now", return_value=datetime(2025, 11, 17, 20, 59, tzinfo=timezone.utc)):
            self.run_update("prices")
        self.assertEqual(self.download.call_args.kwargs["end"], "2025-11-17")
        self.assertEqual(self.published[0][updater.NEWS_FILE], self.original[updater.NEWS_FILE])
        self.get.assert_not_called()

    def test_prevent_partial_publish_if_prices_fail_after_news(self):
        price = self.prices
        for bad in (price.iloc[:0], price.drop(columns="SPY"), price.iloc[1:], price.drop(price.index[1]),
                    pd.concat([price, price.tail(1)]), price.assign(XLV=[1, 2, float("nan")]),
                    price.assign(SLV=float("inf")), price.assign(ARKK=0),
                    price.assign(GLD="missing"), price.set_axis(price.index + pd.Timedelta(hours=1)),
                    price.rename(index={price.index[-1]: pd.Timestamp("2025-11-18")})):
            with self.subTest(shape=bad.shape):
                self.download.return_value = {"Adj Close": bad}
                self.run_update("all", success=False)
        self.download.return_value = {"Close": price}
        self.run_update("all", success=False)

    def test_stale_prices_and_shared_session_gap(self):
        with patch.object(Clock, "now", return_value=NOW + 7 * updater.DAY):
            self.run_update("prices", success=False)
            self.download.return_value = {"Adj Close": pd.concat([
                self.prices, self.prices.tail(1).set_axis([pd.Timestamp("2025-11-24")])])}
            self.run_update("prices", success=False)

    def test_unchanged_prices_skip_publish(self):
        self.download.return_value = {"Adj Close": self.prices.iloc[:2].replace({92.: 100., 97.: 102.})}
        with patch.object(Clock, "now", return_value=NOW - updater.DAY):
            self.run_update("prices")
        self.assertFalse(self.published)

    def test_concurrent_run_blocked_and_lock_released(self):
        with updater.update_lock():
            self.run_update("all", success=False)
            self.get.assert_not_called()
        self.run_update("all")
        self.assertEqual(len(self.published), 1)

    def test_snapshot_publish_repeat_and_html_rollback(self):
        # 실제 HTML 빌더와 버전 선택기를 쓰되 모든 파일은 임시 폴더에 둔다.
        page = self.folder / "분석.html"
        marker = updater.STORE / "current.txt"
        self.enterContext(patch.multiple(data_paths, ARCHIVE=self.folder, STORE=updater.STORE))
        self.enterContext(patch.object(build_html, "OUTPUT", page))
        self.enterContext(patch.multiple(updater, get_data_dir=data_paths.get_data_dir,
                                         publish_snapshot=data_paths.publish_snapshot))
        replace = Path.replace

        def block_html(path, target):
            if target == page:
                raise PermissionError
            return replace(path, target)

        page.write_bytes(b"existing")
        with patch.object(Path, "replace", block_html):
            self.run_update("all", success=False)
        self.assertFalse(marker.exists())
        self.assertEqual(data_paths.get_data_dir(), self.folder)
        self.assertEqual(page.read_bytes(), b"existing")

        self.run_update("all")
        version = data_paths.get_data_dir()
        self.assertEqual(version.parent, updater.STORE)
        snapshot, published = contents(version), page.read_bytes()
        self.assertIn(version.name.encode(), published)
        self.assertIn("경제 전망".encode(), published)
        self.run_update("all")
        self.assertEqual(data_paths.get_data_dir(), version)

        self.download.return_value = {"Adj Close": self.prices + 1}
        with patch.object(Path, "replace", block_html):
            self.run_update("prices", success=False)
        self.assertEqual(marker.read_text(encoding="ascii").strip(), version.name)
        self.assertEqual(contents(data_paths.get_data_dir()), snapshot)
        self.assertEqual(page.read_bytes(), published)


if __name__ == "__main__":
    unittest.main()
