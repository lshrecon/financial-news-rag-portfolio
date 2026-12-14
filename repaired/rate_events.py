"""Classify monetary policy events locally. Keep web/rate_events.js in sync."""
import json
from pathlib import Path
import re
import unicodedata

_rules = json.loads((Path(__file__).parent / "web" / "rate_rules.json").read_text(encoding="utf8"))
_BANKS = {k: re.compile(v) for k, v in _rules.pop("banks").items()}
_ACTIONS = {k: re.compile(_rules["start"] + "(?:" + p + ")") for k, p in _rules.pop("actions").items()}
_R = {k: re.compile(v) for k, v in _rules.items() if k != "start"}


def _clean(s):
    return re.sub(r"""[\s'"‘’“”`\[\]<>]""", "", unicodedata.normalize("NFKC", s or "").lower())


def _bank(text):
    found = [k for k, pattern in _BANKS.items() if pattern.search(text)]
    if len(found) > 1:
        return "other"
    return found[0] if found else "unknown"


def _phase(text, match):
    left = text[max(0, match.start()-18):match.start()]
    right = text[match.end():match.end()+42]
    tail = _R["boundary"].split(right, 1)[0].lstrip(",:·")
    lead = _R["boundary"].split(left)[-1]
    clause = lead + match.group()
    urgent = _R["urgent"].search(clause)
    if _R["negative"].search(tail) or _R["noCertainty"].search(tail):
        return "blocked"
    if _R["reversed"].search(tail):
        return "reversal"
    if _R["future"].search(tail) or _R["prefixFuture"].search(lead):
        return "expected"
    if right.startswith("?"):
        return "blocked"
    if (_R["confirmed"].search(tail) or _R["completedVerb"].search(match.group())
            or _R["measure"].search(clause)):
        return "emergency" if urgent else "decision"
    if urgent and not tail:
        return "emergency"
    if _R["analyst"].search(lead):
        return "expected"
    if _R["reaction"].search(tail) and _bank(text) not in ("unknown", "other"):
        return "decision"
    return "unclear"


def _events(text):
    matches = sorted((match.start(), action, _phase(text, match))
                     for action, pat in _ACTIONS.items() for match in pat.finditer(text))
    return [(action, kind) for _, action, kind in matches]


def classify_event(title, text):
    """A clear headline wins. A matching excerpt may clarify a bare headline."""
    title, text = _clean(title), _clean(text)
    if title and text.startswith(title):
        text = text[len(title):]
    head = _events(title)
    body = _events(text)
    events = head or body
    if not events:
        if _R["retail"].search(title or text):
            return dict(action="cut" if "인하" in (title or text) else
                        "hike" if "인상" in (title or text) else "hold", kind="unclear", bank="other")
        return None
    action = events[0][0]
    bank = _bank(title)
    if bank == "unknown":
        bank = _bank(text)
    # A reported decision and the outlook for the next meeting may share a title.
    if (len(head) > 1 and head[0][1] in ("decision", "emergency")
            and all(k == "expected" for _, k in head[1:])):
        events = head[:1]
    if len({a for a, _ in events}) > 1:
        return dict(action=action, kind="unclear", bank=bank)
    kinds = {k for _, k in events if k != "unclear"}
    if not kinds and head:
        kinds = {k for a, k in body if a == action and k != "unclear"}
    kind = next(iter(kinds)) if len(kinds) == 1 and "blocked" not in kinds else "unclear"
    return dict(action=action, kind=kind, bank=bank)


def compatible_event(reference, candidate):
    """Unknown bank matches only another unknown. Never relax a failed match."""
    return reference is None or (reference["kind"] != "unclear" and
                                 reference["bank"] != "other" and reference == candidate)
