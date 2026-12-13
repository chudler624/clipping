"""The editorial model pass: numbered lines in, structured choices out, every choice verified against the transcript."""
import json
from pathlib import Path

from clipcore import editorial as E
from clipcore import editorial_pass as EP

ROOT = Path(__file__).resolve().parents[2]
PACK = ROOT / "skills" / "clip-editorial"
ALIASES = {"Higgsfield": ["Hicksfield"], "AppLovin": ["App Lovin"]}


def sents():
    words = []
    lines = [("S2", "So how much do you spend on models per month?"), ("S1", "Internal usage of models a month is over 4 million."),
             ("S2", "How many people do you have?"), ("S1", "We have close to 400 people."),
             ("S1", "The company AppLovin is worth over 200 billion dollars."), ("S1", "We are going to be over 100 billion.")]
    t = 0.0
    for spk, text in lines:
        for tok in text.split():
            words.append({"start": t, "end": t + 0.3, "word": tok, "speaker": spk})
            t += 0.4
        t += 0.5
    return E.sentences(words)


def good_answer(**over):
    a = {"payoff_sentence": 1, "context_sentence": 0, "self_contained": False, "headline": "$4M+ a month on models, 400 people",
         "headline_basis": [1, 3], "emphasis_words": ["4 million", "400"], "reason": "A specific spend figure answers a direct question.",
         "editorial_score": 7, "issues": []}
    a.update(over)
    return a


def test_prompt_numbers_lines_with_neutral_speaker_labels():
    system, user = EP.build_prompt(PACK, sents(), 0, 5, notes="Campaign: business podcast.")
    assert "[0] Speaker A: So how much do you spend" in user
    assert "[1] Speaker B: Internal usage" in user
    assert "S1" not in user and "S2" not in user
    assert "never predict views" in system.lower() or "not a prediction" in system.lower()


def test_valid_answer_passes():
    assert EP.validate(good_answer(), sents(), 0, 5, ALIASES) == []


def test_ungrounded_headline_number_is_rejected():
    probs = EP.validate(good_answer(headline="$40M a month on models"), sents(), 0, 5, ALIASES)
    assert any("headline" in p for p in probs)


def test_rationale_with_wrong_attribution_is_rejected():
    probs = EP.reason_problems(good_answer(payoff_sentence=4, headline_basis=[4], headline="AppLovin is worth over $200B",
                                           reason="Higgsfield is worth $200B, a bold number."), sents(), 0, 5, ALIASES)
    assert any("reason" in p and "Higgsfield" in p for p in probs)


def test_indices_outside_the_window_or_out_of_order_are_rejected():
    assert EP.validate(good_answer(payoff_sentence=9), sents(), 0, 5, ALIASES)
    assert EP.validate(good_answer(context_sentence=3, payoff_sentence=1), sents(), 0, 5, ALIASES)


def test_run_pass_retries_once_with_the_problems_then_accepts():
    calls = []

    def fake(system, user, schema):
        calls.append(user)
        return json.dumps(good_answer(headline="$40M a month") if len(calls) == 1 else good_answer())
    out = EP.run_pass(fake, PACK, sents(), 0, 5, ALIASES, notes="")
    assert out["ok"] and len(calls) == 2
    assert "not stated in the source" in calls[1]
    assert out["answer"]["headline"].startswith("$4M+")


def test_run_pass_reports_failure_after_retries():
    out = EP.run_pass(lambda s, u, sc: json.dumps(good_answer(headline="$40M a month")), PACK, sents(), 0, 5, ALIASES,
                      notes="", retries=1)
    assert not out["ok"] and out["problems"]


def test_emphasis_words_that_are_not_verbatim_are_dropped_not_fatal():
    out = EP.run_pass(lambda s, u, sc: json.dumps(good_answer(emphasis_words=["4 million", "+300%"])), PACK, sents(), 0, 5,
                      ALIASES, notes="", retries=0)
    assert out["ok"]
    assert out["answer"]["emphasis_words"] == ["4 million"]
    assert out["dropped_emphasis"] == ["+300%"]


def test_payoff_must_lie_in_the_selected_moment():
    probs = EP.validate(good_answer(payoff_sentence=4, headline="AppLovin is worth over $200B", headline_basis=[4],
                                    context_sentence=4), sents(), 0, 5, ALIASES, payoff_range=(0, 3))
    assert any("payoff_sentence" in p for p in probs)


def test_headline_that_ties_a_figure_to_the_wrong_company_is_rejected():
    probs = EP.validate(good_answer(payoff_sentence=4, context_sentence=4, headline_basis=[4, 5],
                                    headline="AppLovin worth over 200B, aiming for 100B"), sents(), 0, 5, ALIASES)
    assert any(p.startswith("headline") and "AppLovin" in p for p in probs)


def test_a_misattributing_reason_is_recorded_and_hidden_not_fatal():
    out = EP.run_pass(lambda s, u, sc: json.dumps(good_answer(payoff_sentence=4, context_sentence=4, headline_basis=[4],
                                                              headline="AppLovin is worth over $200B",
                                                              reason="Higgsfield is worth $200B.")),
                      PACK, sents(), 0, 5, ALIASES, notes="", retries=0)
    assert out["ok"]
    assert out["reason_rejected"] and "Higgsfield" in out["reason_rejected"][0]
    assert out["answer"]["reason"] == ""


def test_a_headline_too_long_for_two_lines_is_rejected():
    probs = EP.validate(good_answer(headline="Most social media content will be AI generated"), sents(), 0, 5, ALIASES,
                        max_line_chars=22)
    assert any("two lines" in p for p in probs)
    assert EP.validate(good_answer(headline="$4M+ a month on models"), sents(), 0, 5, ALIASES, max_line_chars=22) == []


def test_profanity_in_a_headline_is_rejected():
    probs = EP.validate(good_answer(headline="Over 4 million, no bullshit"), sents(), 0, 5, ALIASES)
    assert any("brand-safe" in p for p in probs)
