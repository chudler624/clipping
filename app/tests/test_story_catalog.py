import json, copy
import pytest
from backend import story_catalog as SC


def test_shipped_catalog_is_valid_and_versioned():
    cat = SC.load()
    assert cat["catalog_version"] and len(cat["techniques"]) >= 10
    assert set(cat["status_levels"]) == set(SC.STATUSES)
    cats = {t["category"] for t in cat["techniques"]}
    assert cats == set(SC.CATEGORIES)                     # every kind of technique in the brief is represented


def test_nothing_is_render_proven_without_evidence_of_a_real_version():
    cat = SC.load()
    for t in cat["techniques"]:
        if t["status"] == "render_proven":
            assert all(e["kind"] == "render_proof" and e["version_id"].startswith("ver_") for e in t["evidence"]) and t["evidence"]


def test_validator_rejects_unproven_claims_and_bad_data():
    cat = copy.deepcopy(SC.load())
    cat["techniques"][0]["status"] = "render_proven"; cat["techniques"][0]["evidence"] = []
    assert any("without render-proof" in p for p in SC.validate(cat))
    cat = copy.deepcopy(SC.load()); cat["techniques"][1]["status"] = "magic"
    assert any("unknown status" in p for p in SC.validate(cat))
    cat = copy.deepcopy(SC.load()); cat["techniques"].append(copy.deepcopy(cat["techniques"][0]))
    assert any("duplicate" in p for p in SC.validate(cat))
    cat = copy.deepcopy(SC.load()); cat["techniques"][0]["conflicts_with"] = ["nope"]
    assert any("unknown technique" in p for p in SC.validate(cat))


def test_only_renderable_techniques_are_plannable_and_unbuilt_ones_are_not():
    cat = SC.load()
    ids = {t["id"] for t in SC.plannable(cat)}
    assert {"emphasis_push_in", "fact_card_cutaway", "music_bed_ducked", "dialogue_only"} <= ids
    assert not ids & {"photo_cutaway", "name_title", "cold_open_hook", "focal_reframe"}


def test_conflicts_are_symmetric_where_both_sides_are_declared():
    by = SC.by_id(SC.load())
    for t in by.values():
        for c in t["conflicts_with"]:
            assert t["id"] in by[c]["conflicts_with"], f"{t['id']} conflicts with {c} but not the reverse"


def test_the_owners_rejected_techniques_are_never_plannable_but_stay_in_the_catalog_for_history():
    cat = SC.load()
    by = SC.by_id(cat)
    ids = {t["id"] for t in SC.plannable(cat)}
    for tid in ("stat_chip", "wide_view"):
        assert SC.retired(by[tid]) and tid not in ids and by[tid]["evidence"]          # kept, with its evidence, so old versions stay explainable
        assert SC.retired(by[tid])["date"] == "2026-12-15" and SC.retired(by[tid])["reason"]
    bad = copy.deepcopy(cat); bad["techniques"][0]["owner_retired"] = {"reason": ""}
    assert any("owner_retired" in p for p in SC.validate(bad))


def test_the_planner_refuses_a_retired_technique_with_the_owners_reason():
    from backend import story_edit as SE
    cat = SC.load(); by = SC.by_id(cat)
    edit, why = SE.build_edit(by, [{"start": 0.0, "end": 6.0, "text": "20 million people watched it"}], 30.0, {"technique_id": "stat_chip", "quote": "20 million people watched it", "figure": "20M"}, 1)
    assert edit is None and "rejected by the owner" in why
    assert "stat_chip" not in SE.TECH_ENUM and "wide_view" not in SE.TECH_ENUM
