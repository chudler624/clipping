from clipcore.locate import flatten_words, locate, moment_from_snippet


def words_from(text, start=0.0, dur=0.5):
    out, t = [], start
    for w in text.split():
        out.append({"word": w, "start": round(t, 2), "end": round(t + dur * 0.8, 2)})
        t += dur
    return out


SRC = words_from("welcome back to the show today we talk about startups and why most of them fail "
                 "the reason is not money it is focus nobody tells founders this but focus beats funding every "
                 "single time thanks for listening and see you next week")


def test_exact_snippet_found():
    s, e = locate("nobody tells founders this", SRC)
    i = [w["word"] for w in SRC].index("nobody")
    assert s == SRC[i]["start"] and e == SRC[i + 3]["end"]


def test_snippet_with_asr_differences_found():
    s, e = locate("nobody tell founders this but focus beets funding", SRC)   # two words differ
    i = [w["word"] for w in SRC].index("nobody")
    assert s == SRC[i]["start"]


def test_unrelated_snippet_returns_none():
    assert locate("quantum chromodynamics of hadron colliders", SRC) is None


def test_returns_earliest_of_equal_matches():
    src = words_from("alpha beta gamma delta " * 3)
    s, _ = locate("alpha beta gamma delta", src)
    assert s == 0.0


def test_punctuation_and_case_are_ignored():
    src = words_from("So, Nobody tells Founders THIS. But focus wins.")
    assert locate("nobody tells founders this", src) is not None


def test_moment_extends_to_first_sentence_end_after_min_length():
    src = []
    t = 0.0
    for i in range(80):                                  # a long run of words, a sentence end every 8 words
        src.append({"word": f"w{i}" + ("." if i % 8 == 7 else ""), "start": t, "end": t + 0.4})
        t += 0.5
    m = moment_from_snippet("w3 w4 w5 w6", src, min_s=10, max_s=20)
    assert m is not None
    s, e = m
    assert s == src[3]["start"] and 10 <= e - s <= 20
    assert any(w["end"] == e and w["word"].endswith(".") for w in src)


def test_moment_is_capped_at_max_length_when_no_sentence_end():
    src = [{"word": f"w{i}", "start": i * 0.5, "end": i * 0.5 + 0.4} for i in range(200)]
    s, e = moment_from_snippet("w10 w11 w12", src, min_s=10, max_s=20)
    assert e - s <= 20 and e - s > 15


def test_flatten_words_reads_clipsmith_transcript_shape():
    tr = {"segments": [{"start": 0, "end": 1, "text": "a b", "words": [{"start": 0, "end": 0.4, "word": "a", "p": 1},
                                                                      {"start": 0.5, "end": 0.9, "word": "b", "p": 1}]}]}
    assert [w["word"] for w in flatten_words(tr)] == ["a", "b"]


# ---- review fix #6: external arms follow the same mechanics as pool arms ---------------------------------------------
def test_external_moments_drop_clashes_respect_limits_and_report_shortfall():
    from clipcore.locate import build_external_moments
    src = []
    t = 0.0
    for i in range(400):
        src.append({"word": f"w{i}" + ("." if i % 10 == 9 else ""), "start": t, "end": t + 0.4})
        t += 0.5
    snippets = ["w20 w21 w22", "w25 w26 w27", "w120 w121 w122", "nothing like this at all"]   # 2nd clashes with 1st
    out = build_external_moments(snippets, src, min_s=20, max_s=60, k=3)
    assert len(out["moments"]) == 2 and out["dropped_clash"] == ["w25 w26 w27"]
    assert out["missed"] == ["nothing like this at all"] and out["shortfall"] == 1
    assert all(20 <= m["end"] - m["start"] <= 60 for m in out["moments"])
