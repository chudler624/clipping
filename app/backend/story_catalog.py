"""The technique catalog: a versioned, machine-readable list of editing techniques with honest status levels (app/story/technique_catalog.json)."""
from __future__ import annotations
import json
from pathlib import Path

CATALOG_PATH = Path(__file__).resolve().parents[1] / "story" / "technique_catalog.json"
STATUSES = ("cataloged", "planner_supported", "renderer_supported", "render_proven", "experimental", "unsupported")
PLANNABLE = ("renderer_supported", "render_proven")          # statuses the planner may propose
CATEGORIES = ("camera_framing", "contextual_visual", "informational_graphic", "pacing_continuity", "audio_emphasis")


class CatalogError(ValueError):
    pass


def load(path: Path | None = None) -> dict:
    cat = json.loads((path or CATALOG_PATH).read_text(encoding="utf-8"))
    problems = validate(cat)
    if problems:
        raise CatalogError("; ".join(problems))
    return cat


def validate(cat: dict) -> list[str]:
    probs, seen = [], set()
    if not cat.get("catalog_version"):
        probs.append("missing catalog_version")
    for t in cat.get("techniques", []):
        i = t.get("id", "?")
        if i in seen:
            probs.append(f"duplicate technique {i}")
        seen.add(i)
        if t.get("status") not in STATUSES:
            probs.append(f"{i}: unknown status {t.get('status')!r}")
        if t.get("category") not in CATEGORIES:
            probs.append(f"{i}: unknown category {t.get('category')!r}")
        for f in ("name", "purpose", "when_to_use", "when_not_to_use", "risks", "renderer"):
            if f not in t:
                probs.append(f"{i}: missing {f}")
        if "owner_retired" in t and not (t["owner_retired"].get("reason") and t["owner_retired"].get("date")):
            probs.append(f"{i}: owner_retired needs a date and a reason")
        if t.get("status") == "render_proven" and not any(e.get("kind") == "render_proof" and e.get("version_id") for e in t.get("evidence", [])):
            probs.append(f"{i}: marked render_proven without render-proof evidence (a rendered version id)")
        if t.get("status") in ("cataloged", "unsupported") and t.get("evidence"):
            probs.append(f"{i}: a {t['status']} technique should not carry render evidence")
    for t in cat.get("techniques", []):
        for c in t.get("conflicts_with", []):
            if c not in seen:
                probs.append(f"{t['id']}: conflicts_with unknown technique {c}")
    return probs


def by_id(cat: dict) -> dict:
    return {t["id"]: t for t in cat["techniques"]}


def retired(t: dict) -> dict | None:
    """The owner's rejection of this technique ({'date','reason'}), or None. A retired technique is never proposed or accepted in a new plan; old versions that used it are untouched."""
    return t.get("owner_retired") or None


def plannable(cat: dict) -> list[dict]:
    return [t for t in cat["techniques"] if t["status"] in PLANNABLE and not retired(t)]
