"""Put external moments (OpusClip picks, creator-proven moments) on the source timeline by fuzzy text match."""
from __future__ import annotations

import re
from difflib import SequenceMatcher

from .selection import CLASH_MARGIN_S

_TOKEN = re.compile(r"[a-z0-9']+")


def tokens(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


def flatten_words(transcript: dict) -> list[dict]:
    """Word list ({word,start,end}) from a Clipsmith transcript.json."""
    return [w for seg in transcript["segments"] for w in seg["words"]]


def locate(snippet: str, words: list[dict], min_ratio: float = 0.8) -> "tuple[float, float] | None":
    """Best fuzzy match of ``snippet`` in ``words``: (start_s, end_s) of the matched window, or None below
    ``min_ratio``. Ties go to the earliest window. Tolerates a few ASR differences."""
    want = tokens(snippet)
    if not want:
        return None
    src = [(tokens(w["word"]) or [""])[0] for w in words]
    n, wset = len(want), set(want)
    target = " ".join(want)
    need = max(1, n // 2)                           # prefilter: a window must share at least half the snippet's words
    best, best_i, best_len = 0.0, -1, n
    for i in range(len(src)):
        for ln in {n, max(1, n - 1), n + 1}:
            win = src[i:i + ln]
            if len(win) < ln or sum(1 for t in win if t in wset) < need:
                continue
            r = SequenceMatcher(None, target, " ".join(win), autojunk=False).ratio()   # character-level: tolerant of ASR
            if r > best + 1e-9:
                best, best_i, best_len = r, i, ln
    if best < min_ratio or best_i < 0:
        return None
    return words[best_i]["start"], words[best_i + best_len - 1]["end"]


def moment_from_snippet(snippet: str, words: list[dict], min_s: float = 20.0, max_s: float = 60.0,
                        min_ratio: float = 0.8) -> "tuple[float, float] | None":
    """Turn a located first line into a moment: start at the match, end at the first sentence end at least
    ``min_s`` later, never beyond ``max_s`` (then at the last word boundary that fits)."""
    loc = locate(snippet, words, min_ratio)
    if loc is None:
        return None
    start = loc[0]
    last_fit = None
    for w in words:
        if w["start"] < start:
            continue
        if w["end"] - start > max_s:
            break
        last_fit = w["end"]
        if w["end"] - start >= min_s and w["word"].rstrip().endswith((".", "!", "?")):
            return start, w["end"]
    return (start, last_fit) if last_fit is not None else None


def build_external_moments(snippets: list[str], words: list[dict], min_s: float, max_s: float, k: int) -> dict:
    """Moments for external arms (OpusClip picks, creator-proven moments) under the same mechanics as pool arms:
    the episode's length limits, no clashes with earlier moments (Clipsmith would silently drop them), and an
    explicit shortfall against ``k``. Nothing is dropped silently: every skipped snippet is listed."""
    moments, missed, dropped = [], [], []
    for s in snippets:
        m = moment_from_snippet(s, words, min_s, max_s)
        if m is None:
            missed.append(s)
        elif any(m[0] < o["end"] + CLASH_MARGIN_S and o["start"] < m[1] + CLASH_MARGIN_S for o in moments):
            dropped.append(s)
        else:
            moments.append({"start": m[0], "end": m[1], "title": " ".join(s.split()[:8]),
                            "duration": round(m[1] - m[0], 1)})
    return {"moments": moments, "missed": missed, "dropped_clash": dropped, "shortfall": max(0, k - len(moments))}
