"""ETF Lens 수동 갱신. 실행 예: python -B repaired/update_data.py --source all"""
import argparse
from contextlib import contextmanager
import csv
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import html
import math
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from data_paths import FILES, STORE, get_data_dir, publish_snapshot


ENV_FILE = Path(__file__).resolve().parent.parent / ".env"
NEWS_FILE = "naver_economy_news_clean.csv"
PRICE_FILE = "price_long_3y.csv"
NEWS_FIELDS = ("published_at_utc", "title_raw", "title", "description_raw", "description",
               "naver_link", "original_link", "query_used")
PRICE_FIELDS = ("date_kst", "ticker", "adj_close")
# 원본 수집 노트북의 공개 검색어와 종목만 요청한다. 사용자가 입력한 질문이나 CSV 본문은 보내지 않는다.
TOPICS = ("경제", "금리", "물가", "인플레이션", "디스인플레이션", "환율", "원달러", "유가",
          "증시", "주식", "주가", "코스피", "국채", "채권", "연준", "미국 경제", "고용",
          "실업률", "소비", "수출", "무역")
ANCHORS = TOPICS + ("금융", "경기", "코스닥")
TICKERS = ("ARKK", "BITO", "DIA", "GLD", "QQQ", "SLV", "SPY", "TQQQ",
           "XLE", "XLF", "XLK", "XLV", "XLY")
DAY = timedelta(days=1)


class UpdateError(Exception):
    """사용자에게 표시해도 되는 오류만 담는다."""


@contextmanager
def update_lock():
    """파일의 존재 여부 대신 OS 잠금을 사용해 비정상 종료 후에도 재시도할 수 있다."""
    STORE.mkdir(exist_ok=True)
    with (STORE / ".update.lock").open("a+b") as lock:
        if lock.tell() == 0:
            lock.write(b"0")
            lock.flush()
        lock.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise UpdateError("이미 갱신 중이거나 잠금 파일에 접근할 수 없습니다.") from None
        yield  # 파일을 닫으면 잠금도 풀린다.


def read_rows(path, fields):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if tuple(reader.fieldnames or ()) != fields:
            raise UpdateError(f"{path.name}의 열 구성이 잘못되었습니다.")
        for row in reader:
            if None in row or None in row.values():
                raise UpdateError(f"{path.name}의 열 개수가 맞지 않습니다.")
            yield row


def naver_headers():
    keys = ("NAVER_CLIENT_ID", "NAVER_CLIENT_SECRET")
    values = [os.getenv(k, "").strip() for k in keys]
    if not all(values) and ENV_FILE.is_file():
        from dotenv import dotenv_values
        local = dotenv_values(ENV_FILE, encoding="utf-8-sig", interpolate=False)
        values = [v or (local.get(k) or "").strip() for k, v in zip(keys, values)]
    if not all(values):
        raise UpdateError("환경 변수 또는 프로젝트 .env에 NAVER_CLIENT_ID와 "
                          "NAVER_CLIENT_SECRET을 모두 설정하세요.")
    return {"X-Naver-Client-Id": values[0], "X-Naver-Client-Secret": values[1]}


def fetch_page(query, start, headers, *, allow_no_matches=False):
    import requests
    try:
        response = requests.get(
            "https://openapi.naver.com/v1/search/news.json", headers=headers,
            params={"query": query, "display": 100, "start": start, "sort": "date"},
            timeout=(5, 15), allow_redirects=False)
        if response.status_code in (401, 403):
            raise UpdateError("네이버 인증 정보와 검색 API 사용 권한을 확인하세요.")
        if response.status_code == 429:
            raise UpdateError("네이버 검색 요청 한도에 도달했습니다. 나중에 다시 시도하세요.")
        if response.status_code != 200:
            raise UpdateError(f"네이버 검색에 실패했습니다 (HTTP {response.status_code}).")
        page = response.json()
    except (requests.RequestException, ValueError):
        raise UpdateError("네이버 검색에 연결할 수 없거나 응답을 읽지 못했습니다.") from None
    if not isinstance(page, dict) or page.get("start") != start or type(page.get("total")) is not int:
        raise UpdateError("네이버 검색 응답 형식이 잘못되었습니다.")
    items, total = page.get("items"), page["total"]
    if allow_no_matches and start == 1 and total == 0 and items == []:
        return [], 0
    if not isinstance(items, list) or not items or len(items) != min(100, total - start + 1):
        raise UpdateError("네이버 검색 결과가 비었거나 일부만 도착했습니다.")
    return items, total


def clean_text(text):
    return " ".join(re.sub(r"<[^>]+>", " ", html.unescape(text)).split())


def parse_article(item, query):
    try:
        stamp = parsedate_to_datetime(item["pubDate"])
        if stamp.tzinfo is None:
            raise ValueError
        stamp = stamp.astimezone(timezone.utc)
        title, desc = item["title"], item["description"]
        link, original = item["link"].strip(), item.get("originallink", "").strip()
        for url in {link, original} - {""}:
            parts = urlsplit(url)
            if (parts.scheme not in ("http", "https") or not parts.hostname or parts.username is not None
                    or re.search(r"[\s\\\x00-\x1f]", url)):
                raise ValueError
        if not (link or original) or not clean_text(title) or "\x00" in title + desc:
            raise ValueError
        return dict(zip(NEWS_FIELDS, (stamp.isoformat(), title, clean_text(title), desc, clean_text(desc),
                                      link, original, query)))
    except (KeyError, TypeError, AttributeError, ValueError, OverflowError):
        raise UpdateError("네이버 기사 날짜, 제목 또는 링크가 올바르지 않습니다.") from None


def article_keys(row):
    urls = {row["naver_link"], row["original_link"]} - {""}
    domain = urlsplit(row["original_link"] or row["naver_link"]).hostname
    day = datetime.fromisoformat(row["published_at_utc"]).astimezone(ZoneInfo("Asia/Seoul")).date()
    return urls | {(day, domain, row["title"])}


def update_news(path, headers, now):
    started = time.monotonic()
    seen, latest = set(), {}
    for row in read_rows(path, NEWS_FIELDS):
        stamp = datetime.fromisoformat(row["published_at_utc"])
        if stamp.tzinfo is None or stamp > now or not row["title"].strip():
            raise UpdateError("기존 뉴스의 발행 시각 또는 제목을 확인하세요.")
        seen.update(article_keys(row))
        query = row["query_used"]
        latest[query] = max(stamp, latest.get(query, stamp))
    if not latest:
        raise UpdateError("기존 뉴스가 비어 있습니다.")

    print("네이버 검색은 검색어당 최근 최대 1,000건입니다. 과거 공백이 모두 채워지지는 않습니다.")
    previous = saved_latest = max(latest.values())
    additions, newest = [], None
    for index, topic in enumerate(TOPICS, 1):
        print(f"뉴스 검색 {index}/{len(TOPICS)} · {topic}", flush=True)
        query = f'"{topic}" "경제"' if topic != "경제" else '"경제"'
        # 뒤늦게 검색에 노출되는 기사에 대비해 이전 수집과 하루를 겹친다.
        cutoff = latest.get(query, previous) - DAY
        for start in range(1, 1001, 100):
            if index > 1 or start > 1:
                time.sleep(0.35)
            items, total = fetch_page(query, start, headers)
            reached_cutoff = False
            for item in items:
                row = parse_article(item, query)
                stamp = datetime.fromisoformat(row["published_at_utc"])
                if stamp > now + timedelta(seconds=time.monotonic() - started):
                    raise UpdateError("미래 시각의 기사가 있습니다. PC 시계를 확인하세요.")
                if stamp < cutoff:
                    reached_cutoff = True
                    continue
                urls = row["naver_link"] + " " + row["original_link"]
                if any(s in urls for s in ("entertain.naver.com", "sports.naver.com", "/entertain/", "/sports/")):
                    continue
                if not any(k in row["title"] + " " + row["description"] for k in ANCHORS):
                    continue
                newest = max(newest or stamp, stamp)
                keys = article_keys(row)
                if seen.isdisjoint(keys):
                    additions.append(row)
                    seen.update(keys)
                    saved_latest = max(saved_latest, stamp)
            if reached_cutoff or start + len(items) > total:
                break
    if not newest or newest < previous or saved_latest < now - 3 * DAY:
        raise UpdateError("최신 경제 기사를 확인하지 못했습니다. 검색 결과와 PC 시계를 확인하세요.")
    if not additions:
        print("추가할 새 기사가 없습니다.")
        return False
    # 이미 보관된 행의 내용과 순서를 그대로 유지한다.
    with path.open("rb") as stream:
        stream.seek(-1, os.SEEK_END)
        needs_newline = stream.read() not in (b"\r", b"\n")
    with path.open("a", encoding="utf-8", newline="") as stream:
        if needs_newline:
            stream.write("\n")
        csv.DictWriter(stream, fieldnames=NEWS_FIELDS).writerows(additions)
    print(f"새 기사 {len(additions):,}건 확인 · 최근 발행 {saved_latest:%Y-%m-%d %H:%M} UTC")
    return True


def download_prices(start, end):
    import yfinance as yf
    try:
        frame = yf.download(list(TICKERS), start=start.isoformat(), end=end.isoformat(),
                            interval="1d", auto_adjust=False, threads=False, progress=False,
                            group_by="column", timeout=15)
        return frame["Adj Close"]
    except Exception:
        raise UpdateError("Yahoo Finance에서 수정 종가를 가져오지 못했습니다.") from None


def check_price(value):
    try:
        value = float(value)
    except (ValueError, TypeError, OverflowError):
        raise UpdateError("숫자가 아닌 수정 종가가 있습니다.") from None
    if not math.isfinite(value) or value <= 0:
        raise UpdateError("누락되었거나 유효하지 않은 수정 종가가 있습니다.")
    return value


def update_prices(path, now):
    ny = now.astimezone(ZoneInfo("America/New_York"))
    # date_kst는 기존 열 이름이다. 실제 값은 뉴욕 거래일이며 end는 조회에서 제외된다.
    end = ny.date() + (DAY if ny.hour >= 16 else timedelta(0))
    old = {ticker: {} for ticker in TICKERS}
    for row in read_rows(path, PRICE_FIELDS):
        ticker, day = row["ticker"], date.fromisoformat(row["date_kst"])
        if ticker not in old or day in old[ticker] or day >= end:
            raise UpdateError("기존 가격에 잘못된 종목, 중복 또는 미래 거래일이 있습니다.")
        old[ticker][day] = check_price(row["adj_close"])
    sessions = set(old["SPY"])
    if not sessions or any(series.keys() != sessions for series in old.values()):
        raise UpdateError("기존 13개 ETF의 거래일이 일치하지 않습니다.")

    # 배당·분할에 따라 과거 수정 종가도 달라지므로 전체 기간을 한 번에 교체한다.
    first = min(sessions)
    print(f"ETF {len(TICKERS)}종 수정 종가 확인 · {first} ~ {end - DAY} (뉴욕)", flush=True)
    frame = download_prices(first, end)
    if frame.empty or not frame.columns.is_unique or set(frame.columns) != set(TICKERS):
        raise UpdateError("13개 ETF의 수정 종가를 모두 받지 못했습니다.")
    days = [stamp.date() for stamp in frame.index]
    if (not frame.index.is_monotonic_increasing or not frame.index.equals(frame.index.normalize())
            or len(set(days)) != len(days)
            or days[0] != first or days[-1] >= end or any(day.weekday() >= 5 for day in days)
            or not sessions.issubset(days)):
        raise UpdateError("거래일이 누락·중복되었거나 요청 범위를 벗어났습니다.")
    # SPY를 포함한 모든 종목이 동시에 빠진 경우를 점검한다. 휴장일 한 평일은 허용한다.
    for left, right in zip(days, days[1:] + [end]):
        gap = (right - left).days
        if gap > 4 or sum((left + DAY * n).weekday() < 5 for n in range(1, gap)) > 1:
            raise UpdateError("가격 자료가 오래되었거나 거래일 사이에 긴 공백이 있습니다.")
    rows = [(day, ticker, check_price(value)) for ticker in TICKERS
            for day, value in zip(days, frame[ticker], strict=True)]
    if all(old[ticker].get(day) == value for day, ticker, value in rows):
        print("가격 변경이 없습니다.")
        return False
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(PRICE_FIELDS)
        writer.writerows(rows)
    print(f"수정 종가 {len(rows):,}건 확인 · 최근 거래일 {days[-1]}")
    return True


def update(source):
    with update_lock(), tempfile.TemporaryDirectory() as scratch:
        stage = Path(scratch)
        current = get_data_dir()
        for name in FILES:
            shutil.copyfile(current / name, stage / name)
        changed = False
        if source in ("news", "all"):
            changed = update_news(stage / NEWS_FILE, naver_headers(), datetime.now(timezone.utc))
        if source in ("prices", "all"):
            changed |= update_prices(stage / PRICE_FILE, datetime.now(timezone.utc))
        if changed:
            publish_snapshot(stage)
            print("데이터 갱신 완료. 열려 있는 분석 HTML 또는 실행 중인 앱을 다시 여세요.")
        else:
            print("변경된 자료가 없어 현재 버전을 유지합니다.")


def main(argv=None):
    parser = argparse.ArgumentParser(description="ETF Lens 뉴스와 수정 종가를 수동으로 갱신합니다.")
    parser.add_argument("--source", choices=("all", "news", "prices"), required=True,
                        help="all은 뉴스와 가격, news는 뉴스, prices는 가격만 갱신합니다.")
    args = parser.parse_args(argv)
    try:
        update(args.source)
        return 0
    except UpdateError as exc:
        message = str(exc)
    except KeyboardInterrupt:
        message = "사용자가 갱신을 취소했습니다."
    except ImportError:
        message = "requests, python-dotenv, yfinance 설치를 확인하세요."
    except OSError:
        message = "자료 파일과 저장 폴더의 권한, 사용 중인 HTML 파일을 확인하세요."
    except Exception:
        # 원격 오류·헤더·인증 정보는 화면이나 로그에 출력하지 않는다.
        message = "자료 형식, PC 시간대 또는 네트워크 연결을 확인하세요."
    print(f"갱신 중단 · {message}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
