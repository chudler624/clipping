import json
from pathlib import Path

import pytest

from clipcore import manifest as M


def good(tmp_path: Path, **over) -> dict:
    src = tmp_path / "ep.mp4"
    src.write_bytes(b"x")
    ev = tmp_path / "brief.png"
    ev.write_bytes(b"x")
    d = {"episode_id": "ep1", "campaign_id": "cr-abc", "marketplace": "Content Rewards",
         "source_creator": "Some Show", "source_url": "https://example.com/ep1", "duration_min": 42.0,
         "source_file": str(src), "authorization": {"basis": "campaign_brief", "evidence_file": str(ev),
                                                    "observed_on": "2026-12-12", "scope_allows_internal_evaluation": True},
         "campaign_rules": {"platforms": ["tiktok"], "cross_posting": "allowed", "editing": "free",
                            "disclosure": "#ad first, platform toggle", "forbids_paid_disclosure": False},
         "layout": "two-person video call", "candidate_pool": {"k": 30, "min_s": 20, "max_s": 60},
         "positive_controls": [{"first_line": "the thing nobody tells you", "evidence": "creator's top short, 2026-12-10",
                                "evidence_url": "https://example.com/short"}]}
    d.update(over)
    return d


def test_valid_manifest_has_no_problems(tmp_path):
    assert M.validate(good(tmp_path)) == []


@pytest.mark.parametrize("key", ["episode_id", "campaign_id", "source_creator", "source_url", "source_file",
                                 "duration_min", "authorization", "campaign_rules"])
def test_missing_required_field_is_reported(tmp_path, key):
    d = good(tmp_path)
    del d[key]
    assert any(key in p for p in M.validate(d))


def test_missing_source_file_and_evidence_file_are_reported(tmp_path):
    d = good(tmp_path)
    d["source_file"] = str(tmp_path / "nope.mp4")
    d["authorization"]["evidence_file"] = str(tmp_path / "nope.png")
    probs = M.validate(d)
    assert any("source_file" in p and "not found" in p for p in probs)
    assert any("evidence_file" in p and "not found" in p for p in probs)


def test_public_availability_is_not_authorization(tmp_path):
    d = good(tmp_path)
    d["authorization"]["basis"] = "publicly_available"
    assert any("authorization.basis" in p for p in M.validate(d))


def test_short_episode_is_reported(tmp_path):
    assert any("duration_min" in p for p in M.validate(good(tmp_path, duration_min=12)))


def test_campaign_that_forbids_paid_disclosure_is_blocked(tmp_path):
    d = good(tmp_path)
    d["campaign_rules"]["forbids_paid_disclosure"] = True
    assert any("disclosure" in p for p in M.validate(d))


def test_internal_evaluation_scope_must_be_confirmed(tmp_path):
    d = good(tmp_path)
    d["authorization"]["scope_allows_internal_evaluation"] = None
    assert any("internal" in p for p in M.validate(d))


def test_positive_control_needs_evidence(tmp_path):
    d = good(tmp_path)
    d["positive_controls"] = [{"first_line": "x"}]
    assert any("positive_controls" in p for p in M.validate(d))


def test_no_positive_controls_is_allowed_but_noted(tmp_path):
    d = good(tmp_path, positive_controls=[])
    assert M.validate(d) == []
    assert M.notes(d) == ["no positive-control moments: arm F will be skipped for this episode"]


def test_set_requires_distinct_episodes_and_reports_diversity(tmp_path):
    a = good(tmp_path)
    b = good(tmp_path, episode_id="ep1")
    assert any("duplicate episode_id" in p for p in M.validate_set([a, b], need=2))
    c = good(tmp_path, episode_id="ep2", source_creator="Another", layout="solo talking head")
    assert M.validate_set([a, c], need=2) == []
    assert any("need 3" in p for p in M.validate_set([a, c], need=3))


def test_load_reads_json_and_flags_bad_json(tmp_path):
    p = tmp_path / "m.json"
    p.write_text(json.dumps(good(tmp_path)), encoding="utf-8")
    assert M.load(p)["episode_id"] == "ep1"
    p.write_text("{", encoding="utf-8")
    with pytest.raises(M.ManifestError):
        M.load(p)
