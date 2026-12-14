"""Top up thin New York dates. Fetch, preview and publish are separate operations."""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import timedelta
from hashlib import sha256
import re
import time
from urllib.parse import urlsplit

from backfill_news import NY, SECONDARY, append_snapshot, timestamp
from data_paths import STORE, get_data_dir
from source_evidence import headline_key
from update_data import (NEWS_FIELDS, NEWS_FILE, UpdateError, article_keys, fetch_page,
                         naver_headers, parse_article, read_rows, update_lock)

CACHE = STORE / ".series"
# Narrow series reach older periods than the standard keyword feed.
QUERIES = (
    '"뉴욕채권" "국채"', '"뉴욕환시" "달러"', '"뉴욕증시 주간전망"',
    '"서학개미" "주간" "나스닥"', '"주간환율전망"', '"주간전망" "미국 증시"',
    '"필라델피아 반도체" "뉴욕증시" "마감"', '"뉴욕증시" "오늘의 월가"',
    '"주간 증시" "반도체" "미국"', '"주간 유가" "국제유가"',
    '"국제은값" "금값"', '"금시세" "토요일" "국제"',
    '"비트코인" "주간 시황"', '"비트코인" "일요일" "달러"',
    '"주간 ETF" "미국"', '"캐시 우드" "ETF" "아크"',
    '"미국증시" "주간증시일정"', '"뉴욕증시" "주말" "이번 주" "연준"',
    '"뉴욕채권" "국채" "트럼프 2기"', '"뉴욕증시" "상호관세" "유예" "나스닥"',
    '"뉴욕증시" "트럼프 취임" "다우"', '"비트코인" "토요일" "달러"',
    '"뉴욕증시" "한주간" "나스닥"', '"국제유가" "주간" "뉴욕상업거래소"',
    '"딥시크" "나스닥" "설 연휴"', '"뉴욕증시" "추수감사절" "블랙프라이데이"',
    '"미 대선" "뉴욕증시" "주간전망"', '"뉴욕증시" "실적" "10월" "주간전망"',
)
MARKET = re.compile(
    r"나스닥|뉴욕증시|미국\s*증시|월가|다우지수|S&P|ETF|반도체|기술주|"
    r"금리|국채|연준|환율|외환|인플레이션|고용지표|"
    r"금값|금시세|금\s*가격|은값|은\s*가격|원유|국제유가|브렌트|WTI|비트코인", re.I)
BLOCKED = ("entertain.naver.com", "sports.naver.com", "/sports/", "/entertain/")


def cache_path(query):
    return CACHE / (sha256(query.encode()).hexdigest()[:20] + ".csv")


def fetch_series(first, queries=QUERIES):
    """Cache each completed series atomically so interrupted runs can resume."""
    CACHE.mkdir(parents=True, exist_ok=True)
    headers, requests = None, 0
    for index, query in enumerate(queries, 1):
        dest = cache_path(query)
        if dest.is_file() and 0 <= time.time() - dest.stat().st_mtime < 7 * 86400:
            continue
        if headers is None:
            headers = naver_headers()
        batch, rejected = [], 0
        for start in range(1, 1001, 100):
            if requests:
                time.sleep(.4)
            items, total = fetch_page(query, start, headers, allow_no_matches=True)
            requests += 1
            if not items:
                break
            page = []
            for item in items:
                try:
                    page.append(parse_article(item, query))
                except UpdateError:
                    rejected += 1
            if not page:
                raise UpdateError("유효한 기사 후보가 없는 응답입니다. 현재 자료를 유지합니다.")
            batch.extend(page)
            if start + len(items) > total or max(timestamp(r).astimezone(NY).date() for r in page) < first:
                break
        temp = dest.with_suffix(".tmp")
        with temp.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=NEWS_FIELDS)
            writer.writeheader()
            writer.writerows(batch)
        temp.replace(dest)
        oldest = min((timestamp(r).astimezone(NY).date() for r in batch), default="-")
        print(f"{index}/{len(queries)} {query} · {len(batch)}건 · {oldest}부터 · 형식 오류 제외 {rejected}건", flush=True)
    print(f"네이버 요청 {requests}회", flush=True)


def candidates():
    for src in [SECONDARY, *(cache_path(q) for q in QUERIES)]:
        if src.is_file():
            yield from read_rows(src, NEWS_FIELDS)


def publisher(row):
    return (urlsplit(row["original_link"] or row["naver_link"]).hostname or "").removeprefix("www.")


def keys(row):
    return article_keys(row) | {headline_key(dict(title=row["title"], date=row["published_at_utc"]))}


def count_days(rows):
    counts = Counter(timestamp(row).astimezone(NY).date() for row in rows)
    if not counts:
        raise UpdateError("기존 뉴스가 비어 있습니다.")
    first, last = min(counts), max(counts)
    for i in range((last - first).days + 1):
        counts.setdefault(first + timedelta(days=i), 0)
    return counts


def select(current, pool, target=15):
    """Prioritize underrepresented publishers and topics without removing originals."""
    counts = count_days(current)
    last = max(map(timestamp, current))
    thin = {day for day, count in counts.items() if count < target}
    seen, outlets, topics = set(), Counter(), Counter()
    for row in current:
        seen.update(keys(row))
        day = timestamp(row).astimezone(NY).date()
        if day in thin:
            outlets[day, publisher(row)] += 1
            topics[day, row["query_used"]] += 1
    choices = defaultdict(list)
    for row in pool:
        stamp = timestamp(row)
        day = stamp.astimezone(NY).date()
        if day not in thin or stamp > last:
            continue
        urls = [row[k] for k in ("naver_link", "original_link") if row[k]]
        if not urls or any(tag in link for tag in BLOCKED for link in urls):
            continue
        if any(urlsplit(u).scheme not in ("http", "https") or not urlsplit(u).hostname
               or urlsplit(u).username is not None or re.search(r"[\s\\\x00-\x1f]", u) for u in urls):
            continue
        title = row["title"].strip()
        if not title or not MARKET.search(title + " " + row["description"]):
            continue
        if row["query_used"] not in QUERIES and not MARKET.search(title):
            continue
        ids = keys(row)
        if None in ids or not seen.isdisjoint(ids):
            continue
        seen.update(ids)
        choices[day].append((publisher(row), row["query_used"], not MARKET.search(title),
                             dict(row, published_at_utc=stamp.isoformat())))
    selected = []
    for day, group in sorted(choices.items()):
        for _ in range(min(target - counts[day], len(group))):
            # Include already saved rows in both limits, even after reruns.
            eligible = [r for r in group if outlets[day, r[0]] < 2 and topics[day, r[1]] < 4]
            if not eligible:
                break
            best = min(eligible, key=lambda r: (outlets[day, r[0]], topics[day, r[1]], r[2],
                                                r[3]["published_at_utc"], r[3]["title"]))
            outlet, query, _, article = best
            group.remove(best)
            selected.append(article)
            outlets[day, outlet] += 1
            topics[day, query] += 1
    return selected


def show_stats(rows):
    days = count_days(rows)
    months = Counter()
    for day, count in days.items():
        months[day.strftime("%Y-%m")] += count
    share = sum(n for _, n in months.most_common(2)) / len(rows)
    print(f"{len(rows):,}건 · 3건 미만 {sum(v < 3 for v in days.values())}일 · "
          f"10건 미만 {sum(v < 10 for v in days.values())}일 · 상위 두 달 {share:.1%}")


def run(fetch=False, apply=False, target=15):
    with update_lock():
        directory = get_data_dir()
        current = list(read_rows(directory / NEWS_FILE, NEWS_FIELDS))
        days = count_days(current)
        if fetch and min(days.values()) < target:
            fetch_series(min(k for k, n in days.items() if n < target))
        added = select(current, candidates(), target)
        show_stats(current)
        print(f"보완 대상 {len({timestamp(r).astimezone(NY).date() for r in added})}일 · {len(added):,}건")
        show_stats(current + added)
        if apply:
            append_snapshot(directory, added)
        else:
            print("미리보기입니다. 현재 사용 중인 데이터는 변경하지 않았습니다.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="네이버 기사 후보를 로컬에 보관합니다.")
    parser.add_argument("--apply", action="store_true", help="보완분을 새 버전으로 적용합니다.")
    parser.add_argument("--target", type=int, choices=range(1, 51), metavar="1..50", default=15,
                        help="해당 날짜의 기존 자료를 포함한 보완 목표 건수입니다.")
    try:
        run(**vars(parser.parse_args()))
    except UpdateError as exc:
        raise SystemExit(str(exc)) from None
