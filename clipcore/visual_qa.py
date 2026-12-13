"""Geometry checks on what was actually rendered (stdlib only).

The measuring side (``scripts/engine_run.py``) renders each caption/headline/disclosure event on its own through
libass, measures its pixel box, and detects faces in the final MP4 at the same moments. This module judges those boxes:
overflow beyond the safe margins, more than two caption lines, any overlap with the required watermark, overlap with a
face's eyes-to-mouth core, and overlap with platform UI zones. Transcript agreement is not a visual check; this is.

Platform UI zones come from the campaign spec (``ui_zones``) and are an ASSUMPTION based on commonly used 1080x1920
safe-zone templates, not on a platform specification.
"""
from __future__ import annotations

SAFE_MARGIN_FRAC = 0.04     # 43 px each side on a 1080-wide frame
FACE_CORE = (0.15, 0.20, 0.85, 0.90)   # eyes-to-mouth part of a face detector box (x0, y0, x1, y1 shares)


def ui_zones(spec: dict, w: int, h: int) -> dict:
    return {name: [(round(x0 * w), round(y0 * h), round((x1 - x0) * w), round((y1 - y0) * h)) for x0, y0, x1, y1 in rects]
            for name, rects in (spec.get("ui_zones") or {}).items() if not name.startswith("_")}


def _inter(a, b) -> int:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    dx = min(ax + aw, bx + bw) - max(ax, bx)
    dy = min(ay + ah, by + bh) - max(ay, by)
    return dx * dy if dx > 0 and dy > 0 else 0


def face_core(face) -> tuple[int, int, int, int]:
    x, y, w, h = face
    x0, y0, x1, y1 = FACE_CORE
    return (round(x + x0 * w), round(y + y0 * h), round((x1 - x0) * w), round((y1 - y0) * h))


def _p(ev: dict, check: str, problem: str) -> dict:
    return {"t": ev["t"], "kind": ev["kind"], "text": ev.get("text", ""), "check": check, "problem": problem}


def check_events(events: list[dict], faces: dict, wm_box, zones: dict, w: int, h: int) -> list[dict]:
    """events: [{'t', 'kind' (caption|headline|disclosure), 'box' (x, y, w, h) or None, 'line_h', 'text'}];
    faces: {t: [face boxes]} in output pixels at the same times."""
    probs = []
    m = round(SAFE_MARGIN_FRAC * w)
    for ev in events:
        b = ev.get("box")
        if b is None:
            continue
        x, y, bw, bh = b
        if x < m or x + bw > w - m or y < 0 or y + bh > h:
            probs.append(_p(ev, "overflow", f"text box {b} leaves the safe area ({m} px margins)"))
        if ev["kind"] == "caption" and bh > 2.4 * ev.get("line_h", 80):
            probs.append(_p(ev, "line_count", f"caption is {bh / ev.get('line_h', 80):.1f} lines tall (max 2)"))
        if wm_box and _inter(b, wm_box):
            probs.append(_p(ev, "watermark_collision", f"text box {b} overlaps the watermark {tuple(wm_box)}"))
        for f in faces.get(ev["t"], []):
            core = face_core(f)
            if _inter(b, core) > 0.05 * core[2] * core[3]:
                probs.append(_p(ev, "face_collision", f"text box {b} covers the eyes-to-mouth area of a face {tuple(f)}"))
                break
        for name, rects in zones.items():
            if any(_inter(b, r) for r in rects):
                probs.append(_p(ev, "ui_zone", f"text box {b} enters the {name} UI zone"))
    return probs


def watermark_in_ui(wm_box, zones: dict) -> list[str]:
    return [name for name, rects in zones.items() if any(_inter(wm_box, r) for r in rects)]


def bbox_gray(px: bytes, w: int, h: int, thresh: int = 40) -> tuple[int, int, int, int] | None:
    """Bounding box (x, y, w, h) of pixels brighter than thresh in an 8-bit grayscale frame."""
    xs0, ys0, xs1, ys1 = w, h, -1, -1
    for yy in range(h):
        row = px[yy * w:(yy + 1) * w]
        if max(row) <= thresh:
            continue
        cols = [i for i, v in enumerate(row) if v > thresh]
        xs0, xs1 = min(xs0, cols[0]), max(xs1, cols[-1])
        ys0, ys1 = min(ys0, yy), max(ys1, yy)
    if xs1 < 0:
        return None
    return (xs0, ys0, xs1 - xs0 + 1, ys1 - ys0 + 1)


def _toks(text: str) -> list[str]:
    import re
    return [t for t in (re.sub(r"[^\w$%']", "", w.lower()) for w in text.replace("\\N", " ").split()) if t]


def text_problems(intended_headline: str | None, rendered_headline: str | None, clip_words: list[str],
                  caption_tokens: list[str]) -> list[dict]:
    """The text actually drawn must be the text intended: the whole headline (no "…"), and every word left in the
    clip present in the captions (count-aware)."""
    probs = []
    if intended_headline:
        drawn = " ".join((rendered_headline or "").replace(" / ", " ").replace("\\N", " ").split())
        if "…" in drawn or _toks(drawn) != _toks(intended_headline):
            probs.append({"t": 0.0, "kind": "headline", "text": drawn, "check": "headline_truncated",
                          "problem": f"drawn '{drawn}' but the headline is '{intended_headline}'"})
    have: dict = {}
    for t in _toks(" ".join(caption_tokens)):
        have[t] = have.get(t, 0) + 1
    missing = []
    for t in _toks(" ".join(clip_words)):
        if have.get(t, 0) > 0:
            have[t] -= 1
        else:
            missing.append(t)
    if missing:
        probs.append({"t": 0.0, "kind": "caption", "text": " ".join(missing[:8]), "check": "caption_words_missing",
                      "problem": f"{len(missing)} spoken word(s) not shown in captions, e.g. {missing[:8]}"})
    return probs
