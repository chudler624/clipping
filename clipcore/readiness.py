"""Four separate quality gates for a rendered clip. A technically valid file says nothing about campaign
compliance, editorial readiness or creative strength, and no clip is ever marked publication-ready by software.

Gate 1  technical integrity     fully automated, hard pass/fail (file, loudness).
Gate 2  campaign compliance     automated items (duration, watermark, disclosure, tags in the generated caption,
                                caption accuracy) + a list of items only a human/owner can confirm.
Gate 3  editorial readiness     automated heuristics: opening, complete idea, ending, headline, entities, rendered-text
                                geometry, speaker switching. fail | needs_review | pass.
Gate 4  creative competitiveness never automated: ``human_judgment_required``.
Publication: ``blocked: gateN, ...`` if gates 1-3 fail, otherwise ``awaiting_human_review``.
Thresholds marked ASSUMPTION are working values, not platform or campaign facts.
"""
from __future__ import annotations

import re

from clipcore import campaign as C

LUFS_RANGE = (-18.0, -11.0)         # ASSUMPTION: social-video dialogue target about -14 LUFS
TRUE_PEAK_MAX = -1.0                # dBTP, common delivery ceiling
WATERMARK_MIN_SHARE = 0.95          # share of sampled frames in which the watermark is detected
SWITCHES_PER_MIN_REVIEW = 8.0       # ASSUMPTION: above this the reframing may read as jumpy
HARD_OPENING_END = ("reply_to_missing_question", "connective_opening", "fragment_opening", "mid_thought_end",
                    "payoff_outside_cut", "too_short", "too_long")
REVIEW_PENALTIES = {"long_setup": "long setup before the payoff", "payoff_after_half": "payoff arrives after half the clip"}
HARD_VISUAL = {"overflow", "face_collision", "headline_truncated", "caption_words_missing", "watermark_overlap",
               "collision"}
MANUAL_COMPLIANCE = [
    "footage is the campaign-supplied source (confirmed only by the owner's acquisition record)",
    "no change of meaning / no misleading edit (needs a human who has watched the clip against the source)",
    "caption wording is original and truthful (the generated caption is a draft)",
    "platform paid-promotion disclosure wording is acceptable (the brief does not address it)",
    "publication by the owner's own account; nothing is posted by the engine",
]


def _check(name: str, ok: bool, detail: str = "") -> dict:
    return {"name": name, "ok": bool(ok), "detail": detail}


def gate1(card: dict) -> dict:
    fg = card.get("file_gate") or {}
    loud = card.get("loudness") or {}
    lufs, tp = loud.get("lufs"), loud.get("true_peak_dbtp")
    checks = [_check("final-file gate (streams, chapters, durations, decode)", fg.get("ok"),
                     "; ".join(f"{p.get('check')}: {p.get('detail')}" for p in fg.get("problems", [])) or "ok"),
              _check(f"loudness {LUFS_RANGE[0]}..{LUFS_RANGE[1]} LUFS", lufs is not None and LUFS_RANGE[0] <= lufs <= LUFS_RANGE[1],
                     f"{lufs} LUFS"),
              _check(f"true peak <= {TRUE_PEAK_MAX} dBTP", tp is not None and tp <= TRUE_PEAK_MAX, f"{tp} dBTP")]
    return {"status": "pass" if all(c["ok"] for c in checks) else "fail", "checks": checks}


def gate2(card: dict, visual: dict, spec: dict, caption_text: str, disclosure_drawn: bool) -> dict:
    wm = card.get("watermark_presence") or {}
    share = (wm.get("present_frames", 0) / wm["frames"]) if wm.get("frames") else 0.0
    lo, hi = spec["duration_s"]
    dur = card.get("duration_render_s", 0.0)
    cap_problems = []
    for plat in spec["tags"]:
        cap_problems += C.check_caption(spec, plat, C.build_caption(spec, plat, caption_text or "clip"))
    vis_caption = [p for p in visual.get("problems", []) if p.get("check") in ("caption_words_missing", "headline_truncated")]
    checks = [_check(f"duration {lo}-{hi} s", lo <= dur <= hi, f"{dur} s"),
              _check(f"watermark detected in >= {WATERMARK_MIN_SHARE:.0%} of sampled frames", share >= WATERMARK_MIN_SHARE,
                     f"{wm.get('present_frames')}/{wm.get('frames')}"),
              _check("watermark clear of the assumed platform UI zones", not visual.get("watermark_in_ui_zone"),
                     str(visual.get("watermark_in_ui_zone") or "clear")),
              _check("on-screen #ad disclosure drawn", disclosure_drawn),
              _check("required tags and #ad in generated captions", not cap_problems, "; ".join(cap_problems) or "ok"),
              _check("captions complete and headline not truncated (measured on the rendered frames)", not vis_caption,
                     "; ".join(p["problem"] for p in vis_caption) or "ok")]
    ok = all(c["ok"] for c in checks)
    return {"status": "pass_automated_items" if ok else "fail", "checks": checks, "manual": list(MANUAL_COMPLIANCE)}


def _switches(card: dict) -> int | None:
    m = re.search(r"(\d+)\s+speaker switches", card.get("reframe_note") or "")
    return int(m.group(1)) if m else None


def gate3(card: dict, visual: dict, entity_audit: dict) -> dict:
    fails, reviews = [], []
    pens = card.get("penalties") or {}
    for p in HARD_OPENING_END:
        if p in pens:
            fails.append(f"{p.replace('_', ' ')}")
    for p, text in REVIEW_PENALTIES.items():
        if p in pens:
            reviews.append(f"{text} ({pens[p]})")
    plan, render = card.get("duration_plan_s"), card.get("duration_render_s")
    if plan and render:
        if render > plan + 1.0:
            fails.append(f"renderer extended the moment beyond the decision ({plan:.1f} s planned, {render:.1f} s rendered)")
        elif render < plan - 6.0:
            reviews.append(f"silence tightened by {plan - render:.1f} s ({plan:.1f} -> {render:.1f} s)")
    if not card.get("headline"):
        fails.append("no valid headline")
    elif card.get("headline_late"):
        reviews.append("headline's figure is spoken late in the clip")
    for p in visual.get("problems", []):
        (fails if p.get("check") in HARD_VISUAL else reviews).append(f"rendered text: {p.get('check')}: {p.get('problem')}")
    if entity_audit.get("verdict") == "blocked":
        fails.append("unverified name/entity in the headline: " + ", ".join(e["text"] for e in entity_audit["blocking"]))
    elif entity_audit.get("verdict") == "needs_review":
        reviews.append("names to confirm against audio/source: " + ", ".join(e["text"] for e in entity_audit["review"][:8]))
    sw, dur = _switches(card), card.get("duration_render_s") or 0
    if sw is not None and dur and sw / dur * 60 > SWITCHES_PER_MIN_REVIEW:
        reviews.append(f"{sw} speaker switches in {dur:.0f} s may feel jumpy (ASSUMPTION threshold)")
    if card.get("model_issues"):
        reviews.append("decision-maker's own noted weaknesses: " + "; ".join(map(str, card["model_issues"][:3])))
    status = "fail" if fails else "needs_review" if reviews else "pass"
    return {"status": status, "reasons": fails + reviews, "hard": fails, "review": reviews,
            "not_automated": ["whether the opening truly hooks a cold viewer", "whether the idea feels complete",
                              "whether the cut points feel natural", "whether the headline is accurate in context"]}


def gate4() -> dict:
    return {"status": "human_judgment_required",
            "needs_human": ["strength of the moment", "headline appeal", "audience relevance", "pacing",
                            "emotional or intellectual engagement", "professional presentation",
                            "would the owner publish it as-is"],
            "note": "A model score here would be an opinion, not a measurement; no virality prediction is made."}


def assess(card: dict, visual: dict, entity_audit: dict, spec: dict, caption_text: str, disclosure_drawn: bool) -> dict:
    g1, g2 = gate1(card), gate2(card, visual, spec, caption_text, disclosure_drawn)
    g3, g4 = gate3(card, visual, entity_audit), gate4()
    failed = [n for n, g in (("gate1", g1), ("gate2", g2), ("gate3", g3)) if g["status"] == "fail"]
    return {"gate1": g1, "gate2": g2, "gate3": g3, "gate4": g4,
            "publication": ("blocked: " + ", ".join(failed)) if failed else "awaiting_human_review"}
