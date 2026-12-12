import json
import re
from pathlib import Path

import pytest

from clipcore import independent as I
from clipcore import selection as S
from clipcore.llm import LLMResult
from clipcore.selection import Candidate, SelectionError

PACK = Path(__file__).resolve().parents[2] / "skills" / "clip-selection"
DIMS = S.RUBRIC_DIMENSIONS


def res(text):
    return LLMResult(text, "m", 100, 50, 1.0, 0.0, {"model": "m"}, timings={"total_s": 1.0})


def pool(n=12, spacing=100.0):
    return [Candidate(i, i * spacing, i * spacing + 40, f"Standalone idea number {i}. It has a clear payoff.",
                      f"Earlier talk {i}.", f"Later talk {i}.") for i in range(1, n + 1)]


def eval_json(score=4, gate=True, overall=7, quote="clear payoff", failed=""):
    return json.dumps({"gate_pass": gate, "gate_failed": failed, "overall_1_10": overall, "reason": "r",
                       "rubric": {d: {"score": score, "quote": quote} for d in DIMS}})


def idea(user):
    return int(re.search(r"idea number (\d+)", user).group(1))


# ------------------------------------------------------------------ prompt: no ranking or position leaks
def test_prompt_shows_context_and_length_but_no_id_position_or_neighbours():
    c = Candidate(17, 1234.0, 1274.0, "Standalone idea number 17. A payoff.", "Earlier words here.", "Later words here.")
    system, user = I.build_eval_prompt("skilled", PACK, c, "", min_s=20, max_s=60)
    assert "Earlier words here." in user and "Later words here." in user and "Standalone idea number 17" in user
    assert "40s" in user or "40 s" in user
    for leak in ("17]", "[id", "1234", "00:20", "OVERLAPS", "rank", "score"):
        assert leak not in user, leak
    assert "ONE candidate" in system or "one candidate" in system.lower()


def test_basic_prompt_is_one_line_rating_without_rubric():
    c = pool(1)[0]
    system, user = I.build_eval_prompt("basic", PACK, c, "", min_s=20, max_s=60)
    assert "score_1_10" in system and "G1" not in system and "hook" not in system


def test_evaluate_md_keeps_the_same_gates_and_dimensions_as_rubric_md():
    rub = (PACK / "rubric.md").read_text(encoding="utf-8")
    ev = (PACK / "evaluate.md").read_text(encoding="utf-8")
    block = lambda t, a, b: t[t.index(a):t.index(b)]  # noqa: E731
    assert block(rub, "- **G1", "## Step 2").strip() == block(ev, "- **G1", "## Step 2").strip()
    assert block(rub, "| Key |", "## Step 3").strip() == block(ev, "| Key |", "## Step 3").strip()


# ------------------------------------------------------------------ parsing
def test_parse_eval_accepts_valid_and_rejects_bad_output():
    ok = I.parse_eval("skilled", eval_json())
    assert ok["gate_pass"] is True and ok["overall_1_10"] == 7 and ok["rubric"]["hook"]["score"] == 4
    for bad in ("not json", eval_json(score=6), eval_json(quote=" "), eval_json(overall=11),
                json.dumps({"gate_pass": True, "overall_1_10": 5, "rubric": {"hook": {"score": 3, "quote": "x"}}})):
        with pytest.raises(SelectionError):
            I.parse_eval("skilled", bad)
    assert I.parse_eval("basic", json.dumps({"score_1_10": 6, "reason": "r"}))["overall_1_10"] == 6
    with pytest.raises(SelectionError):
        I.parse_eval("basic", json.dumps({"score_1_10": 0}))


def test_eval_schema_requires_all_dimensions():
    sch = I.eval_schema("skilled")
    assert set(sch["required"]) >= {"gate_pass", "overall_1_10", "rubric"}
    assert set(sch["properties"]["rubric"]["required"]) == set(DIMS)


# ------------------------------------------------------------------ evaluation + deterministic ranking
def test_each_candidate_is_evaluated_alone_and_ranking_is_deterministic():
    good = {3: 5, 8: 5, 10: 4, 5: 3}   # idea number -> dimension score; everything else scores 2
    seen = []

    def fake(system, user, schema=None):
        n = idea(user)
        seen.append(n)
        return res(eval_json(score=good.get(n, 2), overall=good.get(n, 2) + 2))

    s = I.run_independent("D", "skilled", fake, pool(), "", k=3, pack=PACK, episode="e", retries=0)
    assert s.ok and sorted(seen) == list(range(1, 13)) and len(s.calls) == 12
    assert [p["id"] for p in s.picks] == [3, 8, 10]            # ties on score break by earlier start
    assert s.settings["coverage"] == {"evaluated": 12, "pool": 12, "failed": []}
    assert s.settings["mode"] == "independent-skilled"
    assert [p["rank"] for p in s.picks] == [1, 2, 3]


def test_result_does_not_depend_on_the_order_candidates_are_evaluated():
    def fake(system, user, schema=None):
        n = idea(user)
        return res(eval_json(score=1 + (n * 7) % 5, overall=1 + (n * 3) % 10))

    a = I.run_independent("D", "skilled", fake, pool(), "", k=4, pack=PACK, episode="e", retries=0, call_order="chrono")
    b = I.run_independent("D", "skilled", fake, pool(), "", k=4, pack=PACK, episode="e", retries=0, call_order="reversed")
    c = I.run_independent("D", "skilled", fake, pool(), "", k=4, pack=PACK, episode="e", retries=0, call_order="shuffle-5")
    assert [p["id"] for p in a.picks] == [p["id"] for p in b.picks] == [p["id"] for p in c.picks]


def test_gate_failures_rank_below_passers_and_overlaps_are_dropped():
    cands = pool(6)
    cands[1] = Candidate(2, 210.0, 250.0, "Standalone idea number 2. It has a clear payoff.", "", "")  # overlaps id 3 region? no: 210-250 vs 300
    cands[2] = Candidate(3, 230.0, 270.0, "Standalone idea number 3. It has a clear payoff.", "", "")  # overlaps id 2

    def fake(system, user, schema=None):
        n = idea(user)
        if n == 1:
            return res(eval_json(score=5, gate=False, failed="G1", overall=9))   # best scores but fails a gate
        return res(eval_json(score={2: 5, 3: 4}.get(n, 2), overall=5))

    s = I.run_independent("D", "skilled", fake, cands, "", k=5, pack=PACK, episode="e", retries=0)
    ids = [p["id"] for p in s.picks]
    assert s.ok and ids[0] == 2 and 3 not in ids          # 3 clashes with 2
    assert 1 in ids and [p for p in s.picks if p["id"] == 1][0].get("gate_fill") is True   # failing candidate only fills
    assert 3 in s.settings["dropped"]["overlap"]


def test_failed_candidates_are_excluded_and_reported_and_too_many_failures_fail_the_arm():
    def fake_one_bad(system, user, schema=None):
        return res("garbage") if idea(user) == 4 else res(eval_json(score=3))

    s = I.run_independent("D", "skilled", fake_one_bad, pool(), "", k=3, pack=PACK, episode="e", retries=0)
    assert s.ok and s.settings["coverage"]["failed"] == [4] and s.settings["coverage"]["evaluated"] == 11
    assert 4 not in [p["id"] for p in s.picks]
    all_bad = I.run_independent("D", "skilled", lambda sy, u, schema=None: res("garbage"), pool(), "", k=3, pack=PACK,
                                episode="e", retries=0)
    assert not all_bad.ok and all_bad.picks == []


def test_quotes_are_verified_against_the_clip_text_and_recorded_without_changing_picks():
    def fake(system, user, schema=None):
        n = idea(user)
        return res(eval_json(score=4, quote="clear payoff" if n != 2 else "words that are not in the text"))

    s = I.run_independent("D", "skilled", fake, pool(4), "", k=4, pack=PACK, episode="e", retries=0)
    q = s.settings["quote_check"]
    assert q["total"] == 4 * len(DIMS) and q["found"] == 3 * len(DIMS)
    assert [m[0] for m in q["missing"]][:1] == [2]


def test_basic_independent_mode_ranks_by_the_single_rating():
    def fake(system, user, schema=None):
        return res(json.dumps({"score_1_10": {5: 9, 2: 8}.get(idea(user), 3), "reason": "r"}))

    s = I.run_independent("C", "basic", fake, pool(), "", k=2, pack=PACK, episode="e", retries=0)
    assert [p["id"] for p in s.picks] == [5, 2] and s.settings["mode"] == "independent-basic"


def test_finalist_review_picks_from_the_top_candidates_only():
    seen_finalists = {}

    def fake(system, user, schema=None):
        if "CANDIDATES" in user:                               # the comparative review round
            ids = [int(x) for x in re.findall(r"\[id (\d+)\]", user)]
            seen_finalists["n"] = len(ids)
            return res(json.dumps({"picks": [{"id": i, "rank": r + 1, "reason": "r"} for r, i in enumerate(ids)]}))
        return res(eval_json(score={2: 5, 4: 5, 6: 4, 8: 4, 10: 4}.get(idea(user), 2), overall=6))

    s = I.run_independent("D", "skilled", fake, pool(), "", k=2, pack=PACK, episode="e", retries=0,
                          review="basic", review_orders=("chrono", "reversed"))
    assert s.ok and seen_finalists["n"] == 5 and len(s.picks) == 2    # k + 3 finalists
    assert s.settings["review"]["finalists"] and s.settings["review"]["orders"] == ["chrono", "reversed"]
    assert {p["id"] for p in s.picks} <= {2, 4, 6, 8, 10}


def test_review_uses_its_own_client():
    seen = {"eval": 0, "review": 0}

    def ev(system, user, schema=None):
        seen["eval"] += 1
        return res(eval_json(score=4, overall=6))

    def rv(system, user, schema=None):
        seen["review"] += 1
        ids = [int(x) for x in re.findall(r"\[id (\d+)\]", user)]
        return res(json.dumps({"picks": [{"id": i, "rank": r + 1, "reason": "r"} for r, i in enumerate(ids)]}))
    s = I.run_independent("D", "skilled", ev, pool(), "", k=2, pack=PACK, episode="e", retries=0,
                          review="basic", review_orders=("chrono",), review_call=rv)
    assert s.ok and seen["eval"] == 12 and seen["review"] >= 1
