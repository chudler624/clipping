from clipcore import export_verify as X


def W(text, t0=0.0, step=0.4):
    out, t = [], t0
    for tok in text.split():
        out.append({"word": tok, "start": round(t, 2), "end": round(t + 0.3, 2)})
        t += step
    return out


def test_complete_ending_passes():
    r = X.check_edges(W("It is just part of the culture to give back."), W("Remember that I come from an Asian family."), 18.0, last_word_end=17.7,
                      plan_first="Remember that I come from an Asian family.", plan_last="It is just part of the culture to give back.",
                      first_face=True, last_face=True)
    assert r["ok"], r


def test_trailing_conjunction_and_empty_frame_fail():
    r = X.check_edges(W("We launched and"), W("So what happened"), 25.2, last_word_end=25.1, plan_first="So what happened", plan_last="We launched the product and everything changed after that.",
                      first_face=True, last_face=False)
    kinds = {p["check"] for p in r["problems"]}
    assert {"trailing_conjunction", "empty_last_frame", "ending_differs_from_plan"} <= kinds and not r["ok"]


def test_question_unanswered_and_clipped_word():
    r = X.check_edges(W("Why did that happen?"), W("Why"), 12.0, last_word_end=12.0, plan_first="Why", plan_last="Why did that happen?",
                      first_face=True, last_face=True)
    kinds = {p["check"] for p in r["problems"]}
    assert "ends_on_question" in kinds and "word_clipped_at_end" in kinds


def test_empty_first_frame_is_a_problem():
    r = X.check_edges(W("done."), W("Hello there"), 20.0, last_word_end=19.0, plan_first="Hello there", plan_last="done.", first_face=False, last_face=True)
    assert any(p["check"] == "empty_first_frame" for p in r["problems"])


def test_opening_mismatch_flagged_but_tolerates_asr_noise():
    ok = X.check_edges(W("end."), W("the quick brown fox"), 10.0, 9.0, plan_first="The quick brown fox.", plan_last="end.", first_face=True, last_face=True)
    assert ok["ok"]
    bad = X.check_edges(W("end."), W("completely different words here"), 10.0, 9.0, plan_first="The quick brown fox.", plan_last="end.",
                        first_face=True, last_face=True)
    assert any(p["check"] == "opening_differs_from_plan" for p in bad["problems"])


def test_ending_then_with_full_stop_is_not_a_dangling_word():
    r = X.check_edges(W("I just lost the touch with reality back then."), W("Oh actually we spent more than a year"), 31.2, 31.0,
                      plan_first="Actually, we spent more than a year", plan_last="I just lost the touch with reality back then.", first_face=True, last_face=True)
    assert r["ok"], r


def test_plan_says_more_than_was_exported():
    # the export stopped before the planned last sentence (a renderer that re-snapped the end)
    r = X.check_edges(W("so we felt we have just one attempt left"), W("so what happened when we launched"), 25.2, 23.6,
                      plan_first="So what happened when we launched?", plan_last="And frankly, I feel I am responsible because I was focusing on the wrong things.",
                      first_face=True, last_face=True)
    assert any(p["check"] == "ending_differs_from_plan" for p in r["problems"])
