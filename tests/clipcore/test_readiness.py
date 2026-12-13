"""Four separate gates; a technically valid file must not imply campaign, editorial or creative readiness."""
from clipcore import readiness as R

SPEC = {"duration_s": [30, 60], "disclosure": {"caption_prefix": "#ad"},
        "tags": {"instagram": ["@higgsfield.ai", "@20vchq"], "youtube": ["@HiggsfieldAI", "@20VC"]}}


def card(**over):
    c = {"file_gate": {"ok": True, "problems": []}, "loudness": {"lufs": -14.0, "true_peak_dbtp": -1.9},
         "duration_render_s": 45.0, "watermark_presence": {"frames": 90, "present_frames": 90},
         "penalties": {}, "headline": "Margins over 80% with open models", "headline_late": False,
         "model_issues": [], "reframe_note": "face tracked in 99% of frames, 5 faces framed, 3 speaker switches, zoom 1.1",
         "time_to_payoff_s": 6.0, "reason_rejected": []}
    c.update(over)
    return c


VIS = {"problems": [], "watermark_in_ui_zone": []}
ENT = {"verdict": "clean", "review": [], "blocking": []}


def test_gate1_fails_on_bad_file_even_when_everything_else_is_fine():
    g = R.gate1(card(file_gate={"ok": False, "problems": [{"check": "chapters", "detail": "25 chapters"}]}))
    assert g["status"] == "fail" and any("chapters" in c["detail"] for c in g["checks"] if not c["ok"])


def test_gate1_loudness_and_peak_limits():
    assert R.gate1(card())["status"] == "pass"
    assert R.gate1(card(loudness={"lufs": -23.0, "true_peak_dbtp": -2.0}))["status"] == "fail"
    assert R.gate1(card(loudness={"lufs": -14.0, "true_peak_dbtp": 0.3}))["status"] == "fail"


def test_gate2_separates_automated_from_manual_items():
    g = R.gate2(card(), VIS, SPEC, caption_text="Margins", disclosure_drawn=True)
    assert g["status"] in ("pass", "pass_automated_items")
    assert g["manual"] and all(isinstance(m, str) for m in g["manual"])
    assert any(c["name"] == "required tags and #ad in generated captions" and c["ok"] for c in g["checks"])


def test_gate2_fails_when_watermark_missing_or_disclosure_not_drawn():
    g = R.gate2(card(watermark_presence={"frames": 90, "present_frames": 40}), VIS, SPEC, "x", True)
    assert g["status"] == "fail"
    g = R.gate2(card(), VIS, SPEC, "x", disclosure_drawn=False)
    assert g["status"] == "fail"


def test_gate3_hard_fail_conditions():
    for pen in ("reply_to_missing_question", "connective_opening", "mid_thought_end", "fragment_opening"):
        assert R.gate3(card(penalties={pen: 3.0}), VIS, ENT)["status"] == "fail"
    assert R.gate3(card(headline=None), VIS, ENT)["status"] == "fail"
    assert R.gate3(card(), {"problems": [{"check": "headline_truncated", "problem": "x"}]}, ENT)["status"] == "fail"
    assert R.gate3(card(), VIS, {"verdict": "blocked", "blocking": [{"text": "Avina"}], "review": []})["status"] == "fail"


def test_gate3_review_conditions_are_not_failures():
    g = R.gate3(card(penalties={"long_setup": 1.5}), VIS, ENT)
    assert g["status"] == "needs_review" and any("long setup" in r for r in g["reasons"])
    g = R.gate3(card(), VIS, {"verdict": "needs_review", "blocking": [], "review": [{"text": "Chad", "status": "unresolved"}]})
    assert g["status"] == "needs_review"
    g = R.gate3(card(reframe_note="face tracked, 12 speaker switches, zoom 1.1", duration_render_s=40.0), VIS, ENT)
    assert g["status"] == "needs_review" and any("speaker switches" in r for r in g["reasons"])
    assert R.gate3(card(), {"problems": [{"check": "ui_zone", "problem": "x"}]}, ENT)["status"] == "needs_review"


def test_gate3_pass_when_clean():
    assert R.gate3(card(), VIS, ENT)["status"] == "pass"


def test_gate4_is_never_automated_and_publication_is_never_ready():
    g4 = R.gate4()
    assert g4["status"] == "human_judgment_required"
    full = R.assess(card(), VIS, ENT, SPEC, caption_text="x", disclosure_drawn=True)
    assert full["publication"] == "awaiting_human_review"
    bad = R.assess(card(headline=None), VIS, ENT, SPEC, caption_text="x", disclosure_drawn=True)
    assert bad["publication"].startswith("blocked") and "gate3" in bad["publication"]


def test_gate3_fails_when_the_renderer_extended_the_decision_beyond_its_plan():
    """Regression (arm C, moment 2): plan 18 s, renderer padded it to 57.7 s, so the card described footage that was not the clip."""
    g = R.gate3(card(duration_plan_s=18.0, duration_render_s=57.7), VIS, ENT)
    assert g["status"] == "fail" and any("extended" in r for r in g["hard"])
    assert R.gate3(card(duration_plan_s=54.25, duration_render_s=51.97), VIS, ENT)["status"] == "pass"   # normal pause tightening


def test_gate3_flags_heavy_tightening_for_review():
    g = R.gate3(card(duration_plan_s=58.0, duration_render_s=48.0), VIS, ENT)
    assert g["status"] == "needs_review" and any("tightened" in r for r in g["review"])
