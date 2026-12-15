"""Preferences: one-off changes never become preferences by themselves; a recurring change is proposed; only the owner's confirmation (with a scope) makes it count; scopes resolve by specificity."""
import json

import pytest

from backend import models as M, story_prefs as P, story_revise as R
from test_story_revise import plan, CAT_


def second_clip(session):
    session.add(M.Clip(id="clp_2", campaign_id="cmp_1", source_id="src_1", code="P06")); session.commit()


def quieter(session, clip_id):
    p = plan()
    new, rep = R.apply_operations(p, [{"op": "music_level", "delta_db": -3}], catalog=CAT_)
    P.record_signals(session, clip_id, "stp_x", p, rep)
    session.commit()


def test_a_single_change_is_recorded_but_proposes_nothing(session, seeded):
    quieter(session, "clp_1")
    assert P.suggest(session) == [] and session.query(M.StoryPreferenceSignal).count() == 1 and session.query(M.StoryPreference).count() == 0


def test_the_same_change_on_two_different_clips_is_proposed_and_still_changes_nothing(session, seeded):
    second_clip(session)
    quieter(session, "clp_1"); quieter(session, "clp_1")
    assert P.suggest(session) == []                                              # twice on ONE clip is not a recurring taste
    quieter(session, "clp_2")
    made = P.suggest(session); session.commit()
    assert len(made) == 1 and made[0].status == "proposed" and made[0].kind == "music_level_db_offset" and json.loads(made[0].value_json) == -3.0 and "clp_2" in made[0].basis
    eff = P.effective(session, "cmp_1", None, None)
    assert eff["kinds"] == {} and eff["version"] == "prefs-none"                 # a proposal shapes no plan
    assert P.suggest(session) == []                                              # and is not proposed twice


def test_confirming_needs_a_valid_scope_and_then_shapes_new_plans_only(session, seeded):
    second_clip(session)
    for c in ("clp_1", "clp_2"):
        quieter(session, c)
    pid = P.suggest(session)[0].id; session.commit()
    with pytest.raises(P.PrefError) as e:
        P.confirm(session, pid, "campaign", "")
    assert e.value.code == "scope_key_required"
    with pytest.raises(P.PrefError):
        P.confirm(session, pid, "campaign", "cmp_nope")
    P.confirm(session, pid, "campaign", "cmp_1"); session.commit()
    eff = P.effective(session, "cmp_1", None, None)
    assert eff["version"].startswith("prefs-") and eff["version"] != "prefs-none" and eff["kinds"]["music_level_db_offset"]["scope"] == "campaign"
    assert P.effective(session, "cmp_other", None, None)["kinds"] == {}           # another campaign is unaffected
    p = plan()
    P.apply_to_plan(p, eff)
    assert p["audio"]["music"]["level_db_under_dialogue"] == -11.0 and p["preferences"]["version"] == eff["version"] and p["preferences"]["applied"][0]["scope"] == "campaign"
    assert plan()["audio"]["music"]["level_db_under_dialogue"] == -8.0           # nothing already made changed


def test_a_more_specific_scope_wins_and_a_retired_preference_stops_applying(session, seeded):
    g = P.create(session, "music_level_db_offset", -6, "global")
    c = P.create(session, "music_level_db_offset", -2, "content_category", "advice")
    k = P.create(session, "music_level_db_offset", 0, "campaign", "cmp_1")
    session.commit()
    assert P.effective(session, "cmp_1", "advice", None)["kinds"]["music_level_db_offset"]["pref_id"] == k.id
    assert P.effective(session, "cmp_z", "advice", None)["kinds"]["music_level_db_offset"]["pref_id"] == c.id
    assert P.effective(session, "cmp_z", "numbers", None)["kinds"]["music_level_db_offset"]["pref_id"] == g.id
    P.retire(session, k.id); session.commit()
    assert P.effective(session, "cmp_1", "advice", None)["kinds"]["music_level_db_offset"]["pref_id"] == c.id


def test_preferences_for_pictures_and_effects_apply_to_a_new_plan_and_are_recorded():
    eff = {"version": "prefs-test", "kinds": {"cutaway_off": {"value": True, "pref_id": "prf_1", "scope": "global", "scope_key": ""}, "sfx_off": {"value": True, "pref_id": "prf_2", "scope": "global", "scope_key": ""},
                                             "zoom_factor": {"value": 0.6, "pref_id": "prf_3", "scope": "global", "scope_key": ""}}}
    p = P.apply_to_plan(plan(), eff)
    assert [e["technique_id"] for e in p["edits"]] == ["stat_chip", "emphasis_push_in"] and p["audio"]["sfx"] == [] and p["edits"][1]["params"]["zoom"] == pytest.approx(1.06, abs=0.001)
    assert {a["kind"] for a in p["preferences"]["applied"]} == {"cutaway_off", "sfx_off", "zoom_factor"}


def test_declined_stays_declined_until_something_new_happens(session, seeded):
    second_clip(session)
    for c in ("clp_1", "clp_2"):
        quieter(session, c)
    pid = P.suggest(session)[0].id
    P.decline(session, pid); session.commit()
    assert P.suggest(session) == []
    quieter(session, "clp_1"); session.commit()
    assert len(P.suggest(session)) == 1                                           # a third occurrence after a decline is new evidence; the owner is asked again


def test_values_are_validated_and_category_is_the_owners_label(session, seeded):
    with pytest.raises(P.PrefError):
        P.create(session, "music_level_db_offset", 40, "global")
    with pytest.raises(P.PrefError):
        P.create(session, "zoom_factor", "lots", "global")
    with pytest.raises(P.PrefError):
        P.create(session, "bogus", 1, "global")
    P.set_category(session, "clp_1", "  Advice  "); session.commit()
    assert session.get(M.ClipCategory, "clp_1").category == "advice"
