"""Select disjoint historical returns and summarize their observed distribution."""
from collections import Counter
import math
from statistics import fmean, median

import pandas as pd

from price_windows import market_timestamp, observable_price_rows
from source_evidence import document_source


def _pair_spy(rows, prices, ticker):
    """Use only the same two observed sessions. Missing quotes never become zero."""
    quotes = {}
    if ticker != "SPY":
        spy = prices[prices["ticker"] == "SPY"]
        spy = spy[~spy["date_kst"].duplicated(keep=False)]
        closes = pd.to_numeric(spy["adj_close"], errors="coerce")
        quotes = {d.date().isoformat(): float(v) for d, v in zip(spy["date_kst"], closes)
                  if pd.notna(v) and math.isfinite(v) and v > 0}
    for row in rows:
        start, end = quotes.get(row["start_date"]), quotes.get(row["end_date"])
        change = (end / start - 1) * 100 if start and end else None
        row["spy_pct"] = change
        row["excess_pp"] = row["pct_change"] - change if change is not None else None


def select_history(documents, prices, ticker, as_of, horizon, limit, event_class, get_price_window):
    """Scan relevance order once. Count intervals, not articles, towards the limit."""
    if limit <= 0:
        return []
    if type(horizon) is not int or horizon < 1:
        raise ValueError("horizon must be a positive integer")
    ticker = ticker.strip().upper()
    # Build the same New York close index as event_price_window once. Only
    # selected windows need full price validation, timestamps and evidence.
    observed = observable_price_rows(prices[prices["ticker"].isin([ticker, "SPY"])], as_of)
    series = observed[observed["ticker"] == ticker].sort_values("date_kst")
    if series["date_kst"].duplicated().any():
        raise ValueError("Duplicate session dates for the selected ticker")
    closes = pd.DatetimeIndex(series["date_kst"] + pd.Timedelta(hours=16)).tz_localize("America/New_York")
    selected = {}
    for doc in documents:
        timestamp = market_timestamp(doc.metadata["date"])
        start = int(closes.searchsorted(timestamp, side="right")) - 1
        end = start + horizon
        if start < 0 or end >= len(closes):
            continue
        # Every interval has the same horizon. Sharing one endpoint is fine
        # because daily returns live on (start, end], not [start, end].
        if start not in selected:
            if any(abs(start - previous) < horizon for previous in selected):
                continue
            info = get_price_window(ticker, timestamp, window=horizon, as_of=as_of,
                                    prices=series.iloc[start:end + 1])
            if info["status"] != "complete":
                continue
            selected[start] = {**info, "event_class": event_class, "sources": []}
        source = document_source(doc)
        sources = selected[start]["sources"]
        if not any(item["source_id"] == source["source_id"] for item in sources):
            sources.append(source)
        if len(selected) >= limit:
            break
    rows = [selected[i] for i in sorted(selected, reverse=True)]
    _pair_spy(rows, observed, ticker)
    return rows


def summarize_history(rows):
    """All returns are percentages, benchmark differences are percentage points."""
    changes = [row["pct_change"] for row in rows]
    excess = [row["excess_pp"] for row in rows if row.get("excess_pp") is not None]
    n = len(changes)
    up, down = sum(x > 0 for x in changes), sum(x < 0 for x in changes)
    flat = n - up - down
    months = Counter(row["start_date"][:7] for row in rows)
    peak, month = max(((count, key) for key, count in months.items()), default=(0, None))
    return {
        "n": n, "up": up, "down": down, "flat": flat,
        "up_pct": 100 * up / n if n else None, "down_pct": 100 * down / n if n else None,
        "flat_pct": 100 * flat / n if n else None,
        "mean_pct": fmean(changes) if n else None, "median_pct": median(changes) if n else None,
        "min_pct": min(changes, default=None), "max_pct": max(changes, default=None),
        "spy_n": len(excess), "mean_excess_pp": fmean(excess) if excess else None,
        "small_sample": 0 < n < 10, "peak_month": month, "peak_n": peak,
        "concentrated": n >= 5 and peak * 2 >= n,
    }


def describe_history(ticker, stats):
    n = stats["n"]
    if not n:
        return f"- {ticker} 비교 가능한 과거 구간이 없습니다."
    parts = [
        f"- {ticker} 과거 {n}개 구간",
        f"상승 {stats['up']}건({stats['up_pct']:.1f}%)",
        f"하락 {stats['down']}건({stats['down_pct']:.1f}%)",
        f"보합 {stats['flat']}건({stats['flat_pct']:.1f}%)",
        f"평균 {stats['mean_pct']:+.2f}%",
        f"중앙값 {stats['median_pct']:+.2f}%",
        f"최저 {stats['min_pct']:+.2f}%",
        f"최고 {stats['max_pct']:+.2f}%",
    ]
    if ticker != "SPY":
        parts.append(f"SPY 대비 평균 {stats['mean_excess_pp']:+.2f}%p ({stats['spy_n']}/{n}건)"
                     if stats["spy_n"] else "같은 기간의 SPY 비교 자료 없음")
    if stats["small_sample"]:
        parts.append("표본 부족")
    if stats["concentrated"]:
        parts.append(f"시기 편중({stats['peak_month']} 시작 {stats['peak_n']}건)")
    return " · ".join(parts)
