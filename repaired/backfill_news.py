"""Recover missing NY dates from a second archive and dated financial news series."""
import argparse
import csv
from datetime import datetime, timezone
from pathlib import Path
import shutil
import tempfile
import time
from zoneinfo import ZoneInfo

from data_paths import ARCHIVE, FILES, get_data_dir, publish_snapshot
from update_data import (NEWS_FIELDS, NEWS_FILE, UpdateError, article_keys, fetch_page,
                         naver_headers, parse_article, read_rows, update_lock)

NY = ZoneInfo("America/New_York")
SECONDARY = ARCHIVE / "naver_economy_news_1y_clean.csv"
# Narrow series reach farther back than broad queries such as "경제".
SERIES = (
    '"뉴욕증시 브리핑" "나스닥"', '"뉴욕마켓워치" "뉴욕증시"', '"뉴스새벽배송" "나스닥"',
    '"뉴욕증시" "이번주" "주간전망"', '"국제유가" "뉴욕유가"', '"뉴욕금가격"',
    '"주간 증시 전망" "금리"', '"주간브리핑" "금리" "미국"',
)
HOLIDAY_SERIES = (
    '"뉴욕증시" "성금요일" "휴장"', '"뉴욕증시" "추수감사절" "휴장"',
    '"뉴욕증시" "대통령의 날" "휴장"', '"금시세" "일요일"',
    '"비트코인" "일요일" "시세"', '"주간증시전망" "연준" "뉴욕증시"',
)


def timestamp(row):
    stamp = datetime.fromisoformat(row["published_at_utc"])
    if stamp.tzinfo is None:
        raise UpdateError("발행 시간대가 없는 기사입니다.")
    return stamp.astimezone(timezone.utc)


def online_rows(queries, first):
    headers = naver_headers()
    for query in queries:
        print("추가 검색", query, flush=True)
        for start in range(1, 1001, 100):
            time.sleep(.4)
            items, total = fetch_page(query, start, headers)
            batch = [parse_article(item, query) for item in items]
            yield from batch
            if start + len(items) > total or max(timestamp(r).astimezone(NY).date() for r in batch) < first:
                break


def collect(current, secondary, queries, *, gaps_only=False):
    seen, dates = set(), set()
    for row in current:
        seen.update(article_keys(row))
        dates.add(timestamp(row).astimezone(NY).date())
    if not dates:
        raise UpdateError("수록된 뉴스가 없습니다.")
    first, last = min(dates), max(dates)
    added = []
    covered = dates.copy()

    def merge(stream, local):
        before, day_count = len(added), len(covered)
        for row in stream:
            stamp = timestamp(row)
            day = stamp.astimezone(NY).date()
            if not first <= day <= last or stamp > datetime.now(timezone.utc):
                continue
            # The overlapping local file is especially concentrated on already full days.
            if (local or gaps_only) and day in dates:
                continue
            url = row["naver_link"] or row["original_link"]
            if not row["title"].strip() or not url.startswith(("https://", "http://")):
                continue
            if any(tag in url for tag in ("entertain.naver.com", "sports.naver.com", "/sports/", "/entertain/")):
                continue
            keys = article_keys(row)
            if seen.isdisjoint(keys):
                seen.update(keys)
                added.append(dict(row, published_at_utc=stamp.isoformat()))
                covered.add(day)
        print("보관본" if local else "추가 검색", len(added)-before, "건 · 공백 해소", len(covered)-day_count, "일")

    merge(secondary, True)
    if queries and (not gaps_only or len(covered) < (last-first).days + 1):
        merge(online_rows(queries, first), False)
    print("전체", (last-first).days+1, "일 · 기사 없는 날", (last-first).days+1-len(covered), "일")
    return added


def append_snapshot(directory, rows):
    """Caller holds the update lock. Leave the current dataset untouched on failure."""
    if not rows:
        print("새로 추가할 자료가 없습니다.")
        return
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        for filename in FILES:
            shutil.copyfile(directory / filename, stage / filename)
        path = stage / NEWS_FILE
        with path.open("rb") as f:
            f.seek(-1, 2)
            newline = f.read() not in (b"\r", b"\n")
        with path.open("a", encoding="utf-8", newline="") as f:
            if newline:
                f.write("\n")
            csv.DictWriter(f, fieldnames=NEWS_FIELDS).writerows(rows)
        publish_snapshot(stage)
        print("추가 저장", len(rows), "건")


def backfill(queries, *, gaps_only=False):
    with update_lock():
        directory = get_data_dir()
        extra = read_rows(SECONDARY, NEWS_FIELDS) if SECONDARY.is_file() else ()
        rows = collect(read_rows(directory / NEWS_FILE, NEWS_FIELDS), extra, queries, gaps_only=gaps_only)
        append_snapshot(directory, rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--online", action="store_true", help="네이버 검색으로 과거 금융 기사를 추가로 찾습니다.")
    options.add_argument("--holidays", action="store_true", help="네이버에서 휴장일·주말 금융 보도를 찾아 빈 날짜에만 추가합니다.")
    args = parser.parse_args()
    try:
        queries = HOLIDAY_SERIES if args.holidays else SERIES if args.online else ()
        backfill(queries, gaps_only=args.holidays)
    except UpdateError as exc:
        raise SystemExit(str(exc)) from None
