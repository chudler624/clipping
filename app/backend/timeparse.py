"""Durations in the owner's words -> seconds. Pure functions, no model. '.25 seconds', '250 ms', 'half a second', 'a second and a half', '8 frames'.

Vague amounts ('a little', 'a few seconds') are recognised as vague so the app can ask; they are never turned into a number."""
from __future__ import annotations
import re
from dataclasses import dataclass

FPS = 30.0
WORDS = {w: float(i) for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}
WORDS.update({"thirty": 30.0, "forty": 40.0, "fifty": 50.0, "sixty": 60.0})
_DEC = r"(?:\d+(?:\.\d+)?|\.\d+)"
_WORD = "(?:" + "|".join(sorted(WORDS, key=len, reverse=True)) + ")"
_NUM = rf"(?:{_DEC}|{_WORD}|an?)"
_SEC = r"(?:seconds?|secs?|s)\b"
_MS = r"(?:milliseconds?|millis|msecs?|ms)\b"
_FR = r"frames?\b"


@dataclass
class Duration:
    seconds: float
    span_text: str
    start: int
    end: int


def _val(tok: str) -> float:
    t = tok.lower().replace(",", ".")
    if t in {"a", "an"}:
        return 1.0
    return float(t) if re.match(r"^[\d.]", t) else WORDS[t]


# (regex, seconds-from-match) in priority order: compound and fractional forms before the plain "<number> seconds"
_FORMS = [
    (rf"\b(?:a|one)\s+second\s+and\s+a\s+half\b", lambda m: 1.5),
    (rf"\b(?:a|one)\s+and\s+a\s+half\s+seconds?\b", lambda m: 1.5),
    (r"\b(?:last|final|first|initial)\s+(?:single\s+)?second\b(?!\s+sentence)", lambda m: 1.0),
    (rf"\bone\s+and\s+a\s+half\s+seconds?\b", lambda m: 1.5),
    (r"\bthree[\s-]+quarters?(?:\s+of)?(?:\s+a)?\s+seconds?\b", lambda m: 0.75),
    (r"\b(?:a\s+|one\s+)?quarter(?:\s+of)?(?:\s+a)?\s+seconds?\b", lambda m: 0.25),
    (r"\bhalf(?:\s+of)?(?:\s+a)?\s+seconds?\b", lambda m: 0.5),
    (r"\ba\s+couple(?:\s+of)?\s+seconds?\b", lambda m: 2.0),
    (rf"\b({_DEC})\s*{_MS}", lambda m: float(m.group(1)) / 1000.0),
    (rf"\b({_WORD})\s*{_MS}", lambda m: _val(m.group(1)) / 1000.0),
    (rf"\b({_DEC}|{_WORD}|an?)\s*{_FR}", lambda m: _val(m.group(1)) / FPS),
    (rf"(?<![\w.])({_DEC})\s*{_SEC}", lambda m: float(m.group(1))),
    (rf"\b({_WORD}|an?|one)\s+{_SEC.replace('|s)', ')')}", lambda m: _val(m.group(1)) if m.group(1).lower() != "one" else 1.0),
]
_VAGUE = re.compile(r"\b(a\s+(?:little|bit|tad|touch|smidge)|a\s+tiny\s+bit|slightly|a\s+few\s+seconds?|some\s+seconds?|a\s+couple\s+of\s+frames|just\s+a\s+bit|a\s+hair|abit)\b", re.I)


def find_duration(text: str) -> Duration | None:
    t = text or ""
    for rx, fn in _FORMS:
        m = re.search(rx, t, flags=re.I)
        if m:
            try:
                v = fn(m)
            except (KeyError, ValueError):
                continue
            return Duration(round(v, 6), m.group(0), m.start(), m.end())
    return None


def vague_amount(text: str) -> bool:
    return bool(_VAGUE.search(text or "")) and find_duration(text) is None
