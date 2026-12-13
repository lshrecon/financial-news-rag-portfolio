"""No network or user archive writes. Run via unittest discovery."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import collect_etf_news as etf


def row(i, title=None, desc="ETF 전망", ticker="QQQ", stamp="2025-03-09T13:00:00+00:00"):
    return dict.fromkeys(etf.NEWS_FIELDS, "") | dict(
        title=title or f"{ticker} 동향 {i}", description=desc,
        query_used=f'"{ticker}" "ETF"', published_at_utc=stamp,
        naver_link=f"https://news.example/{i}", original_link=f"https://wire.example/a/{i}")


class ETFNewsTests(unittest.TestCase):
    def setUp(self):
        self.current = [row(0, "시장", stamp="2025-03-08T12:01:00+00:00"),
                        row(1, "마감", stamp="2025-03-10T13:12:00+00:00")]

    def test_target_must_appear_separately_with_fund_cue(self):
        candidates = [row(2, "TQQQ 소식"), row(3, "QQQ1"), row(4, "QQQ", "ETFplus"),
                      row(5, "나스닥", "ETF 상승"), row(6, "QQQ와", "상장지수펀드"),
                      row(7, "금값", "gld는 ETF", "GLD")]
        self.assertEqual(etf.select(self.current, candidates), candidates[-2:])

    def test_reject_tokenized_instruments_without_filtering_regular_funds(self):
        candidates = [row(2, "[로빈후드 온체인] QQQ 토큰"), row(3, "토큰화 ETF QQQ 출시"),
                      row(4, "QQQ ETF 보수 인하")]
        self.assertEqual(etf.select(self.current, candidates), candidates[-1:])

    def test_covered_period_includes_first_ny_date_and_exact_end(self):
        candidates = [row(i, stamp=stamp) for i, stamp in enumerate([
            "2025-03-08T04:59:59+00:00", "2025-03-08T05:00:00+00:00",
            "2025-03-10T13:12:00+00:00", "2025-03-10T13:12:01+00:00",
            "2025-03-09T13:00:00", "bad"], 2)]
        self.assertCountEqual(etf.select(self.current, candidates), candidates[1:3])

    def test_existing_rows_multi_tickers_dst_and_repeat(self):
        current = self.current + [row(2)]
        candidates = [row(3, "QQQ와 GLD", stamp="2025-03-10T03:59:59+00:00"),
                      row(4), row(5, ticker="GLD"), row(6, ticker="GLD"),
                      row(7, stamp="2025-03-10T04:00:00+00:00")]
        added = etf.select(current, candidates)
        self.assertCountEqual(added, [candidates[i] for i in (0, 2, 4)])
        self.assertFalse(etf.select(current + added, candidates))

    def test_urls_and_normalized_titles_are_deduplicated(self):
        originals = self.current + [row(2, "GLD 금값", ticker="GLD")]
        candidates = [row(3, "GLD ‘금값’...", ticker="GLD"),
                      dict(row(4), naver_link=originals[0]["original_link"]),
                      row(5), dict(row(6), original_link=row(5)["naver_link"])]
        self.assertEqual(etf.select(originals, candidates), [row(5)])

    def test_either_url_must_pass_validation(self):
        for bad in ["https://sports.naver.com/a", "https://news.example/SPORTS/a",
                    "https://news.example/entertain/a", "https://a@news.example/",
                    "http://host:99999/x", "https://[broken", "javascript:bad", "http://a/ b"]:
            with self.subTest(bad=bad):
                self.assertFalse(etf.select(self.current, [dict(row(2), original_link=bad)]))

    def test_all_queries_once_and_reuse_without_auth(self):
        item = dict(title="금 ETF", description="GLD", link="https://news.example/a",
                    pubDate="Mon, 10 Mar 2025 12:00:00 +0000")
        with TemporaryDirectory() as tmp, patch.object(etf, "CACHE", Path(tmp) / "cache.csv"), \
                patch.object(etf, "naver_headers", return_value={}) as auth, \
                patch.object(etf.time, "sleep"), patch.object(etf, "fetch_page") as fetch, \
                redirect_stdout(StringIO()):
            fetch.side_effect = lambda q, *a, **kw: ([item, {}], 2) if "GLD" in q else ([], 0)
            etf.fetch_candidates()
            etf.fetch_candidates()
            auth.assert_called_once()
            self.assertEqual(fetch.call_count, 13)
            self.assertEqual([a.args[0] for a in fetch.call_args_list], list(etf.QUERIES))
            self.assertTrue(all(a.args[1] == 1 and a.kwargs["allow_no_matches"]
                                for a in fetch.call_args_list))
            cached = list(etf.read_rows(etf.CACHE, etf.NEWS_FIELDS))
            self.assertEqual(len(cached), 1)
            self.assertEqual(len(etf.select(self.current, cached)), 1)

    def test_failed_refresh_keeps_old_cache(self):
        with TemporaryDirectory() as tmp, patch.object(etf, "CACHE", Path(tmp) / "cache.csv"), \
                patch.object(etf, "naver_headers", return_value={}), \
                patch.object(etf.time, "sleep"), patch.object(etf.time, "time", return_value=0), \
                patch.object(etf, "fetch_page", side_effect=[([], 0), etf.UpdateError("fail")]), \
                redirect_stdout(StringIO()):
            etf.CACHE.write_bytes(b"original")
            with self.assertRaises(etf.UpdateError):
                etf.fetch_candidates()
            self.assertEqual(etf.CACHE.read_bytes(), b"original")

    def test_no_flags_preview_and_apply_cached_rows_only(self):
        with TemporaryDirectory() as tmp, patch.object(etf, "CACHE", Path(tmp) / "cache.csv"), \
                patch.object(etf, "get_data_dir", return_value=Path(tmp)), \
                patch.object(etf, "fetch_candidates") as fetch, patch.object(etf, "update_lock") as lock, \
                patch.object(etf, "append_snapshot") as save, redirect_stdout(StringIO()):
            for path, items in [(Path(tmp) / etf.NEWS_FILE, self.current), (etf.CACHE, [row(2)])]:
                with path.open("w", encoding="utf-8", newline="") as f:
                    writer = etf.csv.DictWriter(f, fieldnames=etf.NEWS_FIELDS)
                    writer.writeheader()
                    writer.writerows(items)
            etf.run()
            save.assert_not_called()
            etf.run(apply=True)
            fetch.assert_not_called()
            self.assertEqual(lock.return_value.__enter__.call_count, 2)
            save.assert_called_once_with(Path(tmp), [row(2)])


if __name__ == "__main__":
    unittest.main()
