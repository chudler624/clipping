"""Verify what an exported clip actually says at its opening and ending (pure checks; media work is scripts/export_check.py).

The planner's timestamps and Whisper's punctuation are not trusted: the exported file's first and last seconds are
re-transcribed and compared with the plan, and the first/last frames are checked for a visible face. Problems:
trailing conjunction/dangling word, ends on an unanswered question, last word clipped by the end of the file, the spoken
ending/opening differing from the plan, an empty (no-face) first or last frame.
"""
from __future__ import annotations

import difflib
import re

from clipcore import editorial as E

DANGLING = set(E.INCOMPLETE_ENDINGS) | {"and", "but", "so", "because", "or"}
CONJUNCTIONS = {"and", "but", "so", "because", "or", "if", "which", "that"}   # dangling even when the ASR adds a full stop
CLIP_TOL_S = 0.06
MATCH_MIN = 0.7


def norm(s: str) -> list[str]:
    return [w for w in re.sub(r"[^a-z0-9$% ]", " ", s.lower()).split() if w]


def _tail_match(spoken: list[str], plan: list[str], n: int = 6, head: bool = False) -> float:
    """Similarity (0-1) of the last (or first) n words of what was said and of the plan; ASR noise ('oh', a dropped word) is tolerated."""
    a = " ".join(spoken[:n] if head else spoken[-n:])
    b = " ".join(plan[:n] if head else plan[-n:])
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def _p(check: str, detail: str) -> dict:
    return {"check": check, "detail": detail}


def check_edges(tail_words: list[dict], head_words: list[dict], duration_s: float, last_word_end: float, plan_first: str, plan_last: str,
                first_face: bool | None, last_face: bool | None) -> dict:
    """tail_words / head_words: ASR words (with 'word') of the exported file's last / first seconds."""
    probs = []
    tail = [w["word"] for w in tail_words]
    head = [w["word"] for w in head_words]
    last = norm(tail[-1])[-1] if tail and norm(tail[-1]) else ""
    last_raw = tail[-1] if tail else ""
    if last in DANGLING and (last in CONJUNCTIONS or not re.search(r"[.!?]$", last_raw.replace('"', ""))):
        probs.append(_p("trailing_conjunction", f"the exported file ends on '{last_raw}'"))
    if last_raw.rstrip('"').endswith("?"):
        probs.append(_p("ends_on_question", "the last spoken sentence is a question with no answer in the clip"))
    if tail_words and duration_s - last_word_end < CLIP_TOL_S:
        probs.append(_p("word_clipped_at_end", f"last word ends {duration_s - last_word_end:.2f} s before the end of the file"))
    if tail and _tail_match(norm(" ".join(tail)), norm(plan_last)) < MATCH_MIN:
        probs.append(_p("ending_differs_from_plan", f"spoken '{' '.join(tail[-6:])}' vs plan '{' '.join(plan_last.split()[-6:])}'"))
    if head and _tail_match(norm(" ".join(head)), norm(plan_first), head=True) < MATCH_MIN:
        probs.append(_p("opening_differs_from_plan", f"spoken '{' '.join(head[:6])}' vs plan '{' '.join(plan_first.split()[:6])}'"))
    if first_face is False:
        probs.append(_p("empty_first_frame", "no face in the first frame"))
    if last_face is False:
        probs.append(_p("empty_last_frame", "no face in the last frame"))
    return {"ok": not probs, "problems": probs, "spoken_opening": " ".join(head[:12]), "spoken_ending": " ".join(tail[-12:])}
