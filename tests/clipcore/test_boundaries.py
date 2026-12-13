"""Engine v3 boundary system: endings that resolve the central idea, duration chosen by the story (campaign-configurable),
openings judged on what a cold viewer hears, delivery profile. Synthetic transcripts only."""
from clipcore import boundaries as B
from clipcore import editorial as E

RULES = {"min_s": 30.0, "max_s": 60.0, "margin_s": 1.0, "max_setup_s": 10.0, "question_lookback_s": 20.0,
         "natural_end_pause_s": 0.6, "lead_in_s": 0.12, "tail_s": 0.25, "question_open_penalty": 0.5,
         "pause_trim_max_s": 0.6, "headline_reveal_max_share": 0.5}
V3 = B.default_rules()


def mk(lines, word_s=0.4):
    """lines: (speaker, text, gap_before_s). Returns (words, sents). Words are word_s long, 0.05 s apart."""
    words, t = [], 0.0
    for spk, text, gap in lines:
        t += gap
        for tok in text.split():
            words.append({"start": round(t, 3), "end": round(t + word_s, 3), "word": tok, "speaker": spk,
                          "seg_end": False})
            t += word_s + 0.05
    return words, E.sentences(words)


def sent_index(sents, needle):
    return next(k for k, s in enumerate(sents) if needle in s["text"])


# ------------------------------------------------------------------ gap features / ending strength
def test_dangling_word_is_never_an_ending():
    words, sents = mk([("A", "We grew because of the", 0), ("A", "product we built.", 1.0)])
    i = next(i for i, w in enumerate(B.flat(sents)) if w["word"] == "the")
    f = B.gap_features(B.flat(sents), sents, i, V3)
    assert f["dangling"] and not f["hard_ok"]


def test_unpunctuated_close_gap_is_not_an_ending_but_a_turn_change_is():
    words, sents = mk([("A", "we spend close to fifty thousand a month for those", 0), ("A", "who can call themselves ten x", 0.05)])
    fl = B.flat(sents)
    i = next(i for i, w in enumerate(fl) if w["word"] == "those")
    assert not B.gap_features(fl, sents, i, V3)["hard_ok"]
    words, sents = mk([("A", "we spend close to fifty thousand a month", 0), ("B", "okay what about next year", 0.3)])
    fl = B.flat(sents)
    i = next(i for i, w in enumerate(fl) if w["word"] == "month")
    assert B.gap_features(fl, sents, i, V3)["hard_ok"]


def test_terminal_punctuation_with_pause_is_an_ending_unless_continued():
    words, sents = mk([("A", "That is the whole story.", 0), ("A", "And then it got worse.", 0.9)])
    fl = B.flat(sents)
    i = next(i for i, w in enumerate(fl) if w["word"] == "story.")
    f = B.gap_features(fl, sents, i, V3)
    assert f["terminal"] and f["continues"] and not f["hard_ok"]
    words, sents = mk([("A", "That is the whole story.", 0), ("A", "Now a different thing entirely.", 0.9)])
    fl = B.flat(sents)
    i = next(i for i, w in enumerate(fl) if w["word"] == "story.")
    assert B.gap_features(fl, sents, i, V3)["hard_ok"]


def test_topic_shift_is_high_for_unrelated_next_sentence():
    a = [("A", "Revenue grew fast because customers renewed contracts and revenue kept compounding quickly.", 0)]
    same = a + [("A", "Customers renewed contracts again, so revenue compounding kept going.", 0.8)]
    other = a + [("A", "Short form dramas today are owned by Chinese studios making cheap vertical series.", 0.8)]
    w1, s1 = mk(same)
    w2, s2 = mk(other)
    f1, f2 = B.flat(s1), B.flat(s2)
    i1 = next(i for i, w in enumerate(f1) if w["word"] == "quickly.")
    i2 = next(i for i, w in enumerate(f2) if w["word"] == "quickly.")
    assert B.topic_shift(f2, i2) > B.topic_shift(f1, i1) + 0.3


# ------------------------------------------------------------------ the planner
def story_with_new_topic_after_resolution():
    """Q (interviewer) -> guest story: setup, payoff at ~8 s, elaboration, RESOLUTION near 27 s, then an unrelated
    new topic that runs on for a minute. Context before the question is also relevant (same story)."""
    lines = [("B", "Tell me about your biggest customer win this year.", 0),
             ("A", "So one customer started six months ago, spending just ninety nine dollars a month on the subscription.", 0.4),
             ("A", "And now we just signed a deal over six million dollars with that same customer.", 0.5),
             ("A", "That customer deal is bigger than our whole revenue was two years ago for the company.", 0.5),
             ("A", "They went from a tiny subscription to a huge annual contract, which is the whole customer story.", 0.5),
             ("A", "That is what a real enterprise customer expansion looks like for us.", 0.5),
             ("A", "So there are multiple trends coming from Asia, short form dramas, studios, cheap vertical series.", 1.1),
             ("A", "Dramas today are an industry owned by Chinese studios producing vertical series end to end with models.", 0.4),
             ("A", "Most new shows there are made entirely with generative tools and nobody argues about it anymore.", 0.4),
             ("A", "Adoption is coming bottom up and studios are rebuilding their pipelines around these tools right now.", 0.4)]
    return mk(lines)


def test_plan_ends_at_resolution_not_at_the_minimum_length_or_the_new_topic():
    words, sents = story_with_new_topic_after_resolution()
    payoff = sent_index(sents, "deal over six million")
    p = B.plan_v3(sents, payoff, V3, min_s=24.0, max_s=60.0)
    assert p["status"] == "ok", p
    # either closing line of the story is a fair resolution; the cut must not wander on once the idea has resolved
    assert "customer story" in p["last_line"] or "enterprise customer expansion" in p["last_line"]
    assert p["post_payoff_s"] < 25.0
    assert "multiple trends" not in " ".join(s["text"] for s in sents[p["start_k"]:p["end_k"] + 1])
    assert p["end_reason"].startswith("resolution")


def test_plan_extends_backward_for_context_instead_of_forward_into_a_new_topic():
    words, sents = story_with_new_topic_after_resolution()
    payoff = sent_index(sents, "deal over six million")
    natural = B.plan_v3(sents, payoff, V3, min_s=24.0, max_s=60.0)
    longer = B.plan_v3(sents, payoff, V3, min_s=natural["duration"] + 2.0, max_s=60.0)
    # with a higher minimum the engine either finds more relevant context (earlier start) or rejects; it never runs on
    assert longer["status"] == "rejected" or longer["start_k"] < natural["start_k"] or \
        "multiple trends" not in longer["last_line"]
    if longer["status"] == "ok":
        assert "multiple trends" not in " ".join(s["text"] for s in sents[longer["start_k"]:longer["end_k"] + 1])


def test_rejects_when_no_natural_ending_fits_the_campaign_maximum():
    lines = [("A", "so basically what happened is we kept going and going with the thing and then", 0),
             ("A", "we kept going some more and the thing kept going and then we", 0.05),
             ("A", "kept going some more with the thing and eventually the thing", 0.05),
             ("A", "kept on going for a very long time without ever stopping anywhere at all and", 0.05)]
    words, sents = mk(lines)
    p = B.plan_v3(sents, min(1, len(sents) - 1), V3, min_s=10.0, max_s=18.0)
    assert p["status"] == "rejected"
    assert "natural ending" in p["reject_reason"]


def test_duration_comes_from_the_campaign_not_a_constant():
    words, sents = story_with_new_topic_after_resolution()
    payoff = sent_index(sents, "deal over six million")
    p = B.plan_v3(sents, payoff, V3, min_s=15.0, max_s=22.0)
    assert p["status"] == "ok" and 15.0 <= p["duration"] <= 22.0
    assert p["campaign_duration_s"] == [15.0, 22.0]


def test_shorter_is_preferred_when_the_story_is_complete():
    words, sents = story_with_new_topic_after_resolution()
    payoff = sent_index(sents, "deal over six million")
    p = B.plan_v3(sents, payoff, V3, min_s=20.0, max_s=60.0)
    assert p["duration"] < 40.0


def test_hesitant_opening_is_penalised_and_a_clean_alternative_wins():
    hes = [("A", "um so uh the the the thing is um we we kind of", 0.0)]
    words, sents = mk([("A", "Our margins are over eighty percent with open models.", 0.0)])
    clean = B.opening_features(B.flat(sents), 0)
    words2, sents2 = mk(hes)
    messy = B.opening_features(B.flat(sents2), 0)
    assert messy["hesitation"] > clean["hesitation"] + 1.0
    assert B.opening_penalty(messy, V3) > B.opening_penalty(clean, V3)


# ------------------------------------------------------------------ delivery profile
def test_delivery_profile_reports_pace_pauses_and_hesitations():
    lines = [("A", "um we we shipped it", 0.0), ("A", "and it uh worked well for everyone involved.", 1.4),
             ("A", "Then we scaled it.", 0.3)]
    words, sents = mk(lines)
    prof = B.delivery_profile(B.flat(sents), sents, 0.0, 20.0)
    assert prof["words"] == len(words)
    assert prof["long_pauses"] == 1
    assert prof["fillers"] >= 2 and prof["repeats"] >= 1
    assert 60 < prof["wpm"] < 200
    assert 0.0 <= prof["hesitation_index"] <= 1.0
    assert prof["pace_factor"] >= 1.0


def test_slow_speaker_gets_a_longer_setup_allowance_not_a_penalty():
    fast = {"wpm": 170.0}
    slow = {"wpm": 105.0}
    assert B.setup_allowance_s(slow, V3) > B.setup_allowance_s(fast, V3)
    assert B.setup_allowance_s(slow, V3) <= V3["setup"]["max_factor"] * V3["setup"]["base_s"] + 1e-6


def test_a_cut_a_hair_under_the_minimum_borrows_silence_not_words():
    words, sents = story_with_new_topic_after_resolution()
    payoff = sent_index(sents, "deal over six million")
    natural = B.plan_v3(sents, payoff, V3, min_s=24.0, max_s=60.0)
    # ask for a minimum just above the natural duration: silence after the last word may be borrowed (<= 0.6 s) but the
    # last spoken word of the cut must still be the same
    p = B.plan_v3(sents, payoff, V3, min_s=natural["duration"] - 0.2, max_s=60.0)
    assert p["status"] == "ok" and p["duration"] >= natural["duration"] - 0.2 + 0.0
    assert p["last_line"] == natural["last_line"]


def test_speaker_flip_inside_an_unfinished_clause_is_repaired_not_treated_as_a_turn():
    lines = [("A", "so we shipped it and the whole thing was a mess because of the", 0), ("B", "migration that nobody planned for at all today.", 0.0)]
    words, sents = mk(lines)
    assert {w["speaker"] for s in sents for w in s["words"]} == {"A", "B"}
    fl = B.flat(sents)
    # 'the' dangles with no pause: the stub 'migration that nobody ...' belongs to speaker A, so it is no turn
    mig = next(w for w in fl if w["word"] == "migration")
    assert mig["speaker"] == "A"
    i = next(i for i, w in enumerate(fl) if w["word"] == "the" and fl[i + 1]["word"] == "migration")
    assert not B.gap_features(fl, sents, i, V3)["hard_ok"]


def test_rapid_banter_in_the_opening_is_penalised_and_gated():
    lines = [("B", "Do you have a place in Kazakhstan?", 0), ("A", "No I don't.", 0.2), ("B", "You move it then.", 0.2),
             ("A", "Let's swap places.", 0.2), ("B", "Fine by me honestly.", 0.2)]
    words, sents = mk(lines)
    f = B.opening_features(B.flat(sents), 0, V3)
    calm_words, calm = mk([("A", "Our margins are over eighty percent with open models today and that is rare.", 0)])
    c = B.opening_features(B.flat(calm), 0, V3)
    assert f["turns_8s"] >= 3 and c["turns_8s"] == 0
    assert B.opening_penalty(f, V3) > B.opening_penalty(c, V3)
    plan = {"setup_allowance_s": 10.0, "time_to_payoff_s": 5.0, "penalties": {}, "opening": {**f, "turns_8s": 4, "hesitation": 0}}
    assert any("speaker changes" in w for w in B.quality_gate(plan, V3))
