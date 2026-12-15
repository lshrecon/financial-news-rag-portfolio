"""Select disjoint historical returns and summarize their observed distribution."""
from collections import Counter
import math
from numbers import Real
from statistics import fmean, median

import pandas as pd

from price_windows import market_timestamp, observable_price_rows
from source_evidence import document_source
from history_event import resolve_history_event, with_event_evidence


def _finite(value):
    return isinstance(value, Real) and not isinstance(value, bool) and math.isfinite(value)


def _pair_spy(rows, prices, ticker):
    """Pair all N+1 closes from the previously cutoff-filtered price series."""
    def series(code):
        selected = prices.loc[prices["ticker"] == code, ["date_kst", "adj_close"]]
        return selected.set_index("date_kst")["adj_close"].sort_index()

    if ticker != "SPY" and rows:
        target, spy = series(ticker), series("SPY")
    for row in rows:
        row["spy_pct"] = row["excess_pp"] = None
        if ticker == "SPY":
            continue
        start, end = pd.Timestamp(row["start_date"]), pd.Timestamp(row["end_date"])
        quotes, reference = target.loc[start:end], spy.loc[start:end]
        if (len(quotes) != row["horizon_sessions"] + 1 or not quotes.index.is_unique
                or not reference.index.equals(quotes.index)
                or not all(_finite(x) and x > 0 for values in (quotes, reference) for x in values)):
            continue
        change = (float(reference.iloc[-1]) / float(reference.iloc[0]) - 1) * 100
        excess = row["pct_change"] - change
        if math.isfinite(excess):
            row["spy_pct"], row["excess_pp"] = change, excess


def select_history(documents, prices, ticker, as_of, horizon, limit, event_class, get_price_window,
                   *, reference_event=None):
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
        if reference_event:
            event = resolve_history_event(doc.metadata.get("title"), doc.page_content, ticker)
            source = with_event_evidence(source, event)
        sources = selected[start]["sources"]
        if not any(item["source_id"] == source["source_id"] for item in sources):
            sources.append(source)
        if len(selected) >= limit:
            break
    rows = [selected[i] for i in sorted(selected, reverse=True)]
    _pair_spy(rows, observed, ticker)
    return rows


def _sample_flags(rows):
    n = len(rows)
    months = Counter(row["start_date"][:7] for row in rows)
    peak, month = max(((count, key) for key, count in months.items()), default=(0, None))
    return {"small_sample": 0 < n < 10, "peak_month": month, "peak_n": peak,
            "concentrated": n >= 5 and peak * 2 >= n}


def summarize_history(rows):
    """All returns are percentages, benchmark differences are percentage points."""
    changes = [row["pct_change"] for row in rows]
    excess = [row["excess_pp"] for row in rows if row.get("excess_pp") is not None]
    n = len(changes)
    up, down = sum(x > 0 for x in changes), sum(x < 0 for x in changes)
    flat = n - up - down
    return {
        "n": n, "up": up, "down": down, "flat": flat,
        "up_pct": 100 * up / n if n else None, "down_pct": 100 * down / n if n else None,
        "flat_pct": 100 * flat / n if n else None,
        "mean_pct": fmean(changes) if n else None, "median_pct": median(changes) if n else None,
        "min_pct": min(changes, default=None), "max_pct": max(changes, default=None),
        "spy_n": len(excess), "mean_excess_pp": fmean(excess) if excess else None,
        **_sample_flags(rows),
    }


def summarize_excess(rows):
    """Count only finite, reconciled differences from distinct historical windows."""
    paired = []
    for row in rows:
        etf, spy, gap = (row.get(key) for key in ("pct_change", "spy_pct", "excess_pp"))
        if all(map(_finite, (etf, spy, gap))) and abs(gap - (etf - spy)) <= 1e-8:
            paired.append(row)
    values = [float(row["excess_pp"]) for row in paired]
    n = len(values)
    above, below = sum(v > 0 for v in values), sum(v < 0 for v in values)
    equal = n - above - below
    return {
        "total": len(rows), "n": n, "excluded": len(rows) - n,
        "above": above, "equal": equal, "below": below,
        "above_pct": 100 * above / n if n else None,
        "equal_pct": 100 * equal / n if n else None,
        "below_pct": 100 * below / n if n else None,
        "mean_pp": fmean(values) if n else None, "median_pp": median(values) if n else None,
        "min_pp": min(values, default=None), "max_pp": max(values, default=None),
        **_sample_flags(paired),
    }


EXCESS_NOTICE = (
    "각 과거 구간의 ETF 수익률에서 같은 거래일의 SPY 수익률을 뺀 차이입니다. "
    "종가가 모두 확인된 구간만 비율과 분포에 사용합니다. "
    "과거에 SPY 수익률을 웃돈 비율로 앞으로의 성과를 예측할 수 없습니다."
)


def describe_excess(ticker, stats):
    if ticker == "SPY":
        return ""
    n = stats["n"]
    parts = [f"- {ticker} 과거 {stats['total']}개 구간 중 SPY 비교 {n}개",
             f"제외 {stats['excluded']}개"]
    if not n:
        return " · ".join([*parts, "비교 자료 부족"])
    for key, label in (("above", "상회"), ("equal", "동일"), ("below", "하회")):
        parts.append(f"{label} {stats[key]}개({stats[key + '_pct']:.1f}%)")
    for key, label in (("mean_pp", "평균"), ("median_pp", "중앙값"),
                       ("min_pp", "최저"), ("max_pp", "최고")):
        parts.append(f"{label} {stats[key]:+.2f}%p")
    if stats["small_sample"]:
        parts.append("표본 부족(비교 구간 10개 미만)")
    if stats["concentrated"]:
        parts.append(f"시기 편중({stats['peak_month']} 시작 {stats['peak_n']}개)")
    return " · ".join(parts)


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
