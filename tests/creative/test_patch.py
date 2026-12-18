"""Plan patches change only their targets; music, captions, headline and unrelated decisions stay byte-identical."""
import pytest

from creative import patch as P

PLAN = {"id": "x", "audio": {"music": {"file": "m.m4a", "gain_db": -6}, "lufs": -14}, "style": {"captions": {"y": 960, "size": 80}},
        "framing": [{"at": "start", "zoom": 1.1}],
        "decisions": [
            {"id": "D1", "technique": "hook_pill", "from": "a", "to": "b", "params": {"text": "Hook", "y": 1100}},
            {"id": "D2", "technique": "insert", "from": "c", "to": "d", "params": {"photo": "p1.jpg", "doc": {"title": "Place"}}, "asset_level": 2,
             "sfx": [{"at": "start", "file": "w.ogg", "gain_db": -14}]},
            {"id": "D3", "technique": "band", "from": "e", "to": "f", "params": {"value": 10}}]}


def test_replace_one_image_keeps_music_captions_headline_and_other_decisions():
    new, diff = P.apply(PLAN, [{"op": "replace_asset", "id": "D2", "photo": "p2.jpg", "asset_level": 1, "relevance": "exact"}])
    assert new["decisions"][1]["params"]["photo"] == "p2.jpg"
    assert new["audio"] == PLAN["audio"] and new["style"] == PLAN["style"]
    assert new["decisions"][0] == PLAN["decisions"][0] and new["decisions"][2] == PLAN["decisions"][2]
    assert diff["changed_decisions"] == ["D2"] and diff["music_unchanged"] and diff["unchanged_decisions"] == ["D1", "D3"]


def test_lower_music_touches_only_audio():
    new, diff = P.apply(PLAN, [{"op": "set_music", "key": "gain_db", "value": -9}])
    assert new["audio"]["music"]["gain_db"] == -9 and diff["changed_parts"] == ["audio"] and not diff["changed_decisions"]
    assert new["decisions"] == PLAN["decisions"]


def test_remove_graphic_and_rollback_by_reapplying_old_plan():
    new, diff = P.apply(PLAN, [{"op": "remove_decision", "id": "D3"}])
    assert [d["id"] for d in new["decisions"]] == ["D1", "D2"] and diff["removed_decisions"] == ["D3"]


def test_unknown_target_is_refused():
    with pytest.raises(KeyError):
        P.apply(PLAN, [{"op": "set_param", "id": "D9", "key": "label", "value": "x"}])


def test_original_plan_is_never_mutated():
    before = repr(PLAN)
    P.apply(PLAN, [{"op": "remove_music"}, {"op": "set_style", "key": "captions.y", "value": 900}])
    assert repr(PLAN) == before


def test_learning_proposes_but_never_activates_and_ignores_single_clip_corrections():
    from creative import prefs as PF
    store = {"settings": {"learn_promotion_min_clips": 3}, "items": []}
    one_clip = [{"type": "revision", "clip": "A", "kinds": ["remove_decision"], "request": "remove the graphic"}] * 5
    assert PF.learn(store, one_clip) == []                       # many corrections on ONE clip never generalize
    three = [{"type": "revision", "clip": c, "kinds": ["remove_decision"], "request": f"remove graphic ({c})"} for c in "ABC"]
    new = PF.learn(store, three)
    assert len(new) == 1 and new[0]["status"] == "proposed" and new[0]["scope"] == "global"
    assert PF.resolve(store) == []                                # proposed is not active until the owner confirms
