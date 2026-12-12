"""Deterministic eligibility gates (no LLM). These define "eligible" for the random negative-control arm and give
the skill pack's model gates a cheap cross-check. They are heuristics: they will sometimes reject a fine clip."""
from __future__ import annotations

import re

DANGLING_OPENERS = {"and", "but", "so", "or", "because", "which", "then", "also", "anyway", "yeah", "that", "those",
                    "these", "he", "she", "they", "them", "it", "his", "her", "their"}
SPONSOR_RE = re.compile(r"brought to you by|promo code|use code|discount code|\d+\s?% off|link in the description|"
                        r"link in the show notes|like and subscribe|subscribe to|sponsor", re.I)
TIME_BOUND_RE = re.compile(r"\b(tomorrow|tonight|this week|next week|this weekend|next month|upcoming|"
                           r"later today|this morning)\b", re.I)
SENTENCE_END = (".", "!", "?", '"', "'", ")", "”")


def failures(c, min_s: float, max_s: float) -> list[str]:
    """Reasons a candidate (needs .text, .start, .end) is not eligible; empty list = eligible."""
    out: list[str] = []
    dur = c.end - c.start
    if dur < min_s:
        out.append("too_short")
    if dur > max_s:
        out.append("too_long")
    words = re.findall(r"[A-Za-z']+", c.text)
    if words and words[0].lower() in DANGLING_OPENERS:
        out.append("dangling_opener")
    if SPONSOR_RE.search(c.text):
        out.append("sponsor_or_promo")
    if TIME_BOUND_RE.search(c.text):
        out.append("time_bound")
    if c.text.strip() and not c.text.strip().endswith(SENTENCE_END):
        out.append("incomplete_end")
    return out


def eligible(c, min_s: float, max_s: float) -> bool:
    return not failures(c, min_s, max_s)
