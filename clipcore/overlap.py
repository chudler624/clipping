"""Duplicate detection for exported clips (stdlib only).

Classes, strongest first: byte_identical (same file bytes), identical_cut (same source start and end within tolerance,
same headline), alternative_headline (same cut, different headline), substantial_overlap (most of the shorter clip's
source seconds lie inside the other), distinct. Only `distinct` clips count as newly discovered moments.
"""
from __future__ import annotations

CUT_TOL_S = 1.0         # start and end both within this: the same cut
OVERLAP_SHARE = 0.5     # share of the shorter clip's seconds inside the other: substantial overlap (ASSUMPTION; recorded in reports)


def overlap_s(a: dict, b: dict) -> float:
    return max(0.0, min(a["end"], b["end"]) - max(a["start"], b["start"]))


def classify(a: dict, b: dict) -> str:
    if a.get("sha") and a.get("sha") == b.get("sha"):
        return "byte_identical"
    if abs(a["start"] - b["start"]) <= CUT_TOL_S and abs(a["end"] - b["end"]) <= CUT_TOL_S:
        same = (a.get("headline") or "").strip().lower() == (b.get("headline") or "").strip().lower()
        return "identical_cut" if same else "alternative_headline"
    shorter = min(a["end"] - a["start"], b["end"] - b["start"])
    if shorter > 0 and overlap_s(a, b) / shorter >= OVERLAP_SHARE:
        return "substantial_overlap"
    return "distinct"


_ORDER = ["byte_identical", "identical_cut", "alternative_headline", "substantial_overlap", "distinct"]


def report(new: list[dict], prior: list[dict]) -> dict:
    """For each new clip its strongest relation to any prior clip (and to earlier new clips), and the count of distinct moments."""
    items, seen = [], []
    for n in new:
        best, who = "distinct", None
        for p in prior + seen:
            c = classify(n, p)
            if _ORDER.index(c) < _ORDER.index(best):
                best, who = c, p.get("label") or p.get("id")
        items.append({"id": n.get("id"), "headline": n.get("headline"), "start": n["start"], "end": n["end"],
                      "class": best, "closest": who})
        seen.append(n)
    return {"items": items, "distinct_new": sum(1 for i in items if i["class"] == "distinct"),
            "by_class": {c: sum(1 for i in items if i["class"] == c) for c in _ORDER}}
