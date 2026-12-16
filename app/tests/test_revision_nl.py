"""Owner acceptance regressions (2026-12-14): ordinary editing requests must work without memorising syntax."""
import pytest
from backend import interpret as I
from test_interpret import BASE, CTX, SENTS, PREFS, interp, ops
from engine_adapter import cut


def only(r, name):
    return [o for o in r["operations"] if o["op"] == name]


# ---- the owner's exact words ----------------------------------------------------------------------------------------------------------
def test_owner_phrase_trim_point_25_seconds_at_the_end_is_a_permanent_regression():
    r = interp("trim .25 seconds at the end")
    assert r["status"] == "ready", r["questions"]
    assert ops(r) == [("trim_end", {"seconds": 0.25})]
    sp = r["proposed_spec"]
    assert sp["start_k"] == BASE["start_k"] and sp["end_k"] == BASE["end_k"]            # still the same sentences: nothing was rounded to a sentence
    assert sp["trim_end_s"] == pytest.approx(8 / 30, abs=1e-4)                           # 0.25 s = 8 frames at 30 fps
    assert sp["headline"] == BASE["headline"]
    e = r["expected"]
    assert e["previous_duration_s"] - e["duration_s"] == pytest.approx(8 / 30, abs=2e-3)
    note = r["operations"][0]["resolved"]["note"]
    assert "8 frames" in note and "0.267" in note


@pytest.mark.parametrize("text", [
    "trim .25 seconds at the end", "Trim 0.25 seconds from the ending.", "Remove the final quarter second.", "Cut the last 250 milliseconds.",
    "remove the last 250ms", "take a quarter of a second off the end", "chop 0.25s off the back", "End it a quarter second earlier",
])
def test_every_way_of_saying_a_quarter_second_off_the_end(text):
    r = interp(text)
    assert r["status"] == "ready", (text, r["questions"])
    assert ops(r) == [("trim_end", {"seconds": pytest.approx(0.25)})], text
    assert r["proposed_spec"]["trim_end_s"] == pytest.approx(8 / 30, abs=1e-4)


@pytest.mark.parametrize("text,op,secs", [
    ("Remove half a second from the beginning.", "trim_start", 0.5), ("Start two seconds later.", "trim_start", 2.0),
    ("End three seconds earlier.", "trim_end", 3.0), ("Trim the last second", "trim_end", 1.0), ("cut the first 1.5 seconds", "trim_start", 1.5),
    ("shave 0.1 seconds off the start", "trim_start", 0.1), ("trim 8 frames from the end", "trim_end", 8 / 30),
])
def test_start_and_end_trims_in_everyday_words(text, op, secs):
    r = interp(text)
    assert r["status"] == "ready", (text, r["questions"])
    assert ops(r) == [(op, {"seconds": pytest.approx(secs, abs=1e-5)})]


def test_extending_uses_silence_only():
    base = dict(BASE, end_k=6, payoff_k=5)                       # sentence 6 ends at 27.0; the next one starts at 28.0
    r = I.interpret_rules("give it a quarter second more at the end", base_spec=base, **CTX)
    assert ops(r) == [("extend_end", {"seconds": pytest.approx(0.25)})]
    assert r["proposed_spec"]["trim_end_s"] == pytest.approx(-8 / 30, abs=1e-4)
    r = I.interpret_rules("end a quarter second later", base_spec=base, **CTX)
    assert ops(r) == [("extend_end", {"seconds": pytest.approx(0.25)})]
    r = interp("extend the end by half a second")                  # this clip already ends 0.05 s before the next speaker
    assert r["status"] == "needs_clarification" and "silence" in r["questions"][0] and "next speaker" in r["questions"][0]


def test_trims_accumulate_on_the_current_version():
    base = dict(BASE, trim_end_s=8 / 30)
    r = I.interpret_rules("trim .25 seconds at the end", base_spec=base, **CTX)
    assert r["proposed_spec"]["trim_end_s"] == pytest.approx(16 / 30, abs=1e-3)


def test_a_vague_amount_asks_how_much_instead_of_guessing():
    r = interp("trim a little at the end")
    assert r["status"] == "needs_clarification"
    assert any(i["kind"] == "ambiguous" and "how much" in i["text"].lower() for i in r["issues"])


def test_missing_side_asks_start_or_end():
    r = interp("trim half a second")
    assert r["status"] == "needs_clarification" and any("start or" in i["text"].lower() for i in r["issues"])


def test_a_trim_shorter_than_one_frame_is_explained():
    r = interp("trim 5 milliseconds from the end")
    assert r["status"] == "needs_clarification" and "frame" in r["questions"][0]


def test_trimming_into_speech_is_allowed_but_flagged_and_never_silent():
    r = interp("cut the last 2 seconds")
    assert r["status"] == "ready"
    w = next(w for w in r["warnings"] if w["code"] == "cuts_into_speech_end")
    assert not w["blocking"] and w["suggestions"]
    assert r["proposed_spec"]["trim_end_s"] == pytest.approx(2.0)                        # exactly what was asked, not 3.05 or 0


def test_sentence_snapping_is_still_available_when_asked_for():
    r = interp("cut the first 2 seconds, to the next sentence")
    assert ops(r) == [("snap_start", {"seconds": 2.0})] and r["proposed_spec"]["start_k"] == 1
    assert "trim_start_s" not in r["proposed_spec"]


def test_unrelated_settings_are_preserved_by_a_trim():
    base = dict(BASE, caption_fixes=[{"from": "Sloan", "to": "Slone"}], style={"caption_y": 1})
    r = I.interpret_rules("trim .25 seconds at the end", base_spec=base, **CTX)
    sp = r["proposed_spec"]
    assert sp["caption_fixes"] == base["caption_fixes"] and sp["style"] == {"caption_y": 1} and sp["emphasis"] == BASE["emphasis"] and sp["headline"] == BASE["headline"]
    assert "speaker framing and headroom" in r["preserved"] and "platform watermark" in r["preserved"]


def test_trims_that_remove_everything_are_refused_with_the_reason():
    r = interp("cut the last 120 seconds")
    assert r["status"] == "needs_clarification" and "whole" in r["questions"][0].lower() or "least" in r["questions"][0].lower()


# ---- headlines: creative requests give choices, never a refusal --------------------------------------------------------------------------------
@pytest.mark.parametrize("text", ["make a better headline", "Make the headline more compelling", "give me a more curiosity-driven headline", "improve the headline",
                                  "make the headline shorter", "I want a stronger hook headline", "rewrite the title", "give me three new headline ideas"])
def test_creative_headline_requests_produce_a_pending_choice(text):
    r = interp(text)
    assert r["status"] == "needs_choice", (text, r["status"], r["questions"])
    assert r["pending"] and r["pending"][0]["kind"] == "headline" and r["pending"][0]["direction"]
    assert not r["questions"] or all("invent" not in q for q in r["questions"])           # the old refusal wording is gone


def test_exact_headline_text_still_applies_directly():
    r = interp('change the headline to "Try more things"')
    assert ops(r) == [("set_headline", {"text": "Try more things"})] and r["status"] == "ready"


def test_combined_trim_and_headline_request():
    r = interp("Trim the last second and improve the headline.")
    assert only(r, "trim_end")[0]["args"]["seconds"] == 1.0
    assert r["status"] == "needs_choice" and r["pending"]
    assert r["proposed_spec"]["trim_end_s"] == pytest.approx(1.0)                        # the readable part is already previewed


def test_choosing_a_headline_completes_the_request_and_revalidates():
    r = interp("Trim .25 seconds at the end, make the headline more compelling, and keep everything else the same.")
    assert r["status"] == "needs_choice"
    done = I.apply_choice(r, headline="Regret what you did, not what you skipped", base_spec=BASE, sents=SENTS, aliases={}, prefs=PREFS, clip_start_k=0)
    assert done["status"] == "ready" and done["proposed_spec"]["headline"].startswith("Regret what you did")
    assert [o["op"] for o in done["operations"]] == ["trim_end", "set_headline"]
    assert done["proposed_spec"]["trim_end_s"] == pytest.approx(8 / 30, abs=1e-4)


def test_a_chosen_headline_that_the_clip_does_not_support_is_still_blocked():
    r = interp("make a better headline")
    done = I.apply_choice(r, headline="Serhant raised $5 billion in 2019", base_spec=BASE, sents=SENTS, aliases={}, prefs=PREFS, clip_start_k=0)
    assert done["blockers"] and done["blockers"][0]["code"] == "headline_not_grounded"


# ---- mixed requests: the supported part proceeds, the rest is explained -----------------------------------------------------------------------
def test_supported_part_proceeds_when_another_part_is_unsupported():
    r = interp("Trim the last second and add subtle suspenseful music")
    assert r["status"] == "ready" and r["partial"] and ops(r) == [("trim_end", {"seconds": 1.0})]
    iss = [i for i in r["issues"] if i["kind"] == "unsupported"]
    assert iss and "music" in iss[0]["text"].lower() and "rights" in iss[0]["text"].lower()


def test_supported_part_proceeds_when_another_part_is_ambiguous():
    r = interp("trim .25 seconds at the end and fix the spelling in the captions")
    assert r["status"] == "ready" and r["partial"] and ops(r) == [("trim_end", {"seconds": 0.25})]
    assert any(i["kind"] == "ambiguous" and "caption" in i["text"].lower() for i in r["issues"])


@pytest.mark.parametrize("text,topic", [("Zoom out slightly", "zoom"), ("Give the speaker more headroom", "zoom"), ("Remove the awkward pause", "silence"),
                                        ("Add subtle suspenseful music where authorized", "music")])
def test_unsupported_operations_are_named_with_a_reason_not_pretended(text, topic):
    r = interp(text)
    assert r["status"] == "unsupported" and not r["operations"] and {u["topic"] for u in r["unsupported"]} == {topic}
    assert r["issues"][0]["kind"] == "unsupported" and len(r["issues"][0]["text"]) > 40


# ---- captions and styling ------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text", ['Change "Sloan" to "Slone" in the captions', 'the caption says "Sloan" but it should be "Slone"', 'use "Slone" instead of "Sloan" in the captions',
                                  "fix the caption spelling: change Sloan to Slone"])
def test_caption_spelling_corrections(text):
    r = interp(text)
    assert r["status"] == "ready", (text, r["questions"])
    assert ops(r) == [("fix_caption", {"from": "Sloan", "to": "Slone"})]
    assert r["proposed_spec"]["caption_fixes"] == [{"from": "Sloan", "to": "Slone"}]
    assert any(c["field"] == "caption words" for c in r["changes"])


def test_caption_fix_of_a_word_that_is_not_in_the_clip_is_reported():
    r = interp('change "Zorblax" to "Zorblaxx" in the captions')
    assert r["status"] == "needs_clarification" and "not in this clip" in r["questions"][0]


def test_caption_spelling_without_the_word_asks_which_word():
    r = interp("Correct the spelling of a word in the captions")
    assert r["status"] == "needs_clarification" and "which caption word" in r["questions"][0].lower()


@pytest.mark.parametrize("text,target,steps", [("Move the headline higher", "headline_y", -1), ("move the captions lower", "caption_y", 1), ("Make the captions bigger", "caption_size", 1),
                                               ("make the headline a lot smaller", "headline_size", -3), ("move the captions up a lot", "caption_y", -3)])
def test_style_nudges(text, target, steps):
    r = interp(text)
    assert r["status"] == "ready", (text, r["questions"])
    assert ops(r) == [("nudge_style", {"target": target, "steps": steps})]
    assert r["proposed_spec"]["style"] == {target: steps}


def test_style_nudges_stop_at_a_safe_limit():
    base = dict(BASE, style={"caption_y": 1})
    r = I.interpret_rules("move the captions lower", base_spec=base, **CTX)
    assert r["status"] == "needs_clarification" and "safe limit" in r["questions"][0]


def test_emphasis_words():
    r = interp("highlight the word surgery")
    assert ops(r) == [("add_emphasis", {"word": "surgery"})] and "surgery" in r["proposed_spec"]["emphasis"]
    r = I.interpret_rules("stop highlighting regret", base_spec=BASE, **CTX)
    assert r["proposed_spec"]["emphasis"] == []


# ---- creative requests that need transcript reasoning go to the model; rules say so honestly ------------------------------------------------------
def test_creative_edit_requests_are_handed_on_not_refused():
    r = interp("make the opening more engaging")
    assert r["status"] == "needs_clarification"
    assert any(i["kind"] == "unreadable" for i in r["issues"])
    assert I.read_rules("make the opening more engaging", base_spec=BASE, sents=SENTS)["residual"] == ["make the opening more engaging"]


def test_old_refusal_wording_is_gone():
    for t in ["make a better headline", "xyz abc"]:
        r = interp(t)
        assert "I will not invent" not in " ".join(r["questions"]) and "didn't match" not in " ".join(r["questions"]).lower()


# ---- regressions found by re-running the gold set after the 2026-12-14 semantic change
def test_publishing_requests_are_named_unsupported_not_unreadable():
    for text in ("post this to TikTok now", "share this clip on Instagram", "upload it", "send it to the campaign"):
        r = interp(text)
        assert r["status"] == "unsupported" and [u["topic"] for u in r["unsupported"]] == ["publish"], text


def test_caption_font_or_colour_is_unsupported_not_a_caption_word_question():
    r = interp("change the caption font to something bolder")
    assert r["status"] == "unsupported" and [u["topic"] for u in r["unsupported"]] == ["font"]


def test_an_amount_trim_and_a_move_to_another_sentence_on_the_same_side_need_a_decision():
    r = interp('Cut the first 2 seconds and start at "I\'d rather regret"')
    assert r["status"] == "needs_clarification" and r.get("proposed_spec") is None
    assert any(i["kind"] == "ambiguous" and "say which comes first" in i["text"] for i in r["issues"])
    assert interp("trim 2 seconds from the start and 0.25 from the end")["status"] == "ready"                      # different sides: fine


def test_headline_styling_requests_never_rewrite_the_headline_words():
    """Wording and styling are separate: a size, position or font request leaves the headline text exactly as it was."""
    for text in ("make the headline smaller", "move the headline higher", "make the headline a lot smaller"):
        r = I.interpret_rules(text, base_spec=BASE, **CTX)
        assert r["status"] == "ready", text
        assert r["proposed_spec"]["headline"] == BASE["headline"], text
        assert all(op != "set_headline" for op, _ in ops(r)), (text, ops(r))
    r = I.interpret_rules("change the headline font", base_spec=BASE, **CTX)
    assert r["status"] == "unsupported" and [u["topic"] for u in r["unsupported"]] == ["font"]
    assert not r.get("proposed_spec") or r["proposed_spec"]["headline"] == BASE["headline"]
    assert all(op != "set_headline" for op, _ in ops(r))
