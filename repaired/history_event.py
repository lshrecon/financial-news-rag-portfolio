"""Match headline and lead events using the same rules as the offline browser."""
from functools import lru_cache
import json
from pathlib import Path
import re
import unicodedata

from rate_events import classify_event, compatible_event


def _load_rules():
    path = Path(__file__).parent / "web" / "history_event_rules.json"
    data = json.loads(path.read_text(encoding="utf8"))

    def resolve(pattern, stack=()):
        def expand(match):
            name = match[1]
            if name in stack or name not in data["terms"]:
                raise ValueError(f"Invalid event term: {name}")
            return "(?:" + resolve(data["terms"][name], stack + (name,)) + ")"
        return re.sub(r"@([A-Z_]+)", expand, pattern)

    def compile_pattern(pattern):
        return re.compile(resolve(pattern))

    rules, subjects = [], {}
    excerpt = data["excerpt"]
    multi = excerpt["multi"]
    asset = "(?:" + "|".join([*excerpt["subjects"].values(), multi["peer"]]) + r")(?:\s*지수)?"
    markers = {k: compile_pattern(multi[k]) for k in ("separator", "contrast", "globalGuard", "period")}
    markers["asset"] = compile_pattern(asset)
    for name, pattern in excerpt["context"].items():
        markers[name] = compile_pattern(pattern.replace("{asset}", asset))
    shared = {}
    for direction in ("up", "down"):
        delta = excerpt["delta"][direction]
        percent = delta.replace("@MEASURE", r"@NUM\s*%")
        group = (multi["list"] + "|" + multi["percent"]).replace("{asset}", asset).replace("{percent}", percent)
        gap = excerpt["gap"].replace("{delta}", delta)
        ending = f"(?:{excerpt[direction]}|{multi[direction]}){excerpt['boundary']}"
        shared[direction] = compile_pattern(f"(?:{group}){gap}{ending}")
    for rule in data["rules"]:
        exclude = compile_pattern(rule["exclude"]) if rule.get("exclude") else None
        rules.append((rule, compile_pattern(rule["pattern"]), exclude))
        family, _, direction = rule["id"].rpartition("_")
        subject = excerpt["subjects"].get(family)
        if subject and direction in ("up", "down"):
            # Each signed change, including a parenthesized %, must agree with the verb.
            gap = excerpt["gap"].replace("{delta}", excerpt["delta"][direction])
            fact = compile_pattern(f"(?:{subject}){gap}(?:{excerpt[direction]}){excerpt['boundary']}")
            peer = f"(?!(?:{subject})){asset}"
            nested = multi["nested"].replace("{peer}", peer)
            clause = compile_pattern(f"(?:{subject})(?:\\s*{nested})?{gap}"
                                     f"(?:{excerpt[direction]}|{multi[direction]}){excerpt['boundary']}")
            entry = (rule, compile_pattern(subject), fact, clause, shared[direction])
            for ticker in rule["tickers"]:
                subjects.setdefault(ticker, []).append(entry)
    guards = [compile_pattern(excerpt[name]) for name in ("stop", "avoid", "uncertain")]
    conflicts = [(compile_pattern(left), compile_pattern(right)) for left, right in excerpt["conflicts"]]
    turn = data["turn"]
    for key in ("trigger", "block", "tailRisk", "intraday"):
        markers[key] = compile_pattern(turn[key])
    # A weak bridge ("after") needs an explicit close or change of trend.
    for direction, prior, final in (("up", "priorDown", "finalUp"), ("down", "priorUp", "finalDown")):
        start = turn["start"] + turn["priorValue"] + turn[prior]
        bridge = f"(?:{turn['strong']}|{turn['weak']})"
        possible = start + bridge + turn["scale"] + turn["priorValue"] + turn["possible"]
        markers[direction, "attempt"] = compile_pattern(possible)
        earlier = "down" if direction == "up" else "up"
        start = turn["start"] + f"(?:{excerpt['delta'][earlier]}\\s*)?" + turn[prior]
        delta = f"(?:{excerpt['delta'][direction]}\\s*)?"
        result = turn["scale"] + delta + turn[final]
        move = (f"(?:{turn['strong']}){result}(?:{turn['close']})?"
                f"|(?:{turn['weak']}){result}{turn['close']}")
        for end in ("titleEnd", "leadEnd"):
            markers[direction, end] = compile_pattern(f"{start}(?:{move}){turn[end]}")
    return rules, subjects, guards, conflicts, markers


_RULES, _SUBJECTS, (_STOP, _AVOID, _UNCERTAIN), _CONFLICTS, _MARKERS = _load_rules()


def _turn(text, ticker, ending):
    """Only consume a continuous phrase attached to the requested asset."""
    if not _MARKERS["trigger"].search(text):
        return None
    entries = _SUBJECTS[ticker]
    mentions = list(entries[0][1].finditer(text))
    for subject in mentions:
        for rule, *_ in entries:
            direction = rule["id"].rsplit("_", 1)[1]
            if not _MARKERS[direction, "attempt"].match(text, subject.end()):
                continue
            match = _MARKERS[direction, ending].match(text, subject.end())
            if (not match or len(mentions) != 1 or _MARKERS["block"].search(text)
                    or (_MARKERS["intraday"].search(text) and "마감" not in match[0])
                    or _MARKERS["tailRisk"].match(text[match.end():])):
                return None, None  # Unresolved reversal. Never fall back to its earlier direction.
            return rule, (subject.start(), match.end())
    return None


@lru_cache(maxsize=32768)
def _headline_event(title, symbol, turns=True):
    headline = " ".join(unicodedata.normalize("NFKC", title).lower().split())
    selected = None
    for rule, pattern, exclude in _RULES:
        if "tickers" in rule and symbol not in rule["tickers"]:
            continue
        if pattern.search(headline) and not (exclude and exclude.search(headline)):
            selected = rule
            break
    # Keep the priority of macro, membership, fund-flow and product events.
    if turns and symbol in _SUBJECTS and (not selected or any(
            rule is selected for rule, *_ in _SUBJECTS[symbol])):
        turn = _turn(headline, symbol, "titleEnd")
        if turn:
            selected, _ = turn
            if not selected or any(a.search(headline) and b.search(headline) for a, b in _CONFLICTS):
                return None, "ambiguous"
    return (selected["id"], selected["label"]) if selected else None


def history_event(title, ticker, event_class=None, *, turns=True):
    """Title-only classifier. Historical evaluations can replay the earlier rules."""
    if event_class or not title:
        return None
    event = _headline_event(title, (ticker or "").strip().upper(), turns)
    return {"id": event[0], "label": event[1]} if event and event[0] else None


def _blocked_headline(headline, target):
    """An explanatory hook or a named peer must not veto a separate spot move."""
    if not _AVOID.search(headline):
        return bool(_UNCERTAIN.search(headline))
    if _MARKERS["caution"].search(headline) or _UNCERTAIN.search(headline):
        return True

    def keep_own_market(match):
        topic = re.sub(r"([금은])\s*etf", r"\1값 etf", match[0])
        if target.search(topic):
            return match[0]
        if "증시" in topic and target.search("나스닥 다우 s&p500"):
            return match[0]
        if "화폐" in topic and target.search("비트코인"):
            return match[0]
        return " "

    guard = _MARKERS["question"].sub(" ", headline)
    guard = _MARKERS["background"].sub(keep_own_market, guard)
    return bool(_AVOID.search(guard))


def _lead_clauses(lead, target):
    """Split only at a connector followed by a new, named asset. Preserve offsets."""
    marks = list(_MARKERS["asset"].finditer(lead))
    if len(marks) < 2 or not any(not target.search(m[0]) for m in marks):
        return [(0, lead)], False
    if _MARKERS["globalGuard"].search(lead):
        return [], True
    cuts = [0]
    for prev, nxt in zip(marks, marks[1:]):
        if _MARKERS["separator"].search(lead[prev.end():nxt.start()]):
            cuts.append(nxt.start())
    cuts.append(len(lead))
    return [(a, lead[a:b]) for a, b in zip(cuts, cuts[1:])], True


@lru_cache(maxsize=16384)
def _excerpt_match(title, excerpt, ticker, *, check_headline=True, turns=True):
    # Only the offline comparison disables this guard. The flag is part of the cache key.
    # Never concatenate a headline and body to create a subject/verb match.
    headline = " ".join(unicodedata.normalize("NFKC", title).lower().split())
    normalized = unicodedata.normalize("NFKC", excerpt)
    stop = _STOP.search(normalized)
    first = normalized[:stop.start()] if stop else normalized
    if len(first) > 240:
        return None, "long"
    original = " ".join(first.split())
    lead = original.lower()
    if not lead:
        return None, "empty"
    entries = _SUBJECTS[ticker]
    target = entries[0][1]
    if (stop and stop[0] == "?") or (check_headline and _blocked_headline(headline, target)):
        return None, "guard"
    for left, right in _CONFLICTS:
        if (left.search(headline) or left.search(lead)) and (right.search(headline) or right.search(lead)):
            return None, "conflict"
    if not target.search(headline):
        return None, "title_asset"
    if not target.search(lead):
        return None, "lead_asset"
    if turns and (turn := _turn(lead, ticker, "leadEnd")):
        rule, span = turn
        if not rule or _MARKERS["block"].search(headline) or _AVOID.search(lead[:span[0]] + lead[span[1]:]):
            return None, "guard"
        evidence = (original if len(original) == len(lead) else lead)[slice(*span)].strip()
        return (rule["id"], rule["label"], evidence), "excerpt"
    clauses, multi = _lead_clauses(lead, target)
    # A weekly headline may describe the opposite of the daily moves in the lead.
    if not clauses or (multi and _MARKERS["period"].search(headline) and not _MARKERS["period"].search(lead)):
        return None, "guard"
    found = None
    for start, part in clauses:
        if not target.search(part):
            continue
        # "하락했지만 은값은 ..." contrasts subjects only when the next one is known.
        guard = _MARKERS["contrast"].sub("", part) if start + len(part) < len(lead) else part
        # Ignore only completed constructions such as "하락세를 나타냈다".
        # Keep the original clause for evidence and direction matching.
        if _AVOID.search(guard) or _UNCERTAIN.search(_MARKERS["resolved"].sub("", guard)):
            return None, "guard"
        for rule, _, fact, clause, shared in entries:
            match = None
            if multi:
                match = next((m for m in shared.finditer(part) if target.search(m[0])), None)
            if not match:
                match = (clause if multi else fact).search(part)
            if not match:
                continue
            if found and found[0] != rule["id"]:
                return None, "ambiguous"
            evidence = original[start+match.start():start+match.end()] if len(original) == len(lead) else match[0]
            found = rule["id"], rule["label"], evidence.strip()
    if found:
        return found, "excerpt"
    return None, "direction"


def inspect_history_event(title, text, ticker, event_class=None, *, turns=True):
    """Return the event and the first decisive check for offline error analysis."""
    title = (title or "").strip()
    if event_class or not title:
        return None, "rate" if event_class else "empty_title"
    ticker = (ticker or "").strip().upper()
    explicit = _headline_event(title, ticker, turns)
    if explicit:
        if not explicit[0]:
            return None, "ambiguous"
        return {"id": explicit[0], "label": explicit[1]}, "title"
    if ticker not in _SUBJECTS:
        return None, "unsupported"
    text = (text or "").strip()
    body = text[len(title):].strip() if text.startswith((title + "\n", title + "\r")) else text
    if not body or body == title:
        return None, "empty"
    # Two extra characters allow checking the boundary and a decimal point.
    event, reason = _excerpt_match(title, body[:242], ticker, turns=turns)
    if not event:
        return None, reason
    if classify_event(title, text):
        return None, "rate"
    return {"id": event[0], "label": event[1], "basis": "excerpt", "evidence": event[2]}, reason


def resolve_history_event(title, text, ticker, event_class=None, *, turns=True):
    """Keep the headline decision. Only its own lead can supply missing direction."""
    return inspect_history_event(title, text, ticker, event_class, turns=turns)[0]


def with_event_evidence(source, event):
    if event and event.get("basis") == "excerpt":
        return {**source, "event_evidence": event["evidence"]}
    return source


def matches_history_event(title, text, ticker, event_class, reference, *, tied=False, turns=True):
    """Tied sources must agree with the primary even when the past search is broad."""
    if event_class is not None:
        return compatible_event(event_class, classify_event(title, text))
    if reference is None and not tied:
        return True
    candidate = resolve_history_event(title, text, ticker, turns=turns)
    if (candidate or {}).get("id") != (reference or {}).get("id"):
        return False
    # A matching headline may mention rates in the excerpt as background.
    return classify_event(title, title if reference else text) is None


def describe_history_scope(ticker, current):
    rate = current.get("event_class")
    event = current.get("history_event")
    if rate is not None:
        if not compatible_event(rate, rate):
            return f"- {ticker} 금리 사건의 유형이나 기관을 구분하기 어려워 과거 비교를 생략했습니다."
        return f"- {ticker} 금리 변동 방향과 사건 유형, 중앙은행 분류가 일치하는 기사만 비교합니다."
    if event:
        basis = "요약문" if event.get("basis") == "excerpt" else "제목"
        return f"- {ticker} 과거 비교 기준 · {event['label']} · 기준 기사 {basis}에서 확인한 유형과 같은 기사만 비교합니다."
    return (f"- {ticker} 기사 제목과 요약문에서 사건 유형을 특정하지 못해 종목과 검색어로 폭넓게 찾았습니다. "
            "서로 다른 사건이 포함될 수 있습니다.")
