import json
from pathlib import Path

from clipcore import boundary_pass as BP

PACK = Path(__file__).resolve().parents[2] / "skills" / "clip-boundaries"


def opt(start_k, end_k, score, dur=35.0):
    return {"start_k": start_k, "end_k": end_k, "score": score, "duration": dur, "time_to_payoff_s": 8.0,
            "last_line": f"line {end_k}", "first_line": f"line {start_k}"}


def sents(n=12):
    return [{"speaker": "A" if k % 2 else "B", "text": f"Sentence number {k} here.", "start": k * 4.0, "end": k * 4.0 + 3.5,
             "question": False} for k in range(n)]


def test_menu_is_distinct_best_first_and_capped():
    o = [opt(2, 6, 0.1), opt(2, 6, 0.2), opt(2, 7, 0.5), opt(1, 7, 0.9), opt(1, 8, 1.0), opt(0, 9, 1.1), opt(0, 10, 2.0)]
    m = BP.pick_menu(o)
    assert [(x["start_k"], x["end_k"]) for x in m] == [(2, 6), (2, 7), (1, 7), (1, 8), (0, 9)]


def test_prompt_lists_every_option_with_what_follows():
    menu = [opt(2, 6, 0.1), opt(2, 8, 0.7)]
    s, u = BP.build_prompt(PACK, sents(), menu)
    assert "OPTION 1" in u and "OPTION 2" in u and "right after it" in u
    assert "Sentence number 7 here." in u          # the line that follows option 1's ending
    assert "finished thought" in s


def test_invalid_choice_is_sent_back_once_then_reported():
    calls = []

    def call(system, user, schema):
        calls.append(user)
        return json.dumps({"choice": 9, "ending_resolved": True, "next_is": "x", "reason": "r", "rejected": [], "issues": []})
    j = BP.run_judge(call, PACK, sents(), [opt(2, 6, 0.1), opt(2, 8, 0.7)])
    assert not j["ok"] and len(calls) == 2 and "had problems" in calls[1]


def test_model_may_prefer_a_close_option_but_not_a_far_one():
    menu = [opt(2, 6, 0.1), opt(2, 8, 1.0), opt(2, 9, 4.0)]
    good = {"ok": True, "answer": {"choice": 2, "reason": "story finishes here"}}
    far = {"ok": True, "answer": {"choice": 3, "reason": "story finishes here"}}
    assert BP.choose(menu, good)["option"] is menu[1]
    r = BP.choose(menu, far)
    assert r["option"] is menu[0] and "outside the allowed gap" in r["decided_by"]


def test_model_can_reject_everything_and_failure_changes_nothing():
    menu = [opt(2, 6, 0.1)]
    rej = BP.choose(menu, {"ok": True, "answer": {"choice": -1, "reason": "ends on a new topic"}})
    assert rej["option"] is None and "new topic" in rej["reject_reason"]
    assert BP.choose(menu, {"ok": False})["option"] is menu[0]
    assert BP.choose(menu, None)["option"] is menu[0]
