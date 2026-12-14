"""Sentence-based cut arithmetic (pure functions; no engine, no I/O).

Boundaries are whole transcript sentences, as in the production manifest (scripts/serhant_prod_manifest.py): the start is
the first sentence's start minus START_PAD; the end is the last sentence's end plus a pad that never reaches into the next sentence.
"""
from __future__ import annotations

START_PAD = 0.10
END_PAD = 0.35
FPS = 30.0                    # the export frame rate (1080x1920 @ 30): the smallest cut the file can express is one frame
MIN_CLIP_S = 1.0
GUARD_S = 0.05                # an extension never reaches closer than this to the neighbouring sentence


class CutError(ValueError):
    pass


def to_frames(seconds: float) -> int:
    """Whole frames closest to a requested time (halves round up, so a quarter second is 8 frames, never 0 or a whole second)."""
    return int(float(seconds) * FPS + 0.5 + 1e-9)


def quantize(seconds: float) -> float:
    return round(to_frames(seconds) / FPS, 4)


def plan_from_range(sents: list[dict], a: int, b: int, payoff_k: int | None = None, trim_start_s: float = 0.0, trim_end_s: float = 0.0) -> dict:
    """The cut for sentences a..b. trim_*_s are frame-accurate adjustments on top of the whole-sentence cut: positive removes, negative extends
    (extension stays inside the silence next to the clip, never into the neighbouring sentence)."""
    if not (isinstance(a, int) and isinstance(b, int)) or not (0 <= a <= b < len(sents)):
        raise CutError(f"sentence range {a}..{b} is outside the transcript (0..{len(sents) - 1}) or reversed")
    gap = (sents[b + 1]["start"] - sents[b]["end"]) if b + 1 < len(sents) else 1.0
    pad = min(END_PAD, max(0.08, gap - 0.05))
    start, end = round(sents[a]["start"] - START_PAD, 2), round(sents[b]["end"] + pad, 2)
    clipped = {"start_s": 0.0, "end_s": 0.0}
    if trim_start_s or trim_end_s:
        if trim_start_s < 0:
            floor = (sents[a - 1]["end"] + GUARD_S) if a > 0 else 0.0
            if start + trim_start_s < floor - 1e-6:
                room = max(0.0, start - floor)
                raise CutError(f"There is only {room:.2f} s of silence before this clip: extending the start further would reach the previous speaker.")
        if trim_end_s < 0 and b + 1 < len(sents):
            ceil = sents[b + 1]["start"] - GUARD_S
            if end - trim_end_s > ceil + 1e-6:
                room = max(0.0, ceil - end)
                raise CutError(f"There is only {room:.2f} s of silence after this clip: extending the end further would run into the next speaker.")
        start, end = round(start + trim_start_s, 3), round(end - trim_end_s, 3)
        if end - start < MIN_CLIP_S:
            raise CutError(f"those trims would leave {max(end - start, 0):.2f} s: a clip needs at least {MIN_CLIP_S:g} s")
        clipped = {"start_s": round(max(0.0, start - sents[a]["start"]), 3), "end_s": round(max(0.0, sents[b]["end"] - end), 3)}
    pk = payoff_k if payoff_k is not None and a <= payoff_k <= b else a
    return {"start": start, "end": end, "duration": round(end - start, 3 if (trim_start_s or trim_end_s) else 2),
            "trim_start_s": round(float(trim_start_s), 4), "trim_end_s": round(float(trim_end_s), 4), "speech_clipped": clipped,
            "first_line": sents[a]["text"], "last_line": sents[b]["text"], "payoff_line": sents[pk]["text"],
            "start_k": a, "end_k": b, "payoff_k": pk, "time_to_payoff_s": round(sents[pk]["start"] - sents[a]["start"], 2),
            "payoff_reveal_s": round(sents[pk]["end"] - sents[a]["start"], 2), "penalties": {}, "penalty_total": 0}


def sentence_at(sents: list[dict], t: float) -> int | None:
    for k, s in enumerate(sents):
        if s["start"] <= t <= s["end"]:
            return k
    return None


def nearest_sentence_start(sents: list[dict], t: float) -> int:
    return min(range(len(sents)), key=lambda k: (abs(sents[k]["start"] - t), k))


def snap_start_forward(sents: list[dict], current_k: int, trim_s: float, end_k: int) -> dict:
    """"Cut the first N seconds": the new start is the first sentence that begins at or after the requested trim.
    A cut never starts inside a sentence, so the result removes N seconds or more."""
    if not trim_s or trim_s <= 0:
        raise CutError("trim_s must be positive")
    target = sents[current_k]["start"] + float(trim_s)
    k = next((k for k in range(current_k + 1, end_k + 1) if sents[k]["start"] >= target - 1e-6), None)
    if k is None:
        raise CutError(f"trimming {trim_s:g} s would remove the whole clip (it has {sents[end_k]['end'] - sents[current_k]['start']:.1f} s)")
    removed = round(sents[k]["start"] - sents[current_k]["start"], 2)
    return {"start_k": k, "removed_s": removed,
            "note": f"A cut starts on a whole sentence, so the requested {trim_s:g} s became {removed:g} s (the next sentence start)."}


def duration_findings(duration_s: float, prefs: dict) -> list[dict]:
    """Owner preferences and campaign rules are different things: a preference is advisory, a stated campaign rule is blocking."""
    out: list[dict] = []
    lo_hi = prefs.get("owner_duration_s")
    if lo_hi:
        if duration_s < lo_hi[0]:
            out.append({"code": "owner_preference_short", "kind": "owner_preference", "blocking": False,
                        "text": f"{duration_s:.1f} s is shorter than your {lo_hi[0]:g}-{lo_hi[1]:g} s preference. This is not a campaign rule; approving it records an exception to your preference."})
        elif duration_s > lo_hi[1]:
            out.append({"code": "owner_preference_long", "kind": "owner_preference", "blocking": False,
                        "text": f"{duration_s:.1f} s is longer than your {lo_hi[0]:g}-{lo_hi[1]:g} s preference."})
    c = prefs.get("campaign_duration_s")
    if c and not (c[0] <= duration_s <= c[1]):
        out.append({"code": "campaign_duration_exceeded", "kind": "campaign_rule", "blocking": True,
                    "text": f"{duration_s:.1f} s is outside the campaign's stated {c[0]:g}-{c[1]:g} s window."})
    return out
