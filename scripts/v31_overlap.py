"""Overlap of a set of new cards with every earlier export in runs/ (benchmark, engine v2, exploratory, v3 regression).

    python scripts/v31_overlap.py runs/v3/fresh/cards.json out.json [--exclude-dir runs/v3/fresh]
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from clipcore import overlap as O  # noqa: E402


def sha(p: Path) -> str | None:
    if not p.exists():
        return None
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def card_to_item(c: dict, label: str) -> dict | None:
    if "source_start" not in c or "source_end" not in c:
        return None
    return {"label": label, "start": float(c["source_start"]), "end": float(c["source_end"]), "headline": c.get("headline"),
            "sha": sha(Path(c["path"])) if c.get("path") else None}


def prior_items(exclude: set[str]) -> list[dict]:
    out = []
    for f in sorted((ROOT / "runs").rglob("cards.json")):
        rel = f.parent.relative_to(ROOT).as_posix()
        if any(rel.startswith(x) for x in exclude) or "/dbg" in rel or "/ep/" in rel:
            continue
        try:
            cards = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        for i, c in enumerate(cards):
            it = card_to_item(c, f"{rel}#{i + 1}")
            if it:
                out.append(it)
    # exploratory five (no source times in the cards): production plan
    pp = ROOT / "runs/explore-hf/hf20vc/production_plan.json"
    if pp.exists():
        try:
            for i, m in enumerate(json.loads(pp.read_text(encoding="utf-8")).get("moments", [])):
                if "start" in m and "end" in m:
                    out.append({"label": f"explore-hf#{i + 1}", "start": float(m["start"]), "end": float(m["end"]), "headline": m.get("headline"), "sha": None})
        except Exception:
            pass
    return out


def main() -> None:
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    excl = {sys.argv[i + 1] for i, a in enumerate(sys.argv) if a == "--exclude-dir"} | {src.parent.relative_to(ROOT).as_posix() if src.is_absolute() else src.parent.as_posix()}
    cards = json.loads(src.read_text(encoding="utf-8"))
    new = []
    for i, c in enumerate(cards):
        it = card_to_item(c, f"new#{i + 1}")
        it["id"] = c.get("file", f"new{i + 1}")
        new.append(it)
    prior = prior_items(excl)
    rep = O.report(new, prior)
    # also list every prior clip it overlaps, strongest relation first
    for it, n in zip(rep["items"], new):
        rel = [(O.classify(n, p), p["label"]) for p in prior]
        it["all_relations"] = sorted([r for r in rel if r[0] != "distinct"], key=lambda r: O._ORDER.index(r[0]))[:6]
    rep["prior_clips_compared"] = len(prior)
    dst.write_text(json.dumps(rep, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in rep.items() if k != "items"}))
    for it in rep["items"]:
        print(it["id"], it["class"], it["closest"], it["all_relations"][:3])


if __name__ == "__main__":
    main()
