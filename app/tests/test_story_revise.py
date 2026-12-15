"""Owner changes to a Story Edit plan: every example request in the brief maps to validated structured operations, the input plan is never touched, refusals say why."""
import copy

import pytest

from backend import story_catalog as CAT, story_revise as R

import json as _json
CAT_ = CAT.load()
for _t in CAT_["techniques"]:
    _t.pop("owner_retired", None)          # plumbing tests: the retired techniques' render code still exists for old versions (see test_story_catalog for the retirement itself)


@pytest.fixture(autouse=True)
def _plumbing(plumbing_catalog):
    return plumbing_catalog


def edit(eid, tid, a, b, **params):
    return {"edit_id": eid, "technique_id": tid, "start_s": a, "end_s": b, "params": params, "rationale": "r", "evidence": {"quote": "20 million people watched it", "cue_index": 0}, "asset_id": None, "beat": "hook"}


def plan():
    return {"schema": "story-plan/1", "catalog_version": "1.3.0", "target_version_id": "ver_x", "target_sha256": "a" * 64, "duration_s": 36.0, "planner": {"kind": "model"}, "dropped": [], "status": "proposed",
            "edits": [edit("e1", "stat_chip", 3.0, 5.6, figure="20M", palette="slate", position_x=0.12, position_y=0.4, scale=0.6),
                      edit("e2", "wide_view", 12.0, 14.0, disclosure="d"),
                      edit("e3", "emphasis_push_in", 20.0, 22.6, zoom=1.10, ramp=0.4)],
            "audio": {"music": {"asset_id": "ast_m", "title": "Interview bed pad", "sha256": "b" * 64, "level_db_under_dialogue": -8.0, "lowpass_hz": 5000.0, "highpass_hz": 80.0, "fade_in_s": 1.0, "fade_out_s": 1.5,
                                "start_s": 0.0, "rights_state": "local_preview_only"},
                      "sfx": [{"asset_id": "ast_s", "title": "Camera shutter", "sha256": "c" * 64, "edit_id": "e1", "t": 3.0, "db": -3.0, "rights_state": "local_preview_only"},
                              {"asset_id": "ast_w", "title": "Light whoosh", "sha256": "d" * 64, "edit_id": "e2", "t": 12.0, "db": -2.0, "rights_state": "local_preview_only"}], "dialogue_only": False, "why": "w"}}


MUSIC = [{"asset_id": "ast_m", "title": "Interview bed pad", "mood": "neutral", "rights_state": "local_preview_only", "sha256": "b" * 64},
         {"asset_id": "ast_g", "title": "Goldberg Aria", "mood": "emotional storytelling", "rights_state": "local_preview_only", "sha256": "e" * 64}]


def run(text, p=None, **kw):
    p = p or plan()
    it = R.interpret(text, p)
    new, rep = R.apply_operations(p, it["operations"], catalog=CAT_, music=MUSIC, instruction=text, **kw)
    return it, new, rep


def test_the_input_plan_is_never_modified():
    p = plan(); before = copy.deepcopy(p)
    R.apply_operations(p, [{"op": "remove_edit", "edit_id": "e1"}, {"op": "remove_music"}], catalog=CAT_)
    assert p == before


def test_remove_the_cutaway_at_12_seconds():
    it, new, rep = run("Remove the cutaway at 12 seconds")
    assert it["operations"] == [{"op": "remove_edit", "edit_id": "e2"}]
    assert [e["edit_id"] for e in new["edits"]] == ["e1", "e3"] and [s["edit_id"] for s in new["audio"]["sfx"]] == ["e1"]      # its sound accent goes with it
    assert new["revision"]["state"] == "planned, not rendered"


def test_move_that_graphic_two_seconds_earlier_snaps_to_frames_and_moves_its_accent():
    it, new, rep = run("Move that graphic two seconds earlier")
    assert it["operations"] == [{"op": "move_edit", "edit_id": "e1", "shift_s": -2.0}]
    e = new["edits"][0]
    assert (e["start_s"], e["end_s"]) == (1.0, 3.6) and new["audio"]["sfx"][0]["t"] == 1.0 and e["owner_changes"]


def test_a_move_off_the_clip_is_refused_with_the_reason():
    _, new, rep = run("Move that graphic five seconds earlier")
    assert rep[0]["status"] == "refused" and "leave the clip" in rep[0]["reason"] and new["edits"][0]["start_s"] == 3.0


def test_use_a_more_subtle_punch_in():
    it, new, rep = run("Use a more subtle punch-in")
    assert it["operations"][0]["op"] == "framing_intensity" and it["operations"][0]["factor"] == 0.6
    z = new["edits"][2]["params"]["zoom"]
    assert 1.04 <= z < 1.10 and z == pytest.approx(1.06, abs=0.001)


def test_the_zoom_never_leaves_the_catalog_range():
    new, _ = R.apply_operations(plan(), [{"op": "framing_intensity", "factor": 0.2}], catalog=CAT_)
    assert new["edits"][2]["params"]["zoom"] == 1.04


def test_make_the_music_quieter_and_remove_it():
    it, new, rep = run("Make the music quieter")
    assert it["operations"] == [{"op": "music_level", "delta_db": -3.0}] and new["audio"]["music"]["level_db_under_dialogue"] == -11.0
    _, new2, _ = run("Make the music much quieter", new)
    assert new2["audio"]["music"]["level_db_under_dialogue"] == -17.0
    new3, rep3 = R.apply_operations(plan(), [{"op": "music_level", "delta_db": -40}], catalog=CAT_)
    assert new3["audio"]["music"]["level_db_under_dialogue"] == -24.0
    new4, rep4 = R.apply_operations(new3, [{"op": "music_level", "delta_db": -3}], catalog=CAT_)
    assert rep4[0]["status"] == "refused" and "quietest" in rep4[0]["reason"]
    _, gone, _ = run("Remove the music")
    assert gone["audio"]["music"] is None and gone["audio"]["sfx"]


def test_replace_the_music_with_something_more_emotional_uses_only_cleared_library_beds():
    it, new, rep = run("Replace the music with something more emotional")
    assert it["operations"] == [{"op": "replace_music", "mood": "emotional"}]
    assert new["audio"]["music"]["asset_id"] == "ast_g" and new["audio"]["music"]["level_db_under_dialogue"] == -8.0
    same, rep2 = R.apply_operations(plan(), [{"op": "replace_music", "mood": "aggressive metal"}], catalog=CAT_, music=MUSIC)
    assert rep2[0]["status"] == "refused" and "library has" in rep2[0]["reason"] and same["audio"]["music"]["asset_id"] == "ast_m"


def test_remove_the_camera_shutter_removes_only_that_effect_and_reports_a_miss():
    it, new, rep = run("Remove the camera shutter")
    assert it["operations"] == [{"op": "remove_sfx", "match": "camera shutter"}]
    assert [s["title"] for s in new["audio"]["sfx"]] == ["Light whoosh"]
    _, _, rep2 = run("Remove the riser", new)
    assert rep2[0]["status"] == "refused" and "this plan's effects: Light whoosh" in rep2[0]["reason"]


def test_leave_the_ending_clean_and_trim_the_end_is_routed_not_faked():
    p = plan(); p["edits"].append(edit("e4", "stat_chip", 33.0, 35.0, figure="5")); p["audio"]["sfx"].append({"asset_id": "ast_w", "title": "Light whoosh", "sha256": "d" * 64, "edit_id": "e4", "t": 33.0, "db": -2.0, "rights_state": "x"})
    it, new, rep = run("Leave the ending clean", p)
    assert it["operations"] == [{"op": "leave_ending_clean", "seconds": 3.0}] and "e4" not in [e["edit_id"] for e in new["edits"]] and all(s["edit_id"] != "e4" for s in new["audio"]["sfx"])
    it2 = R.interpret("Trim .25 seconds from the end", plan())
    assert it2["operations"] == [] and it2["routed"][0]["kind"] == "clean_revision"
    it3 = R.interpret("Generate a better headline", plan())
    assert it3["routed"][0]["kind"] == "headline_options"


def test_use_a_graphic_instead_of_that_photograph_needs_a_number_in_the_words():
    p = plan()
    p["edits"][1]["technique_id"] = "source_cutaway"
    it = R.interpret("Use a graphic instead of that photograph", p)
    assert it["operations"] == [{"op": "use_figure_instead", "edit_id": "e2"}]
    new, rep = R.apply_operations(p, it["operations"], catalog=CAT_)
    assert rep[0]["status"] == "applied" and new["edits"][1]["technique_id"] == "stat_chip" and new["edits"][1]["params"]["figure"] == "20M"
    p["edits"][1]["evidence"]["quote"] = "no number in here at all"
    new2, rep2 = R.apply_operations(p, it["operations"], catalog=CAT_)
    assert rep2[0]["status"] == "refused" and "no single number" in rep2[0]["reason"]


def test_make_this_section_less_busy_needs_a_range_then_keeps_the_strongest_edit():
    it = R.interpret("Make this section less visually busy", plan())
    assert it["operations"] == [] and it["questions"]
    it2, new, rep = run("Make the section between 2 and 15 seconds less busy")
    assert it2["operations"][0]["op"] == "less_busy" and [e["edit_id"] for e in new["edits"]] == ["e2", "e3"]          # wide_view outranks the chip


def test_keep_the_speaker_visible_here_removes_what_covers_the_picture_at_that_time():
    assert R.interpret("Keep the speaker visible here", plan())["questions"]
    it, new, _ = run("Keep the speaker visible at 12 seconds")
    assert it["operations"] == [{"op": "remove_edit", "edit_id": "e2"}] and "e2" not in [e["edit_id"] for e in new["edits"]]


def test_unmapped_clauses_are_listed_not_dropped():
    it = R.interpret("Make it feel more like a Netflix documentary. Remove the camera shutter", plan())
    assert it["operations"] == [{"op": "remove_sfx", "match": "camera shutter"}]
    assert it["unmapped"] and "Netflix" in it["unmapped"][0]["clause"]


def test_an_operation_that_breaks_a_rule_is_refused_and_the_rest_still_apply():
    def validate(p):
        return [f"{a['edit_id']} and {b['edit_id']} overlap" for i, a in enumerate(p["edits"]) for b in p["edits"][i + 1:] if a["start_s"] < b["end_s"] and b["start_s"] < a["end_s"]]
    ops = [{"op": "move_edit", "edit_id": "e2", "shift_s": 8.0}, {"op": "music_level", "delta_db": -3}]            # e2 would land on e3
    new, rep = R.apply_operations(plan(), ops, catalog=CAT_, validate=validate)
    assert [r["status"] for r in rep] == ["refused", "applied"] and "overlap" in rep[0]["reason"]
    assert new["edits"][1]["start_s"] == 12.0 and new["audio"]["music"]["level_db_under_dialogue"] == -11.0


def test_a_chip_that_moves_is_measured_again_and_refused_when_no_safe_place_exists():
    calls = []
    def placer(e):
        calls.append((e["start_s"], e["end_s"]))
        return None, "no position for the chip is clear of the speaker's head in every sampled frame"
    new, rep = R.apply_operations(plan(), [{"op": "move_edit", "edit_id": "e1", "shift_s": 1.0}], catalog=CAT_, placer=placer)
    assert calls == [(4.0, 6.6)] and rep[0]["status"] == "refused" and new["edits"][0]["start_s"] == 3.0
    def ok(e):
        return {"position_x": 0.88, "position_y": 0.4, "scale": 0.6, "label_kept": False, "clear_of_face": True}, None
    new2, rep2 = R.apply_operations(plan(), [{"op": "move_edit", "edit_id": "e1", "shift_s": 1.0}], catalog=CAT_, placer=ok)
    assert rep2[0]["status"] == "applied" and new2["edits"][0]["params"]["position_x"] == 0.88


def test_durations_are_bounded_by_the_catalog():
    new, rep = R.apply_operations(plan(), [{"op": "set_edit_duration", "edit_id": "e1", "duration_s": 9}], catalog=CAT_)
    assert rep[0]["status"] == "refused" and "lasts" in rep[0]["reason"]
    new, rep = R.apply_operations(plan(), [{"op": "set_edit_duration", "edit_id": "e1", "delta_s": -0.5}], catalog=CAT_)
    assert rep[0]["status"] == "applied" and new["edits"][0]["end_s"] == pytest.approx(5.1, abs=0.02)


def test_use_figure_instead_is_refused_when_the_owner_has_retired_the_badge():
    import copy
    retired = copy.deepcopy(CAT_)
    for t in retired["techniques"]:
        if t["id"] == "stat_chip":
            t["owner_retired"] = {"date": "2026-12-15", "reason": "rejected"}
    new, rep = R.apply_operations(plan(), [{"op": "use_figure_instead", "edit_id": "e2"}], catalog=retired)
    assert rep[0]["status"] == "refused" and "rejected by the owner" in rep[0]["reason"] and new["edits"][1]["technique_id"] == plan()["edits"][1]["technique_id"]
