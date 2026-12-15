"""Offline evaluation of the first three history windows, independent of the app."""
from collections import Counter

TOP = 3
LABELS = ("same", "other", "unknown", "invalid")


def majority(votes):
    if len(votes) != 3 or not set(votes) <= set(LABELS):
        raise ValueError("기사 쌍마다 유효한 판정 3개가 필요합니다.")
    return next((v for v in LABELS if votes.count(v) >= 2), "unknown")


def rank(windows):
    """Move matched windows to the front, with the original time order in each group."""
    for i, w in enumerate(windows, 1):
        w["before"] = i
    for i, w in enumerate(sorted(windows, key=lambda w: not w["matches"]), 1):
        w["after"] = i


def totals(rows):
    counts = Counter(row["verdict"] for row in rows)
    if counts.keys() - set(LABELS):
        raise ValueError("처음 표시되는 목록에 미검토 항목이 있습니다.")
    return {k: counts[k] for k in LABELS}


def matching_counts(groups, rank):
    return [sum(w[rank] <= TOP and w["verdict"] == "same" for w in q["windows"])
            for q in groups]


def summary(groups):
    windows = [w for q in groups for w in q["windows"]]
    stats = dict(questions=len(groups), windows=len(windows),
                 links=sum(len(w["sources"]) for w in windows),
                 anchorSignals=sum(bool(q["anchor"]["signals"]) for q in groups),
                 shared=sum(any(w["matches"] for w in q["windows"]) for q in groups))
    hits = {}
    for rank in ("before", "after"):
        shown = [w for w in windows if w[rank] <= TOP]
        articles = [s for w in shown for s in w["sources"]]
        hits[rank] = matching_counts(groups, rank)
        stats[rank] = dict(windows=totals(shown), articles=totals(articles),
                           questionsWithHit=sum(n > 0 for n in hits[rank]),
                           firstHit=sum(w[rank] == 1 and w["verdict"] == "same" for w in shown))
    delta = [y - x for x, y in zip(hits["before"], hits["after"], strict=True)]
    stats.update(improved=sum(n > 0 for n in delta), worse=sum(n < 0 for n in delta),
                 unchanged=delta.count(0))
    added = [w for w in windows if w["after"] <= TOP < w["before"]]
    lost = [w for w in windows if w["before"] <= TOP < w["after"]]
    stats.update(added=totals(added), lost=totals(lost),
                 promotedSignals=totals([s for w in added for s in w["sources"] if s["matches"]]),
                 changed=sum(any(min(w["before"], w["after"]) <= TOP and w["before"] != w["after"]
                                 for w in q["windows"]) for q in groups))
    return stats


def window_label(sources):
    """Each source gets a vote. One matching article makes the window useful."""
    present = {s["verdict"] for s in sources}
    if not present or not present <= set(LABELS):
        raise ValueError("구간에 판정이 누락된 기사가 있습니다.")
    return next(v for v in LABELS if v in present)


def decision(stats):
    """Five percentage points more questions with a hit, and higher top-3 yield."""
    size, new, old = stats["questions"], stats["after"], stats["before"]
    if not size:
        return "insufficient"
    change = new["questionsWithHit"] - old["questionsWithHit"]
    if change * 100 >= size * 5 and new["windows"]["same"] > old["windows"]["same"]:
        return "improved"
    return "limited"


def score(rows):
    """Reproduce ranking and scoring from anonymous cue sets and blind votes.

    Each query contains the reference cue codes and chronological windows.
    Each window contains a list of [cue codes, votes] per source. Votes are
    deliberately absent outside the union of the two top-three lists.
    """
    groups = []
    for anchor, windows in rows:
        group = dict(anchor=dict(signals=anchor), windows=[])
        for links in windows:
            sources = [dict(matches=sorted(set(codes).intersection(anchor)), votes=votes)
                       for codes, votes in links]
            group["windows"].append(dict(matches=any(s["matches"] for s in sources), sources=sources))
        rank(group["windows"])
        for w in group["windows"]:
            visible = min(w["before"], w["after"]) <= TOP
            for s in w["sources"]:
                if visible:
                    s["verdict"] = majority(s["votes"])
                elif s["votes"]:
                    raise ValueError("검토 범위 밖에 판정이 있습니다.")
            if visible:
                w["verdict"] = window_label(w["sources"])
        groups.append(group)
    return summary(groups)
