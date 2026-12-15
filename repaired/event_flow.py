"""Daily adjusted closes on both sides of the ETF's selected article."""
import math

import pandas as pd

from aligned_comparison import _close_index, _compare
from price_windows import market_timestamp


FLOW_NOTICE = (
    "기사 시각까지 확인된 마지막 수정종가를 기준으로 전후 각 N거래일의 수익률을 계산합니다. "
    "뉴욕 16시 정규장 마감을 가정하며 조기 폐장은 반영하지 않습니다. "
    "장중 기사라면 이후 구간에 기사 발표 전 당일 움직임도 포함됩니다. "
    "각 구간의 SPY 대비 초과수익률(%p)은 선택한 ETF 수익률에서 같은 거래일의 SPY 수익률을 뺀 값입니다. "
    "양수는 ETF 수익률이 SPY보다 높았다는 뜻이며, 두 종목 모두 하락해도 양수일 수 있습니다. "
    "등락이나 수익률 차이만으로 기사의 영향을 판단할 수 없습니다."
)


def _empty_side(status):
    return dict(status=status, start_date=None, end_date=None,
                start_price=None, end_price=None, pct_change=None)


def _price(value):
    if not pd.api.types.is_scalar(value) or pd.api.types.is_bool(value):
        return None
    try:
        price = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return price if math.isfinite(price) and price > 0 else None


def _point(quotes, close, offset):
    price = _price(quotes.loc[close])
    if price is not None:
        return dict(offset=offset, date=close.date().isoformat(), price=price)


def _side(quotes, sessions, at, baseline, horizon, step):
    """Walk out from the baseline, stopping at the first unobserved close."""
    points = []
    for distance in range(1, horizon + 1):
        offset = step * distance
        if not 0 <= at + offset < len(sessions):
            reason = "insufficient_history" if step < 0 else "awaiting_observations"
            return _empty_side(reason), points
        close = sessions[at + offset]
        if close not in quotes.index:
            return _empty_side("missing"), points
        point = _point(quotes, close, offset)
        if point is None:
            return _empty_side("invalid"), points
        points.append(point)
    start, end = (points[-1], baseline) if step < 0 else (baseline, points[-1])
    change = (end["price"] / start["price"] - 1) * 100
    if not math.isfinite(change):
        return _empty_side("invalid"), points
    return dict(status="complete", start_date=start["date"], end_date=end["date"],
                start_price=start["price"], end_price=end["price"], pct_change=change), points


def _direction(before, after):
    if before is None or after is None:
        return None
    if before == 0:
        return "flat_both" if after == 0 else "flat_before"
    if after == 0:
        return "flat_after"
    if before > 0:
        return "both_up" if after > 0 else "up_then_down"
    return "down_then_up" if after > 0 else "both_down"


def _flow(index, sessions, ticker, window, cutoff):
    result = dict(ticker=ticker, event_at=None, horizon_sessions=None, status="mismatch",
                  baseline_date=None, baseline_price=None, available_pre_sessions=0,
                  available_post_closes=0, points=[], direction=None,
                  pre=_empty_side("unavailable"), post=_empty_side("unavailable"))
    if not isinstance(window, dict) or window.get("ticker") != ticker:
        return result
    horizon = window.get("horizon_sessions")
    if type(horizon) is not int or horizon < 1:
        return result
    try:
        event = market_timestamp(window["event_at"])
        if event > cutoff or market_timestamp(window["as_of"]) != cutoff:
            return result
        if "event_sources" in window:
            sources = window["event_sources"]
            if not sources or any(market_timestamp(s["date"]) != event for s in sources):
                return result
    except (KeyError, ValueError, TypeError, OverflowError):
        return result
    result.update(event_at=event.isoformat(), horizon_sessions=horizon)
    if window.get("status") == "awaiting_observations":
        if type(window.get("available_post_event_closes")) is not int:
            return result
    elif window.get("available_post_event_closes") is not None:
        return result
    if ticker not in index and window.get("status") == "no_prices":
        return {**result, "status": "missing"}

    # Reuse the same anchor checks as the same-session ETF comparison, even for
    # a single selected ETF. Never infer a new article or shorten a stale window.
    reference = _compare(index, {ticker}, ticker, window, cutoff)
    if reference["status"] == "mismatch":
        return result
    if reference["status"] != "complete" and any(window.get(k) is not None for k in (
            "start_date", "end_date", "start_close_at", "end_close_at", "start_price", "end_price", "n_points")):
        return result
    if reference["status"] == "no_prior_close":
        return {**result, "status": "no_prior_close"}

    quotes = index[ticker]
    at = int(sessions.searchsorted(event, side="right")) - 1
    if sessions[at] not in quotes.index:
        return {**result, "status": "missing"}
    baseline = _point(quotes, sessions[at], 0)
    if baseline is None:
        return result
    pre, earlier = _side(quotes, sessions, at, baseline, horizon, -1)
    post, later = _side(quotes, sessions, at, baseline, horizon, 1)
    return {**result, "status": "mismatch" if post["status"] == "invalid" else post["status"],
            "baseline_date": baseline["date"], "baseline_price": baseline["price"],
            "pre": pre, "post": post, "available_pre_sessions": len(earlier),
            "available_post_closes": len(later), "points": [*reversed(earlier), baseline, *later],
            "direction": _direction(pre["pct_change"], post["pct_change"])}


def _spy_side(index, flow, key):
    """Match every close, including the baseline. Never use SPY's own article dates."""
    def empty(status):
        return dict(status=status, pct_change=None, excess_pp=None, prices=[])

    if flow["ticker"] == "SPY":
        return empty("self")
    side = flow[key]
    if side["status"] != "complete":
        return empty("unavailable")
    if "SPY" not in index:
        return empty("missing")
    if index["SPY"] is None:
        return empty("invalid")

    first, last = side["start_date"], side["end_date"]
    dates = [p["date"] for p in flow["points"] if first <= p["date"] <= last]
    quotes = index["SPY"].loc[first:last]
    if [d.date().isoformat() for d in quotes.index] != dates:
        return empty("missing")
    prices = [_price(value) if pd.api.types.is_number(value) else None for value in quotes]
    if None in prices:
        return empty("invalid")
    change = (prices[-1] / prices[0] - 1) * 100
    excess = side["pct_change"] - change
    if not math.isfinite(change) or not math.isfinite(excess):
        return empty("invalid")
    return dict(status="complete", pct_change=change, excess_pp=excess, prices=prices)


def event_flows(prices, windows, *, as_of):
    """Only selected articles get a flow. All observed ETFs can reveal a missing date."""
    if not windows:
        return {}
    cutoff = market_timestamp(as_of)
    index = _close_index(prices, set(prices["ticker"]), cutoff)
    sessions = pd.DatetimeIndex([], tz=cutoff.tz)
    for ticker, quotes in index.items():
        if quotes is None:
            continue
        # Keep an invalid marker for an ambiguous date. A duplicate before
        # the baseline must not invalidate a disjoint post-event window.
        if not quotes.index.is_unique:
            quotes = quotes.mask(quotes.index.duplicated(keep=False))
            quotes = quotes[~quotes.index.duplicated()]
            index[ticker] = quotes
        sessions = sessions.union(quotes.index)
    result = {}
    for ticker, window in windows.items():
        flow = _flow(index, sessions, ticker, window, cutoff)
        flow["benchmark"] = dict(ticker="SPY", pre=_spy_side(index, flow, "pre"),
                                 post=_spy_side(index, flow, "post"))
        result[ticker] = flow
    return result


def flow_lines(flow):
    """Shared Korean text for the notebook example and the Markdown report."""
    if flow["baseline_date"] is None:
        reason = {"no_prior_close": "기사 시각까지 관측된 종가 없음", "missing": "기준 종가 누락",
                  "mismatch": "기준 기사 또는 가격 자료 불일치"}
        yield "전후 비교 보류 · " + reason[flow["status"]]
        return
    yield (f"기준 기사 {flow['event_at']} · 기준 수정종가 {flow['baseline_date']} "
           f"{flow['baseline_price']:.6f}")
    horizon = flow["horizon_sessions"]
    for key, label, count in (("pre", "이전", "available_pre_sessions"),
                              ("post", "이후", "available_post_closes")):
        side = flow[key]
        title = f"기사 {label} {horizon}거래일"
        if side["status"] == "complete":
            line = (f"{title} · {side['start_date']} ~ {side['end_date']} · "
                    f"수정종가 {side['start_price']:.6f} → {side['end_price']:.6f} "
                    f"· 수익률 {side['pct_change']:+.2f}%")
            spy = flow.get("benchmark", {}).get(key, {})
            if spy.get("status") == "complete":
                line += (f" · 같은 기간 SPY {spy['pct_change']:+.2f}%"
                         f" · SPY 대비 {spy['excess_pp']:+.2f}%p")
            elif spy.get("status") == "missing":
                line += " · SPY 비교 보류(해당 구간에 종가 누락)"
            elif spy.get("status") == "invalid":
                line += " · SPY 비교 보류(중복 거래일 또는 유효하지 않은 종가)"
            yield line
        else:
            reason = {"insufficient_history": "이전 종가 부족", "awaiting_observations": "종가 관측 대기",
                      "missing": "거래일 누락", "invalid": "중복 거래일 또는 유효하지 않은 수정종가"}
            yield f"{title} · {reason[side['status']]} ({flow[count]}/{horizon})"
    if flow["direction"]:
        def sign(value):
            return "상승" if value > 0 else "하락" if value < 0 else "보합"
        yield f"구간별 등락 · {sign(flow['pre']['pct_change'])} → {sign(flow['post']['pct_change'])}"
