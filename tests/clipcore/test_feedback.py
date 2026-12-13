import json
from pathlib import Path

import pytest

from clipcore import boundaries as B
from clipcore import feedback as F

PREFS = Path(__file__).resolve().parents[2] / "config" / "feedback" / "preferences.json"


def test_shipped_preferences_load_and_every_scope_is_known():
    prefs = F.load_preferences(PREFS)
    assert len(prefs) >= 8 and {p["scope"].split(":")[0] for p in prefs} <= F.SCOPES


def test_only_active_scoped_and_supported_preferences_are_applied():
    prefs = F.load_preferences(PREFS)
    ids = lambda **kw: {p["id"] for p in F.applicable(prefs, **kw)}
    assert "P01-concise" in ids(campaign_id="higgsfield-20vc", source_id="hf20vc")
    assert "S01-hesitant-guest" in ids(source_id="hf20vc")
    assert "S01-hesitant-guest" not in ids(source_id="other-episode")          # source-specific stays with its source
    assert not ids(campaign_id="x") & {"U01-caption-taste", "T01-audio-pts", "C01-higgsfield-spelling"}  # subjective/technical/no overrides


def test_single_clip_evidence_is_not_enough():
    p = [{"id": "x", "scope": "general", "status": "active", "evidence": ["Clip 01"], "rule_overrides": {"opening.filler": 5}}]
    assert F.applicable(p) == []


def test_apply_returns_a_modified_copy_and_the_audit_trail():
    base = B.default_rules()
    new, applied = F.apply(base, F.applicable(F.load_preferences(PREFS), "higgsfield-20vc", "hf20vc"))
    assert base["duration"]["per_s_soft"] == 0.04 and new["duration"]["per_s_soft"] == 0.05
    assert {"preference": "P01-concise", "rule": "duration.per_s_soft", "from": 0.04, "to": 0.05} in applied


def test_unknown_scope_is_refused(tmp_path):
    f = tmp_path / "p.json"
    f.write_text(json.dumps({"preferences": [{"id": "a", "scope": "vibes"}]}))
    with pytest.raises(ValueError):
        F.load_preferences(f)
