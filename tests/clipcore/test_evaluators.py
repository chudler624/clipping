import json

import pytest

from clipcore import evaluators as E

BASE = ("Most startups do not fail because of money. They fail because the founders lose focus. "
        "I watched this happen three times in a row. Each time the pattern was identical and the lesson was clear.")


def test_defect_incomplete_start_begins_mid_sentence():
    t = E.make_defect("incomplete_start", BASE)
    assert not t.startswith("Most startups") and BASE.endswith(t.split()[-1]) and len(t) < len(BASE)
    assert t[0].islower()


def test_defect_incomplete_end_stops_without_punctuation():
    t = E.make_defect("incomplete_end", BASE)
    assert not t.rstrip().endswith((".", "!", "?")) and t.startswith("Most startups") and len(t) < len(BASE)


def test_defect_weak_opening_prepends_filler():
    t = E.make_defect("weak_opening", BASE)
    assert t.endswith(BASE) and any(f in t.split(BASE)[0].lower() for f in ("um", "you know", "anyway"))


def test_defect_sponsor_inserts_a_promo_read():
    t = E.make_defect("sponsor", BASE)
    assert "promo code" in t.lower() or "brought to you by" in t.lower()


def test_defect_missing_context_opens_with_dangling_reference():
    t = E.make_defect("missing_context", BASE)
    assert t.lower().startswith(("and that's why", "so he", "but then they", "which is why"))


def test_clean_is_unchanged_and_unknown_defect_is_refused():
    assert E.make_defect("clean", BASE) == BASE
    with pytest.raises(ValueError):
        E.make_defect("nonsense", BASE)


def test_build_text_items_labels_every_defect_for_every_base_deterministically():
    bases = [BASE, BASE.replace("startups", "companies")]
    a = E.build_text_items(bases, seed=1)
    b = E.build_text_items(bases, seed=1)
    assert [i.id for i in a] == [i.id for i in b] and len(a) == len(bases) * len(E.TEXT_DEFECTS)
    assert {i.defect for i in a} == set(E.TEXT_DEFECTS)
    assert all(i.expected_reject == (i.defect != "clean") for i in a)


def test_parse_verdict_accepts_valid_and_rejects_bad_shapes():
    ok = E.parse_verdict(json.dumps({"verdict": "reject", "problems": ["sponsor"], "reason": "ad read"}))
    assert ok == {"verdict": "reject", "problems": ["sponsor"], "reason": "ad read"}
    for bad in ["no json", json.dumps({"verdict": "maybe", "problems": [], "reason": ""}),
                json.dumps({"verdict": "ok", "problems": ["not_a_code"], "reason": ""})]:
        with pytest.raises(E.EvalError):
            E.parse_verdict(bad)


def test_score_text_eval_reports_detection_per_defect_and_false_rejects():
    items = [E.EvalItem("i1", "clean", BASE, False), E.EvalItem("i2", "clean", BASE, False),
             E.EvalItem("i3", "sponsor", "x", True), E.EvalItem("i4", "incomplete_end", "y", True)]
    answers = {"i1": {"verdict": "ok", "problems": []},
               "i2": {"verdict": "reject", "problems": ["weak_opening"]},          # false reject
               "i3": {"verdict": "reject", "problems": ["sponsor"]},               # caught, right code
               "i4": {"verdict": "reject", "problems": ["weak_opening"]}}          # caught, wrong code
    s = E.score_text_eval(items, answers)
    assert s["false_reject_rate"] == 0.5 and s["detect"]["sponsor"] == 1.0 and s["detect"]["incomplete_end"] == 1.0
    assert s["code_match"]["sponsor"] == 1.0 and s["code_match"]["incomplete_end"] == 0.0
    assert s["n_valid"] == 4 and s["validity"] == 1.0


def test_score_handles_invalid_answers_as_misses():
    items = [E.EvalItem("i1", "sponsor", "x", True)]
    s = E.score_text_eval(items, {"i1": None})
    assert s["validity"] == 0.0 and s["detect"]["sponsor"] == 0.0


def test_vision_item_labels_and_score():
    items = [E.VisionItem("v1", "clean", "a.jpg", {"face_visible": True, "caption_legible": True,
                                                   "caption_overlaps_face": False, "caption_cut_off": False}),
             E.VisionItem("v2", "caption_over_face", "b.jpg", {"face_visible": True, "caption_legible": True,
                                                               "caption_overlaps_face": True, "caption_cut_off": False})]
    answers = {"v1": {"face_visible": True, "caption_legible": True, "caption_overlaps_face": False, "caption_cut_off": False},
               "v2": {"face_visible": True, "caption_legible": True, "caption_overlaps_face": False, "caption_cut_off": False}}
    s = E.score_vision_eval(items, answers)
    assert s["accuracy"]["caption_overlaps_face"] == 0.5 and s["accuracy"]["face_visible"] == 1.0
    assert s["defect_recall"]["caption_over_face"] == 0.0


def test_run_text_eval_collects_answers_timings_and_scores(tmp_path):
    from clipcore.llm import LLMResult
    items = [E.EvalItem("a", "clean", "Good clip.", False), E.EvalItem("b", "sponsor", "Promo code now.", True)]
    seen = []

    def call(system, user, schema=None):
        seen.append(schema)
        ok = "Promo" not in user
        text = json.dumps({"verdict": "ok" if ok else "reject", "problems": [] if ok else ["sponsor"], "reason": "r"})
        return LLMResult(text, "fake", 100, 20, 1.5, 0.0, {"model": "fake"}, timings={"total_s": 1.5})

    out = E.run_text_eval("fake", items, call, tmp_path / "t.json")
    assert out["scores"]["false_reject_rate"] == 0.0 and out["scores"]["detect"]["sponsor"] == 1.0
    assert out["mean_seconds"] == 1.5 and seen[0]["properties"]["verdict"]["enum"] == ["ok", "reject"]
    assert json.loads((tmp_path / "t.json").read_text())["model"] == "fake"


def test_run_text_eval_counts_unparseable_answers_as_invalid(tmp_path):
    from clipcore.llm import LLMResult
    items = [E.EvalItem("a", "sponsor", "x", True)]
    call = lambda s, u, schema=None: LLMResult("garbage", "fake", 1, 1, 0.1, 0.0, {})   # noqa: E731
    out = E.run_text_eval("fake", items, call, tmp_path / "t.json", retries=1)
    assert out["scores"]["validity"] == 0.0 and out["retries_used"] == 1
