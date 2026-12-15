"""Build the standalone ETF Lens page with the local, public article/price fields only."""
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import csv
import json
import math
from data_paths import DEMO, get_analysis_dir
from source_evidence import safe_article_url

HERE = Path(__file__).resolve().parent
ASSETS = HERE / "web"
OUTPUT = HERE.parent / "ETF 뉴스 분석.html"


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as csvfile:
        for row in csv.DictReader(csvfile):
            if path.parent == DEMO and row.get("source") != "synthetic":
                raise ValueError("데모에는 생성된 합성 데이터만 사용할 수 있습니다.")
            yield row


def snapshot(folder=None):
    folder = folder or get_analysis_dir()
    articles = []
    for row in read_csv(folder / "naver_economy_news_clean.csv"):
        stamp = datetime.fromisoformat(row["published_at_utc"])
        if stamp.tzinfo is None:
            raise ValueError("뉴스에 발행 시간대가 없습니다.")
        original = safe_article_url(row.get("original_link"))
        url = safe_article_url(row.get("naver_link")) or original
        # Field 5 records the original URL without repeating a long, identical address.
        # Keep the first four fields (including the ranking/deduplication URL) intact.
        articles.append([row["published_at_utc"], row["title"].strip(), row["description"].strip(),
                         url or "", True if original and original == url else original])
    articles.sort(key=lambda row: row[:4])
    ny = ZoneInfo("America/New_York")
    prices = {}
    for row in read_csv(folder / "price_long_3y.csv"):
        stock, day = row["ticker"].upper(), row["date_kst"]
        close = float(row["adj_close"])
        if not math.isfinite(close) or close <= 0:
            raise ValueError(f"Invalid closing price {stock} {day}")
        stamp = datetime.fromisoformat(day).replace(hour=16, tzinfo=ny)
        prices.setdefault(stock, []).append([day, close, int(stamp.timestamp() * 1000)])
    for ticker, series in prices.items():
        series.sort()
        if len({it[0] for it in series}) != len(series):
            raise ValueError(f"Duplicate date in {ticker}")
    profiles = {row["ticker"]: row["name"] for row in read_csv(folder / "etf_profile.csv")
                if row["ticker"] in prices}
    if not articles or not prices or "SPY" not in profiles or set(prices) != set(profiles):
        raise ValueError("뉴스, ETF 가격 또는 종목 정보가 부족합니다.")
    return dict(news=articles, prices=prices, profiles=profiles, version=folder.name)


def inline_json(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace("<", r"\u003c")


def build(folder=None, output=OUTPUT):
    if output.resolve() == (DEMO.parent / "etf-lens.html").resolve() and folder != DEMO:
        raise ValueError("공개 HTML은 demo/build.py로만 생성하세요.")
    text = (ASSETS / "index.html").read_text(encoding="utf8")
    for placeholder, filename in [("/* STYLE */", "style.css"), ("/* ALIGNED_STYLE */", "aligned.css"),
                                  ("/* FLOW_STYLE */", "event_flow.css"), ("/* EVENT_FLOW */", "event_flow.js"),
                                  ("/* FLOW_PLOT */", "flow_plot.js"),
                                  ("/* BENCHMARK_PLOT */", "benchmark_plot.js"),
                                  ("/* EXCESS_STYLE */", "excess_history.css"),
                                  ("/* EXCESS_HISTORY */", "excess_history.js"),
                                  ("/* RATE_EVENTS */", "rate_events.js"),
                                  ("/* HISTORY_EVENT */", "history_event.js"),
                                  ("/* HISTORY_STATS */", "history_stats.js"), ("/* QUERY_INTENT */", "query_intent.js"),
                                  ("/* SEARCH */", "search.js"),
                                  ("/* INSIGHTS */", "insights.js"), ("/* EVIDENCE */", "evidence.js"),
                                  ("/* ALIGNED */", "aligned.js"), ("/* APP */", "ui.js")]:
        asset = (ASSETS / filename).read_text(encoding="utf8")
        embedded = {"search.js": ("ticker_rules", "relevance_rules", "word_rules"),
                    "history_event.js": ("history_event_rules",),
                    "query_intent.js": ("intent_rules",), "rate_events.js": ("rate_rules",)}
        if filename == "query_intent.js":
            tickers = json.loads((ASSETS / "ticker_rules.json").read_text(encoding="utf8"))
            asset = asset.replace("/* INTENT_CODES */null", inline_json(list(tickers)))
        for name in embedded.get(filename, ()):
            rules = json.loads((ASSETS / (name + ".json")).read_text(encoding="utf8"))
            marker = f"/* {name.upper()} */null"
            assert asset.count(marker) == 1
            asset = asset.replace(marker, inline_json(rules))
        assert placeholder in text and "</script" not in asset.lower()
        text = text.replace(placeholder, asset)
    data = snapshot(folder)
    text = text.replace("<!-- DATA -->", inline_json(data))
    temp = output.with_suffix(".html.tmp")
    temp.write_text(text, encoding="utf8", newline="\n")
    temp.replace(output)
    print(output.name, output.stat().st_size, "bytes")


if __name__ == "__main__":
    build()
