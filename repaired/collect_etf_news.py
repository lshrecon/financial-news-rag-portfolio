"""Supplement the archive with explicit ETF mentions. No flags = offline preview."""
import argparse
from collections import Counter
import csv
import re
import time
from urllib.parse import unquote, urlsplit

from backfill_news import NY, append_snapshot, timestamp
from data_paths import STORE, get_data_dir
from source_evidence import headline_key
from update_data import (NEWS_FIELDS, NEWS_FILE, TICKERS, UpdateError, article_keys, fetch_page,
                         naver_headers, parse_article, read_rows, update_lock)

CACHE = STORE / ".etf_candidates.csv"
QUERIES = {f'"{t}" "ETF"': t for t in TICKERS}
DAILY_LIMIT = 2
# A token tracking a fund on a blockchain is a separate instrument.
TOKENIZED = re.compile(r"로빈후드\s*(?:온체인|체인)|주식\s*토큰|토큰화\s*(?:증권|주식|ETF)|\)\s*토큰(?:이|을|의|은|\s)", re.I)
ETF_CUE = re.compile(r"(?<![A-Za-z0-9])ETFs?(?![A-Za-z0-9])|상장\s*지수\s*펀드", re.I)
CODE = re.compile(r"(?<![A-Za-z0-9])(" + "|".join(TICKERS) + r")(?![A-Za-z0-9])", re.I)
BLOCKED = re.compile(r"(?:^|[./])(?:[emn]?sports?|entertain(?:ment)?)(?:[./]|$)", re.I)


def mentions(row):
    return set(CODE.findall((row["title"] + "\n" + row["description"]).upper()))


def valid_links(row):
    links = {row["naver_link"], row["original_link"]} - {""}
    for link in links:
        try:
            parsed = urlsplit(link)
            if (parsed.scheme not in {"https", "http"} or not parsed.hostname
                    or parsed.username is not None or parsed.port == 0
                    or re.search(r"[\s\\\x00-\x1f\x7f]", link)
                    or BLOCKED.search(parsed.hostname + unquote(parsed.path))):
                return False
        except ValueError:
            return False
    return bool(links)


def fetch_candidates():
    """One date-sorted page per ticker. Replace the old cache only after all queries succeed."""
    if CACHE.is_file() and 0 <= time.time() - CACHE.stat().st_mtime < 86400:
        print("24시간 이내의 검색 결과를 재사용합니다. 네이버 요청 0회")
        return
    headers = naver_headers()
    batch = []
    for i, (query, ticker) in enumerate(QUERIES.items()):
        if i:
            time.sleep(.4)
        items, _ = fetch_page(query, 1, headers, allow_no_matches=True)
        parsed = []
        for item in items:
            try:
                parsed.append(parse_article(item, query))
            except UpdateError:
                continue
        if items and not parsed:
            raise UpdateError(f"{ticker} 검색 응답을 읽을 수 없습니다. 이전 후보를 유지합니다.")
        batch.extend(parsed)
        print(f"{ticker} · 후보 {len(parsed)}건 · 형식 오류 제외 {len(items)-len(parsed)}건", flush=True)
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    temp = CACHE.with_suffix(".tmp")
    with temp.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=NEWS_FIELDS)
        writer.writeheader()
        writer.writerows(batch)
    temp.replace(CACHE)


def identifiers(row):
    return article_keys(row) | {headline_key({"title": row["title"], "date": row["published_at_utc"]})}


def select(current, candidates):
    if not current:
        raise UpdateError("기존 뉴스가 비어 있습니다.")
    seen, counts = set(), Counter()
    first = last = timestamp(current[0])
    for row in current:
        stamp = timestamp(row)
        first, last = min(first, stamp), max(last, stamp)
        seen.update(identifiers(row))
        counts.update((stamp.astimezone(NY).date(), t) for t in mentions(row))
    start = first.astimezone(NY).date()
    ranked = []
    for row in candidates:
        try:
            stamp = timestamp(row)
        except (ValueError, OverflowError, UpdateError):
            continue
        day = stamp.astimezone(NY).date()
        if day < start or stamp > last or not valid_links(row):
            continue
        ticker = QUERIES.get(row["query_used"])
        codes = mentions(row)
        text = row["title"] + "\n" + row["description"]
        if (not row["title"].strip() or "\x00" in text or ticker not in codes
                or not ETF_CUE.search(text) or TOKENIZED.search(text)):
            continue
        in_title = ticker in CODE.findall(row["title"].upper())
        ranked.append((in_title, stamp, day, codes, row))

    added = []
    for _, stamp, day, codes, row in sorted(ranked, key=lambda x: x[:2], reverse=True):
        if any(counts[day, t] >= DAILY_LIMIT for t in codes):
            continue
        keys = identifiers(row)
        if None in keys or not seen.isdisjoint(keys):
            continue
        counts.update((day, t) for t in codes)
        seen.update(keys)
        added.append(dict(row, published_at_utc=stamp.isoformat()))
    return added


def run(fetch=False, apply=False):
    with update_lock():
        directory = get_data_dir()
        if fetch:
            fetch_candidates()
        if not CACHE.is_file():
            print("저장된 후보가 없습니다. --fetch로 먼저 수집하세요.")
            return
        current = list(read_rows(directory / NEWS_FILE, NEWS_FIELDS))
        added = select(current, read_rows(CACHE, NEWS_FIELDS))
        counts = Counter(t for row in added for t in mentions(row))
        print("추가 기사 내 코드 언급 건수 (한 기사에 여러 코드 가능)")
        print(" · ".join(f"{t} {counts[t]}" for t in TICKERS))
        print(f"추가 가능 {len(added):,}건 · 반영 후 {len(current)+len(added):,}건")
        if apply:
            append_snapshot(directory, added)
        else:
            print("미리보기입니다. 현재 데이터는 변경하지 않았습니다.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="네이버에서 ETF 13종의 검색 결과를 보관합니다.")
    parser.add_argument("--apply", action="store_true", help="보관된 후보를 검증해 새 버전으로 적용합니다.")
    try:
        run(**vars(parser.parse_args()))
    except UpdateError as exc:
        raise SystemExit(str(exc)) from None
