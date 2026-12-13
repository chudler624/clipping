"""Editorial rules: sentence structure, payoff-anchored cut planning, opening/ending penalties, grounding."""
import pytest

from clipcore import editorial as E

RULES = {"min_s": 30.0, "max_s": 60.0, "margin_s": 1.0, "max_setup_s": 12.0, "question_lookback_s": 20.0,
         "natural_end_pause_s": 0.6, "lead_in_s": 0.12, "tail_s": 0.25}


def W(spec):
    """spec: [(speaker, text, start, seconds_per_word, gap_after)] -> words with speakers."""
    out = []
    for spk, text, t, spw, *_ in spec:
        for tok in text.split():
            out.append({"start": round(t, 3), "end": round(t + spw * 0.8, 3), "word": tok, "speaker": spk})
            t += spw
    return out


def convo():
    """An interview: a long setup by the guest, the host's question, the guest's number, a follow-up."""
    return W([
        ("G", "What I am constantly seeing is that there are many different models in use.", 0.0, 0.4),
        ("G", "Some of them are really good at computer use but they are expensive.", 6.0, 0.4),
        ("G", "And we were chatting about that before the show started today.", 12.0, 0.4),
        ("G", "On average a person on the team spends over $10,000 a month on models.", 17.0, 0.4),
        ("G", "And remember we are split across the United States and Asia.", 23.0, 0.4),
        ("H", "So how much do you spend on models per month?", 28.0, 0.4),
        ("G", "So internal usage of models a month is over 4 million.", 32.0, 0.4),
        ("H", "How many people do you have?", 37.0, 0.4),
        ("G", "We have close to 400 people.", 39.5, 0.4),
        ("G", "Most of them are engineers and researchers who use these tools every single day.", 42.0, 0.4),
        ("G", "That is why the spend is so high for a company of our size.", 48.0, 0.4),
        ("G", "It is the cost of moving fast and we think it pays back many times over.", 53.0, 0.4),
        ("G", "Everyone gets the best model for the job and nobody waits.", 60.0, 0.4),
        ("H", "Do moats still exist in AI?", 65.5, 0.4),
        ("G", "I think distribution is the moat now more than the model itself honestly.", 68.0, 0.4),
    ])


# ------------------------------------------------------------------ structure
def test_norm_keeps_money_and_percent_and_drops_punctuation():
    assert E.norm("$10,000.") == "$10000"
    assert E.norm("80%,") == "80%"
    assert E.norm("Revenue-wise") == "revenuewise"


def test_sentences_split_on_terminal_punctuation_and_speaker_change():
    s = E.sentences(convo())
    assert len(s) == 15
    assert s[5]["speaker"] == "H" and s[5]["question"] is True
    assert s[6]["text"].startswith("So internal usage")


def test_zero_length_words_are_kept():
    words = [{"start": 1.0, "end": 1.3, "word": "That."}, {"start": 1.5, "end": 1.5, "word": "It's"},
             {"start": 1.5, "end": 1.7, "word": "fine."}]
    s = E.sentences(words)
    assert s[1]["text"] == "It's fine."


# ------------------------------------------------------------------ planning around the payoff
def test_payoff_late_in_a_long_setup_is_re_anchored_on_its_question():
    s = E.sentences(convo())
    p = E.payoff_index(s, 0, 9, hint="internal usage of models a month is over 4 million")
    assert p == 6
    plan = E.plan_cut(s, p, RULES)
    assert plan["first_line"].startswith("So how much do you spend")
    assert plan["time_to_payoff_s"] <= 5.0
    assert 30.0 <= plan["end"] - plan["start"] <= 60.0
    assert "question" in plan["start_reason"]
    assert plan["last_line"].endswith(".") and "mid_thought_end" not in plan["penalties"]


def test_the_old_window_scores_worse_than_the_planned_cut():
    s = E.sentences(convo())
    old = E.evaluate_cut(s, 0.0, 41.5, payoff_k=6, rules=RULES)
    new = E.plan_cut(s, 6, RULES)
    assert old["time_to_payoff_s"] > 30
    assert "long_setup" in old["penalties"]
    assert new["penalty_total"] < old["penalty_total"]


def test_opening_on_a_reply_to_a_missing_question_is_penalised():
    s = E.sentences(convo())
    ev = E.evaluate_cut(s, s[6]["start"], s[12]["end"], payoff_k=6, rules=RULES)
    assert "reply_to_missing_question" in ev["penalties"]


def test_ending_mid_thought_is_penalised():
    words = W([("G", "We grew fast and", 0.0, 0.4), ("G", "then we slowed down a lot.", 1.8, 0.4)])
    s = E.sentences(words)
    ev = E.evaluate_cut(s, 0.0, 1.7, payoff_k=0, rules={**RULES, "min_s": 0.5})
    assert "mid_thought_end" in ev["penalties"]


def test_cut_never_crosses_into_the_next_question_once_long_enough():
    s = E.sentences(convo())
    plan = E.plan_cut(s, 6, RULES)
    assert plan["end"] < s[13]["start"]  # "Do moats still exist" is a new topic


def test_payoff_index_falls_back_to_the_most_specific_sentence():
    s = E.sentences(convo())
    assert E.payoff_index(s, 0, 9) in (3, 6, 8)


# ------------------------------------------------------------------ grounding
@pytest.mark.parametrize("text,expected", [
    ("$4M+ a month", [("money", 4e6)]),
    ("over 4 million", [("plain", 4e6)]),
    ("$1B annualized revenue in 18 months", [("money", 1e9), ("plain", 18)]),
    ("80% margins", [("percent", 80)]),
    ("20 to 30 percent", [("plain", 20), ("percent", 30)]),
    ("$10 ,000 a month", [("money", 10000)]),
    ("a billion in revenue", [("plain", 1e9)]),
    ("close to four hundred people", [("plain", 400)]),
])
def test_number_parsing(text, expected):
    assert E.numbers(text) == expected


def test_headline_numbers_must_appear_in_the_source():
    src = "So internal usage of models a month is over 4 million. We have close to 400 people."
    assert E.ground("$4M+ a month on AI models, 400 people", src) == []
    probs = E.ground("$40M a month on models", src)
    assert probs and "40" in probs[0]


def test_names_must_appear_in_the_source_with_aliases():
    aliases = {"Higgsfield": ["Hicksfield"]}
    src = "On average at Hicksfield a person spends $10,000 a month."
    assert E.ground("Higgsfield staff spend $10K a month", src, aliases) == []
    assert E.ground("OpenAI staff spend $10K a month", src, aliases)


def test_rationale_that_attributes_a_number_to_the_wrong_company_is_caught():
    window = ["I wanted to drop one number, obviously AppLovin.", "The company is worth over 200 billion dollars, it's insane.",
              "We're gonna be over 100 billion."]
    aliases = {"Higgsfield": ["Hicksfield"], "AppLovin": ["App Lovin"]}
    probs = E.pair_check("Alex claims Higgsfield is worth $200B, a bold number", window, aliases)
    assert probs and "Higgsfield" in probs[0]
    assert E.pair_check("AppLovin is worth over $200B", window, aliases) == []


def test_a_self_contained_payoff_opens_the_clip_like_the_reference_edits():
    words = W([
        ("H", "Tell me about the hiring market right now for engineers.", 0.0, 0.4),
        ("G", "It is hard to say because things change every quarter for us.", 5.0, 0.4),
        ("G", "I just caught a guy who spent over 30K in a week on one model.", 11.0, 0.4),
        ("G", "He was frustrated with the asset workflow and auto editing is still not good in production.", 17.0, 0.4),
        ("G", "So we gave him a budget and a better tool and he shipped the feature in two days.", 24.0, 0.4),
        ("G", "That is the kind of speed we want everywhere in the company now.", 31.0, 0.4),
        ("G", "Every team should feel like it can buy the best model for the job without asking.", 36.5, 0.4),
        ("H", "What about the cost side?", 44.0, 0.4),
    ])
    s = E.sentences(words)
    plan = E.plan_cut(s, 2, RULES)
    assert plan["first_line"].startswith("I just caught a guy")
    assert plan["time_to_payoff_s"] < 1.0
    assert 30.0 <= plan["duration"] <= 60.0


def test_unpunctuated_run_on_is_split_at_segment_ends_and_pauses():
    words = []
    t = 0.0
    for seg in ["we are growing very fast this year", "and the team is hiring in every office", "so it is a big year"]:
        toks = seg.split()
        for k, tok in enumerate(toks):
            words.append({"start": t, "end": t + 0.3, "word": tok, "seg_end": k == len(toks) - 1})
            t += 0.35
        t += 0.6
    s = E.sentences(words, run_on_words=6)
    assert [x["text"] for x in s] == ["we are growing very fast this year", "and the team is hiring in every office",
                                      "so it is a big year"]
    assert all(x["complete"] for x in s)


def test_a_cut_does_not_end_on_the_interviewer_starting_the_next_topic():
    words = W([
        ("G", "We crossed one billion in revenue this week and it took eighteen months.", 0.0, 0.4),
        ("G", "For comparison the fastest company before us took twenty four months to do it.", 6.0, 0.4),
        ("G", "So we are probably the fastest growing company in this space right now.", 12.5, 0.4),
        ("G", "And the team is still small which makes it even more surprising to people.", 18.5, 0.4),
        ("G", "We did not raise much money either which is unusual for our category today.", 25.0, 0.4),
        ("H", "Like it is a controversial topic.", 31.5, 0.4),
        ("H", "How do you calculate annualized revenue?", 34.0, 0.4),
    ])
    s = E.sentences(words)
    plan = E.plan_cut(s, 0, RULES)
    assert plan["last_line"].startswith("We did not raise")


def test_the_opening_never_starts_after_the_context_line_and_headline_timing_is_reported():
    words = W([
        ("G", "I wanted to drop one more number for you, obviously AppLovin.", 0.0, 0.4),
        ("G", "The company is worth over 200 billion dollars, it's insane.", 5.0, 0.4),
        ("G", "So look, as we think long term these multiples do not matter that much.", 10.0, 0.4),
        ("G", "We know we are building for the long term and we will be over 100 billion.", 16.0, 0.4),
        ("G", "Most people never get the opportunity to go after the biggest industry in the world.", 22.5, 0.4),
        ("G", "And that is exactly what we are doing with this company today, every day.", 29.5, 0.4),
        ("H", "How do you think about hiring for that?", 35.5, 0.4),
    ])
    s = E.sentences(words)
    plan = E.plan_cut(s, 1, RULES, latest_start_k=0)
    assert plan["first_line"].startswith("I wanted to drop")
    t = E.headline_reveal(s, plan, "AppLovin is worth over $200B")
    assert t is not None and t < 8.0


def test_plus_prefixed_figures_are_parsed_so_they_get_checked():
    assert E.numbers("Open models +80% margin") == [("percent", 80)]
    assert E.numbers("~30% churn") == [("percent", 30)]
    assert E.ground("Company worth +500B", "The company is worth over 200 billion dollars.")


def test_a_diarizer_flip_mid_question_does_not_split_the_question():
    words = [{"start": 0.0, "end": 0.3, "word": "So", "speaker": "H"}, {"start": 0.4, "end": 0.7, "word": "how", "speaker": "H"},
             {"start": 0.8, "end": 1.1, "word": "much", "speaker": "H"}, {"start": 1.2, "end": 1.5, "word": "per", "speaker": "H"},
             {"start": 1.6, "end": 1.9, "word": "month?", "speaker": "G"}, {"start": 2.2, "end": 2.5, "word": "Over", "speaker": "G"},
             {"start": 2.6, "end": 2.9, "word": "four", "speaker": "G"}, {"start": 3.0, "end": 3.3, "word": "million.", "speaker": "G"}]
    s = E.sentences(words)
    assert [x["text"] for x in s] == ["So how much per month?", "Over four million."]
    assert s[0]["speaker"] == "H" and s[0]["question"]


def test_run_on_is_not_force_split_just_before_its_own_punctuation():
    words = [{"start": i * 0.4, "end": i * 0.4 + 0.3, "word": w, "seg_end": i == 6} for i, w in
             enumerate("so how much do you spend on models per month?".split())]
    s = E.sentences(words, run_on_words=5)
    assert s[-1]["text"].endswith("per month?") and len(s[-1]["text"].split()) >= 3


def test_fragment_opening_is_penalised():
    words = W([("G", "Month?", 0.0, 0.4), ("G", "So internal usage of models a month is over four million dollars.", 0.8, 0.4)])
    s = E.sentences(words)
    ev = E.evaluate_cut(s, 0.0, s[1]["end"], payoff_k=1, rules={**RULES, "min_s": 1})
    assert "fragment_opening" in ev["penalties"]


def test_glossary_rewrites_asr_spellings_of_brand_names_and_keeps_timing():
    words = [{"start": 0.0, "end": 0.3, "word": "obviously"}, {"start": 0.4, "end": 0.6, "word": "Apple"},
             {"start": 0.6, "end": 0.9, "word": "Lavin."}, {"start": 1.0, "end": 1.4, "word": "Hicksfield's"}]
    out = E.apply_glossary(words, {"AppLovin": ["Apple Lavin", "App Lovin"], "Higgsfield": ["Hicksfield"]})
    assert [w["word"] for w in out] == ["obviously", "AppLovin.", "Higgsfield's"]
    assert out[1]["start"] == 0.4 and out[1]["end"] == 0.9


def test_a_context_line_beyond_the_lookback_is_ignored_and_flagged():
    s = E.sentences(convo())
    plan = E.plan_cut(s, 8, RULES, latest_start_k=0)    # "We have close to 400 people" with context 39 s earlier
    assert s[8]["start"] - plan["start"] <= RULES["question_lookback_s"] + RULES["lead_in_s"]
    assert plan.get("context_ignored") is True
    assert plan["duration"] <= RULES["max_s"]


def test_a_first_person_figure_belongs_to_the_speakers_company_not_a_named_third_party():
    window = ["And second aspiration is obviously AppLovin.", "The company is worth over 200 billion dollars, it's insane.",
              "As we think long term we're gonna be over 100 billion."]
    aliases = {"Higgsfield": ["Hicksfield"], "AppLovin": ["Apple Lavin"]}
    assert E.pair_check("AppLovin is worth over $200B", window, aliases, self_names=["Higgsfield"]) == []
    assert E.pair_check("AppLovin is aiming for 100B", window, aliases, self_names=["Higgsfield"])
    assert E.pair_check("Higgsfield aims for 100B", window, aliases, self_names=["Higgsfield"]) == []


def test_an_unpunctuated_stretch_ending_on_who_is_not_a_complete_thought():
    words = []
    t = 0.0
    for seg in ["so i asked the team to double check it", "and it is at least four people on the team who"]:
        toks = seg.split()
        for k, tok in enumerate(toks):
            words.append({"start": t, "end": t + 0.3, "word": tok, "seg_end": k == len(toks) - 1})
            t += 0.35
        t += 0.8
    s = E.sentences(words, run_on_words=6)
    assert s[0]["complete"] is True
    assert s[1]["complete"] is False


def test_the_clip_ends_on_the_main_speaker_even_when_the_payoff_is_a_reaction():
    words = W([
        ("G", "One customer started on the ninety nine dollar plan and kept growing every single month.", 0.0, 0.4),
        ("G", "Now they pay us six million dollars a year for the same product, just at scale.", 6.5, 0.4),
        ("H", "I cannot believe that is six million a year from ninety nine dollars.", 13.0, 0.4),
        ("G", "It is real and it shows how sticky the product becomes once a team depends on it.", 19.0, 0.4),
        ("G", "Retention after the first month is what we watch more than anything else now.", 25.5, 0.4),
        ("H", "Can I ask about churn then, you mentioned churn earlier.", 31.5, 0.4),
        ("G", "Yes churn in month one is high but then it flattens.", 36.0, 0.4),
    ])
    s = E.sentences(words)
    plan = E.plan_cut(s, 2, RULES, end_speaker="G")
    assert s[plan["end_k"]]["speaker"] == "G"
    assert not plan["last_line"].startswith("Can I ask")
    payoff_speaker_plan = E.plan_cut(s, 2, RULES)      # old default: end on the payoff's (reacting) speaker
    assert s[payoff_speaker_plan["end_k"]]["speaker"] == "H"


def test_choose_non_overlapping_keeps_a_gap_and_ranks_first():
    d = lambda cid, a, b, sc: {"candidate_id": cid, "status": "ok", "rank_score": sc, "plan": {"start": a, "end": b}}
    picks = E.choose_non_overlapping([d(5, 4460.0, 4493.86, 6.06), d(12, 4493.93, 4531.9, 6.22), d(11, 4272, 4305, 8.2),
                                      {"candidate_id": 9, "status": "dropped"}], n=5, min_gap=1.0)
    assert [p["candidate_id"] for p in picks] == [11, 12]


# ------------------------------------------------------------------ plan from an external decision-maker's bounds
def test_plan_from_bounds_uses_given_sentences_and_reports_the_same_fields_as_plan_cut():
    s = E.sentences(convo())
    plan = E.plan_from_bounds(s, start_k=6, end_k=11, payoff_k=6, rules=RULES, start_reason="model chose it",
                              end_reason="model chose it")
    assert (plan["start_k"], plan["end_k"], plan["payoff_k"]) == (6, 11, 6)
    assert plan["first_line"].startswith("So internal usage")
    assert plan["start_reason"] == "model chose it" and plan["end_reason"] == "model chose it"
    for key in ("start", "end", "duration", "time_to_payoff_s", "payoff_reveal_s", "penalties", "score"):
        assert key in plan
    # lead-in applied as plan_cut applies it, never reaching back into the previous sentence
    assert s[5]["end"] < plan["start"] <= s[6]["start"]
    assert plan["start"] == pytest.approx(max(s[6]["start"] - 0.12, s[5]["end"] + 0.02), abs=0.01)


def test_plan_from_bounds_flags_reply_to_missing_question_and_does_not_silently_fix_it():
    s = E.sentences(convo())
    plan = E.plan_from_bounds(s, start_k=6, end_k=11, payoff_k=6, rules=RULES)
    assert "reply_to_missing_question" in plan["penalties"]   # opens on the answer to the host's question
    assert plan["start_k"] == 6                               # the bounds are the caller's decision


def test_plan_from_bounds_flags_too_long_and_payoff_outside():
    s = E.sentences(convo())
    plan = E.plan_from_bounds(s, start_k=0, end_k=14, payoff_k=14, rules=RULES)
    assert "too_long" in plan["penalties"]
    bad = E.plan_from_bounds(s, start_k=2, end_k=4, payoff_k=9, rules=RULES)
    assert "payoff_outside_cut" in bad["penalties"]


def test_plan_from_bounds_rejects_reversed_or_out_of_range_indices():
    s = E.sentences(convo())
    with pytest.raises(ValueError):
        E.plan_from_bounds(s, start_k=8, end_k=3, payoff_k=5, rules=RULES)
    with pytest.raises(ValueError):
        E.plan_from_bounds(s, start_k=0, end_k=99, payoff_k=5, rules=RULES)


# ------------------------------------------------------------------ snapping human-curated timestamps to sentences
def test_snap_to_sentences_moves_rounded_timestamps_to_sentence_edges():
    s = E.sentences(convo())
    k0, k1 = E.snap_to_sentences(s, 31.0, 62.5, RULES)   # curated "0:31 - 1:02": host question ends ~31.9, guest starts 32.0
    assert s[k0]["text"].startswith("So internal usage")
    assert s[k1]["end"] == pytest.approx(62.5, abs=3.5)
    assert k1 >= k0


def test_snap_to_sentences_never_exceeds_the_campaign_maximum():
    s = E.sentences(convo())
    k0, k1 = E.snap_to_sentences(s, 0.0, 75.0, RULES)
    assert s[k1]["end"] - s[k0]["start"] <= RULES["max_s"] - RULES["margin_s"] + 1e-6


def test_snap_keeps_the_curators_end_when_asr_sentences_are_unpunctuated_run_ons():
    """Regression (arm C, moment 2): an unpunctuated sentence at the curator's end used to shrink the clip to 18 s, which the
    renderer then silently extended to 58 s. The curator's end must hold; only the length limit may move it."""
    words = W([("G", "what actually started to happen is the team started to do vibe coding", 0.0, 0.4),
               ("G", "I just caught a guy who spent over thirty thousand in a week on one model yeah yeah", 12.0, 0.4),
               ("H", "many people spend over ten thousand in a week do you mind yeah my finance team will probably say", 30.0, 0.4)])
    s = E.sentences(words)
    s[2]["complete"] = False            # the curator's last sentence is an unpunctuated ASR run-on
    k0, k1 = E.snap_to_sentences(s, 0.0, 52.0, RULES)
    assert (k0, k1) == (0, 2)


def test_merge_split_tokens_joins_an_unpunctuated_thousand_split_across_tokens():
    ws = [{"word": "learned", "start": 0.0, "end": 0.3}, {"word": "30", "start": 0.3, "end": 0.5, "speaker": "S1"},
          {"word": "000", "start": 0.5, "end": 0.8, "speaker": "S2"}, {"word": "in", "start": 0.9, "end": 1.0}]
    out = E.merge_split_tokens(ws)
    assert [w["word"] for w in out] == ["learned", "30,000", "in"]
    assert out[1]["speaker"] == "S1" and out[1]["end"] == 0.8
    # a "000" after a long gap, or after a word, is left alone
    ws2 = [{"word": "30", "start": 0.0, "end": 0.2}, {"word": "000", "start": 2.0, "end": 2.2}]
    assert [w["word"] for w in E.merge_split_tokens(ws2)] == ["30", "000"]


def test_glossary_fixes_agentic_and_keeps_sentence_initial_capital():
    al = {"agentic": ["Igentic"]}
    ws = [{"word": "create", "start": 0, "end": .3}, {"word": "those", "start": .3, "end": .6},
          {"word": "Igentic", "start": .6, "end": 1.0}, {"word": "workflows.", "start": 1.0, "end": 1.4},
          {"word": "Igentic", "start": 2.0, "end": 2.4}, {"word": "tools", "start": 2.4, "end": 2.8}]
    out = [w["word"] for w in E.apply_glossary(ws, al)]
    assert out == ["create", "those", "agentic", "workflows.", "Agentic", "tools"]
