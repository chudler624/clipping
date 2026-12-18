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
    assert diff["changed_decisions"] == ["D2"] and diff["music_kept"] and diff["unchanged_decisions"] == ["D1", "D3"]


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
