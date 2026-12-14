"""Headline placement that keeps the headline off faces (pure geometry; measuring is done by scripts/headline_fix.py).

The headline is a box shown at one fixed position for its whole display time (no moving text). Given, for each candidate
layout (largest typography first), the measured box size, the face boxes seen while it is shown, and every area it may not
cover (platform UI zones, the required watermark, the disclosure, the caption band), pick the first layout that has a free
vertical position, preferring the smallest move from the campaign default. If no layout fits, report ``needs_review``
instead of guessing.
"""
from __future__ import annotations

from clipcore import visual_qa as V


def _hit(a, b) -> bool:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return min(ax + aw, bx + bw) - max(ax, bx) > 0 and min(ay + ah, by + bh) - max(ay, by) > 0


def inflate(r, pad: int):
    x, y, w, h = r
    return (x - pad, y - pad, w + 2 * pad, h + 2 * pad)


def caption_band(cap_boxes: list, line_h: float, max_lines: int = 2):
    """The area captions may occupy while the headline is up: from the highest caption top (or two lines above the
    lowest bottom, captions are bottom-anchored) to the lowest bottom, across the caption boxes' full width."""
    if not cap_boxes:
        return None
    bottom = max(y + h for x, y, w, h in cap_boxes)
    top = min(min(y for x, y, w, h in cap_boxes), round(bottom - max_lines * 1.2 * line_h))
    x0 = min(x for x, y, w, h in cap_boxes)
    x1 = max(x + w for x, y, w, h in cap_boxes)
    return (x0, top, x1 - x0, bottom - top)


def find_top(box_w: int, box_h: int, x: int, cores: list, blockers: list, w: int, h: int, default_top: int,
             margin: int = 14, step: int = 6):
    """Top y for a (box_w x box_h) box at horizontal position x with no overlap (plus margin) with any face core or
    blocker, nearest to default_top; None if there is none."""
    best = None
    for top in [default_top, *range(0, h - box_h + 1, step)]:
        if top < 0 or top > h - box_h:
            continue
        r = inflate((x, top, box_w, box_h), margin)
        if any(_hit(r, c) for c in cores) or any(_hit(r, b) for b in blockers):
            continue
        if best is None or abs(top - default_top) < abs(best - default_top):
            best = top
    return best


def choose(variants: list[dict], faces: list, blockers: list, w: int, h: int, default_top: int, margin: int = 14) -> dict:
    """variants: [{'name', 'box': (x, y, w, h) measured at the default position, 'layout': {...}}] in preference order.
    faces: every face box seen while the headline is shown. Returns {'status': 'ok'|'unchanged'|'needs_review', ...}."""
    cores = [V.face_core(f) for f in faces]
    tried = []
    for v in variants:
        x, y, bw, bh = v["box"]
        top = find_top(bw, bh, x, cores, blockers, w, h, default_top=y, margin=margin)
        tried.append({"name": v["name"], "found_top": top})
        if top is not None:
            shift = top - y
            return {"status": "unchanged" if v is variants[0] and shift == 0 else "ok", "variant": v["name"], "layout": v.get("layout"),
                    "top": top, "shift_px": shift, "tried": tried}
    return {"status": "needs_review", "reason": "no layout has a position clear of faces, captions, watermark, disclosure and UI zones",
            "tried": tried}
