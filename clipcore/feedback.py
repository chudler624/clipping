"""Human feedback as a small, auditable ledger plus curated preferences (engine v3). No model training, no database.

* ``ledger``: one record per reviewed clip (what was cut, by which method, with which preset, what the human said).
* ``preferences``: curated statements with a SCOPE (general / campaign / source / technical / subjective), the clips that
  support them, and optionally soft ``rule_overrides`` for the boundary rules. Only ``active`` preferences whose scope
  matches the run and that have at least ``min_evidence`` distinct clips are applied; subjective and technical ones are
  never converted into rules. Every applied override is returned so the run can record it.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

SCOPES = {"general", "campaign", "source", "technical", "subjective"}
APPLY_SCOPES = {"general", "campaign", "source"}


def load_preferences(path: Path) -> list[dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    prefs = data["preferences"] if isinstance(data, dict) else data
    for p in prefs:
        if p.get("scope", "").split(":")[0] not in SCOPES:
            raise ValueError(f"preference {p.get('id')}: unknown scope {p.get('scope')!r}")
    return prefs


def applicable(prefs: list[dict], campaign_id: str | None = None, source_id: str | None = None,
               min_evidence: int = 2) -> list[dict]:
    out = []
    for p in prefs:
        kind, _, target = p["scope"].partition(":")
        if p.get("status") != "active" or kind not in APPLY_SCOPES or not p.get("rule_overrides"):
            continue
        if len(set(p.get("evidence", []))) < min_evidence:
            continue
        if kind == "campaign" and target != campaign_id:
            continue
        if kind == "source" and target != source_id:
            continue
        out.append(p)
    return out


def apply(rules: dict, prefs: list[dict]) -> tuple[dict, list[dict]]:
    """A copy of ``rules`` with the overrides of ``prefs`` ('a.b.c': value) applied, and what changed."""
    new, applied = copy.deepcopy(rules), []
    for p in prefs:
        for dotted, value in p["rule_overrides"].items():
            node = new
            keys = dotted.split(".")
            for k in keys[:-1]:
                node = node[k]
            old = node[keys[-1]]
            node[keys[-1]] = value
            applied.append({"preference": p["id"], "rule": dotted, "from": old, "to": value})
    return new, applied


def record(clip: str, **fields) -> dict:
    """One ledger entry; the keys the engine needs to learn from a review later."""
    keys = ["source_moment", "method", "headline", "boundaries", "preset", "plan", "ratings", "publication",
            "rejection_reasons", "notes", "campaign_constraints"]
    return {"clip": clip, **{k: fields.get(k) for k in keys}}
