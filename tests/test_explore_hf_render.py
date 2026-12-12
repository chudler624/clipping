"""Caption-token helpers of the exploratory Higgsfield render script (merge split tokens, glossary fixes)."""
import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location("explore_hf_render", Path(__file__).resolve().parents[1] / "scripts" / "explore_hf_render.py")
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)


def w(t, a, b):
    return {"word": t, "start": a, "end": b}


def test_merge_split_number_hyphen_ampersand_percent_tokens():
    words = [w(" over", 0, 1), w(" $10", 1, 2), w(" ,000", 2, 3), w(" R", 3, 4), w(" &D", 4, 5),
             w(" 30", 5, 6), w(" -day", 6, 7), w(" 40", 7, 8), w(" %", 8, 9), w(" cases.", 9, 10)]
    out = M.merge_split_tokens(words)
    assert [x["word"].strip() for x in out] == ["over", "$10,000", "R&D", "30-day", "40%", "cases."]
    assert out[1]["start"] == 1 and out[1]["end"] == 3  # timing spans both tokens


def test_normal_words_are_untouched():
    words = [w(" a", 0, 1), w(" b", 1, 2)]
    assert M.merge_split_tokens(words) == words


def test_glossary_fix_keeps_sentence_punctuation():
    out = M.apply_fixes([w(" Apple", 0, 1), w(" Lavin.", 1, 2)], [{"match": ["Apple", "Lavin"], "replace": ["AppLovin"]}])
    assert [x["word"] for x in out] == ["AppLovin."]


def test_glossary_fix_does_not_double_punctuation():
    out = M.apply_fixes([w(" Hicksfield,", 0, 1)], [{"match": ["Hicksfield"], "replace": ["Higgsfield,"]}])
    assert out[0]["word"] == "Higgsfield,"
