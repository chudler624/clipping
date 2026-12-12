"""Pilot episode manifests: one JSON file per authorized episode. ``validate`` returns a list of problems (empty =
usable); nothing is guessed or filled in. Public availability is never authorization.

    python -m clipcore.manifest tracker/manifests/*.json --need 3
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REQUIRED = ["episode_id", "campaign_id", "source_creator", "source_url", "source_file", "duration_min",
            "authorization", "campaign_rules"]
MIN_EPISODE_MIN = 20.0
ALLOWED_BASIS = {"campaign_brief", "written_permission"}


class ManifestError(ValueError):
    pass


def load(path: Path) -> dict:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ManifestError(f"{path}: not valid JSON ({e})") from e


def validate(m: dict) -> list[str]:
    probs = [f"{k}: missing" for k in REQUIRED if k not in m or m[k] in (None, "", {})]
    if "source_file" in m and m["source_file"] and not Path(m["source_file"]).is_file():
        probs.append(f"source_file: not found ({m['source_file']})")
    dur = m.get("duration_min")
    if isinstance(dur, (int, float)) and dur < MIN_EPISODE_MIN:
        probs.append(f"duration_min: {dur} is below the {MIN_EPISODE_MIN:g}-minute minimum")
    auth = m.get("authorization")
    if isinstance(auth, dict):
        if auth.get("basis") not in ALLOWED_BASIS:
            probs.append(f"authorization.basis: must be one of {sorted(ALLOWED_BASIS)} "
                         "(public availability is not authorization)")
        ev = auth.get("evidence_file")
        if not ev or not Path(ev).is_file():
            probs.append(f"authorization.evidence_file: not found ({ev})")
        if not auth.get("observed_on"):
            probs.append("authorization.observed_on: missing (date the brief or permission was captured)")
        if auth.get("scope_allows_internal_evaluation") is not True:
            probs.append("authorization.scope_allows_internal_evaluation: owner must confirm the brief or permission "
                         "allows internal evaluation copies (raters watch them; nothing is posted)")
    rules = m.get("campaign_rules")
    if isinstance(rules, dict) and rules.get("forbids_paid_disclosure"):
        probs.append("campaign_rules.disclosure: campaign forbids disclosing paid promotion, which conflicts with the "
                     "project's disclosure standard; do not use this campaign")
    for i, pc in enumerate(m.get("positive_controls") or []):
        if not pc.get("first_line") or not (pc.get("evidence") or pc.get("evidence_url")):
            probs.append(f"positive_controls[{i}]: needs first_line and evidence")
    return probs


def notes(m: dict) -> list[str]:
    return [] if m.get("positive_controls") else \
        ["no positive-control moments: arm F will be skipped for this episode"]


def validate_set(ms: list[dict], need: int = 3) -> list[str]:
    probs = []
    ids = [m.get("episode_id") for m in ms]
    probs += [f"duplicate episode_id: {i}" for i in sorted({i for i in ids if ids.count(i) > 1})]
    for m in ms:
        probs += [f"{m.get('episode_id', '?')}: {p}" for p in validate(m)]
    if len(ms) < need:
        probs.append(f"need {need} episodes, have {len(ms)}")
    return probs


def main(argv: "list[str] | None" = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("files", nargs="+", type=Path)
    ap.add_argument("--need", type=int, default=3)
    a = ap.parse_args(argv)
    ms = [load(p) for p in a.files]
    probs = validate_set(ms, a.need)
    for m in ms:
        for n in notes(m):
            print(f"note: {m.get('episode_id')}: {n}")
    shows = {m.get("source_creator") for m in ms}
    layouts = {m.get("layout") for m in ms}
    print(f"{len(ms)} episodes, {len(shows)} distinct creators, {len(layouts)} distinct layouts")
    for p in probs:
        print("PROBLEM:", p)
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main())
