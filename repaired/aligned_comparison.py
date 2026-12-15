"""Compare adjusted closes on each selected ETF's own news window."""
import math

import pandas as pd

from etf_match import direct_tickers
from price_windows import market_timestamp


COMPARISON_NOTICE = (
    "각 기준 ETF의 기사 시각에 맞춰 같은 거래일의 수정종가만 비교합니다. "
    "차이(%p)는 비교 ETF 수익률에서 기준 ETF 수익률을 뺀 값입니다. "
    "양수면 비교 ETF의 수익률이 기준보다 높고 음수면 낮습니다. "
    "비교 ETF가 기사에 언급됐다는 뜻은 아니며, 가격 차이만으로 기사의 영향을 판단할 수 없습니다."
)


def _close_index(prices, tickers, cutoff):
    """One sorted index per ETF for all anchors. Retain duplicates for validation."""
    result = {}
    selected = prices[prices["ticker"].isin(tickers)]
    for ticker, group in selected.groupby("ticker"):
        try:
            days = pd.DatetimeIndex(pd.to_datetime(group["date_kst"]))
            if days.tz is not None or days.hasnans or not days.equals(days.normalize()):
                raise ValueError("Daily exchange dates required")
            closes = (days + pd.Timedelta(hours=16)).tz_localize("America/New_York")
        except (TypeError, ValueError, OverflowError):
            result[ticker] = None
            continue
        quotes = pd.Series(group["adj_close"].array, index=closes)
        result[ticker] = quotes[closes <= cutoff].sort_index()
    return result


def _price_row(index, ticker, dates, anchor_pct=None):
    row = dict(ticker=ticker, status="invalid", start_price=None, end_price=None,
               pct_change=None, difference_pp=None)
    if ticker not in index:
        return {**row, "status": "missing"}
    if index[ticker] is None:
        return row
    values = index[ticker].loc[dates[0]:dates[-1]]
    if not values.index.is_unique:
        return row
    try:
        if any(pd.api.types.is_bool(v) for v in values):
            return row
        prices = [float(v) for v in values]
    except (TypeError, ValueError, OverflowError):
        return row
    if not all(math.isfinite(p) and p > 0 for p in prices):
        return row
    if values.empty or values.index[0] != dates[0] or values.index[-1] != dates[-1]:
        return {**row, "status": "missing"}
    if not values.index.equals(dates):
        return {**row, "status": "misaligned"}
    change = (prices[-1] / prices[0] - 1) * 100
    difference = change - anchor_pct if anchor_pct is not None else 0.0
    if not math.isfinite(change) or not math.isfinite(difference):
        return row
    return dict(ticker=ticker, status="complete", start_price=prices[0], end_price=prices[-1],
                pct_change=change, difference_pp=difference)


def _compare(index, tickers, anchor, window, cutoff):
    horizon = window.get("horizon_sessions")
    result = dict(anchor=anchor, event_at=window.get("event_at"), as_of=cutoff.isoformat(),
                  horizon_sessions=horizon, status="mismatch", rows=[])
    if (window.get("ticker") != anchor or type(horizon) is not int or horizon < 1
            or index.get(anchor) is None):
        return result

    # Reconstruct the last pre-event close and the Nth post-event close.
    # A stale window must not become the reference for other ETFs.
    try:
        event = market_timestamp(window["event_at"])
        if market_timestamp(window["as_of"]) != cutoff or event > cutoff:
            return result
        if "event_sources" in window and (
                not window["event_sources"] or market_timestamp(window["event_sources"][0]["date"]) != event):
            return result
        closes = index[anchor].index
        start = int(closes.searchsorted(event, side="right")) - 1
        available = len(closes) - start - 1
        if start < 0 or available < horizon:
            pending = "no_prior_close" if start < 0 else "awaiting_observations"
            if (window["status"] == pending and window.get("pct_change") is None
                    and window.get("available_post_event_closes", available) == available):
                result["status"] = pending
            return result
        if window["status"] != "complete":
            return result
        dates = closes[start:start + horizon + 1]
        sessions = [d.date().isoformat() for d in dates]
        if (window["start_date"] != sessions[0] or window["end_date"] != sessions[-1]
                or market_timestamp(window.get("start_close_at", dates[0])) != dates[0]
                or market_timestamp(window.get("end_close_at", dates[-1])) != dates[-1]
                or window.get("n_points", horizon + 1) != len(dates)):
            return result
        reference = _price_row(index, anchor, dates)
        if reference["status"] != "complete":
            return result
        for key in ("start_price", "end_price", "pct_change"):
            if pd.api.types.is_bool(window[key]) or not math.isclose(
                    reference[key], window[key], rel_tol=1e-12, abs_tol=1e-12):
                return result
    except (KeyError, TypeError, ValueError, OverflowError):
        return result

    peers = [_price_row(index, t, dates, reference["pct_change"]) for t in sorted(tickers - {anchor})]
    return {**result, "status": "complete", "start_date": sessions[0], "end_date": sessions[-1],
            "session_dates": sessions, "rows": [reference, *peers]}


def aligned_comparisons(prices, windows, question, *, as_of):
    """Use selected stocks and explicit supported ETF codes, even without a peer article."""
    tickers = set(windows) | direct_tickers(question)
    if not windows or len(tickers) < 2:
        return {}
    cutoff = market_timestamp(as_of)
    index = _close_index(prices, tickers, cutoff)
    return {ticker: _compare(index, tickers, ticker, window, cutoff)
            for ticker, window in windows.items()}


def comparison_lines(comparison):
    """Korean description shared by the example and exported Markdown."""
    reasons = {"awaiting_observations": "기사 이후 종가 관측 대기", "no_prior_close": "기사 직전 종가 없음",
               "mismatch": "기준 구간과 가격 자료가 일치하지 않음",
               "missing": "시작일 또는 종료일 종가 없음", "misaligned": "중간 거래일 불일치",
               "invalid": "중복 거래일 또는 유효하지 않은 수정종가"}
    yield (f"기준 기사 {comparison['event_at']} · 기사 이후 {comparison['horizon_sessions']}거래일 "
           f"· 관측 기준 {comparison['as_of']}")
    if comparison["status"] != "complete":
        yield "비교 보류 · " + reasons[comparison["status"]]
        return
    yield f"비교 구간 {comparison['start_date']} ~ {comparison['end_date']}"
    for row in comparison["rows"]:
        ticker = row["ticker"]
        if row["status"] != "complete":
            yield f"{ticker} 비교 보류 · {reasons[row['status']]}"
            continue
        direction = ("기준" if ticker == comparison["anchor"]
                     else f"기준 대비 {row['difference_pp']:+.2f}%p")
        yield (f"{ticker} · 수정종가 {row['start_price']:.6f} → {row['end_price']:.6f} "
               f"· 수익률 {row['pct_change']:+.2f}% · {direction}")
