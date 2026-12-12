import json
from pathlib import Path

import pytest

from clipcore import selection as S
from clipcore.llm import LLMResult
from clipcore.selection import Candidate, SelectionError

PACK = Path(__file__).resolve().parents[2] / "skills" / "clip-selection"
DIMS = S.RUBRIC_DIMENSIONS


def make_pool(n, spacing=100.0, length=40.0):
    return [Candidate(id=i, start=i * spacing, end=i * spacing + length,
                      text=f"Standalone idea number {i}. It has a clear payoff for the listener.",
                      before="Earlier talk.", after="Later talk.") for i in range(1, n + 1)]


def rubric(score=4):
    return {d: {"score": score, "quote": "a quote"} for d in DIMS}


def skilled_reply(picks, verdict_ids, gate_pass=True):
    return json.dumps({
        "verdicts": [{"id": i, "gate_pass": gate_pass, "gate_failed": "", "score_1_10": 6, "reason": "ok"}
                     for i in verdict_ids],
        "picks": [{"id": p, "rank": r + 1, "title": f"t{p}", "reason": "why", "rubric": rubric()}
                  for r, p in enumerate(picks)]})


def basic_reply(picks):
    return json.dumps({"picks": [{"id": p, "rank": r + 1, "reason": "why"} for r, p in enumerate(picks)]})


def res(text):
    return LLMResult(text, "m", 100, 50, 1.0, 0.0, {"model": "m"}, timings={"total_s": 1.0})


class Seq:
    """Fake `call`: returns queued replies and records the prompts it received."""
    def __init__(self, replies):
        self.replies, self.seen = list(replies), []

    def __call__(self, system, user):
        self.seen.append((system, user))
        r = self.replies.pop(0)
        return r if isinstance(r, LLMResult) else res(r)


def test_load_pool_reads_candidates_json(tmp_path):
    doc = {"min_seconds": 20, "max_seconds": 60, "candidates": [
        {"id": 3, "start": 10.0, "end": 50.0, "duration": 40.0, "text": "Hello there.",
         "context_before": [{"t": 1.0, "text": "pre one."}, {"t": 5.0, "text": "pre two."}],
         "context_after": [{"t": 51.0, "text": "post one."}]}]}
    p = tmp_path / "candidates.json"
    p.write_text(json.dumps(doc))
    pool, meta = S.load_pool(p)
    assert pool == [Candidate(3, 10.0, 50.0, "Hello there.", "pre one. pre two.", "post one.")]
    assert meta == {"min_seconds": 20, "max_seconds": 60}


def test_random_pick_deterministic_k_and_only_eligible():
    pool = make_pool(10)
    pool[0] = Candidate(1, 100, 140, "And this is context dependent.", "", "")
    a = S.pick_random(pool, 5, seed=1, min_s=20, max_s=60, episode="e1")
    b = S.pick_random(pool, 5, seed=1, min_s=20, max_s=60, episode="e1")
    assert [p["id"] for p in a.picks] == [p["id"] for p in b.picks] and len(a.picks) == 5
    assert 1 not in [p["id"] for p in a.picks] and a.arm == "A" and a.ok


def test_random_pick_returns_shortfall_when_not_enough_eligible():
    pool = make_pool(3)
    s = S.pick_random(pool, 5, seed=1, min_s=20, max_s=60, episode="e")
    assert len(s.picks) == 3 and s.ok and s.settings["shortfall"] == 2


def test_parse_accepts_json_wrapped_in_prose_and_fences():
    text = "Sure! Here you go:\n```json\n" + basic_reply([2, 5]) + "\n```\nHope that helps."
    picks, verdicts = S.parse_selection(text, {1, 2, 3, 4, 5}, 2, "basic")
    assert [p["id"] for p in picks] == [2, 5] and verdicts == []


def test_parse_rejects_unknown_id():
    with pytest.raises(SelectionError, match="unknown id 9"):
        S.parse_selection(basic_reply([1, 9]), {1, 2, 3}, 2, "basic")


def test_parse_rejects_duplicate_ids():
    with pytest.raises(SelectionError, match="duplicate"):
        S.parse_selection(basic_reply([1, 1]), {1, 2, 3}, 2, "basic")


def test_parse_rejects_wrong_count():
    with pytest.raises(SelectionError, match="exactly 2"):
        S.parse_selection(basic_reply([1]), {1, 2, 3}, 2, "basic")


def test_parse_rejects_non_json():
    with pytest.raises(SelectionError, match="no JSON object"):
        S.parse_selection("I cannot do that.", {1}, 1, "basic")


def ranked(ids, gate=None):
    return [{"id": i, "rank": r + 1} for r, i in enumerate(ids)], [
        {"id": i, "gate_pass": True if gate is None else gate.get(i, True)} for i in ids]


def test_select_from_ranked_skips_overlaps_in_rank_order():
    by_id = {1: Candidate(1, 0, 40, "a", "", ""), 2: Candidate(2, 20, 60, "b", "", ""),
             3: Candidate(3, 100, 140, "c", "", ""), 4: Candidate(4, 200, 240, "d", "", "")}
    picks, verdicts = ranked([1, 2, 3, 4])
    kept, dropped = S.select_from_ranked(picks, verdicts, by_id, 3)
    assert [p["id"] for p in kept] == [1, 3, 4] and dropped == {"overlap": [2], "gate": []}
    assert [p["rank"] for p in kept] == [1, 2, 3]  # ranks renumbered


def test_select_from_ranked_prefers_gate_passing_and_flags_fill():
    by_id = {i: Candidate(i, i * 100, i * 100 + 40, "x", "", "") for i in range(1, 5)}
    picks, verdicts = ranked([1, 2, 3, 4], gate={1: False, 2: True, 3: True, 4: False})
    kept, dropped = S.select_from_ranked(picks, verdicts, by_id, 2)
    assert [p["id"] for p in kept] == [2, 3] and dropped["gate"] == [1, 4]
    kept, dropped = S.select_from_ranked(picks, verdicts, by_id, 3)   # only 2 pass: one failing fill, flagged
    assert [p["id"] for p in kept] == [2, 3, 1] and kept[2]["gate_fill"] is True


def test_select_from_ranked_returns_fewer_when_not_enough_non_overlapping():
    by_id = {1: Candidate(1, 0, 40, "a", "", ""), 2: Candidate(2, 10, 50, "b", "", "")}
    picks, verdicts = ranked([1, 2])
    kept, dropped = S.select_from_ranked(picks, verdicts, by_id, 2)
    assert [p["id"] for p in kept] == [1] and dropped["overlap"] == [2]


def test_skilled_requires_a_verdict_for_every_picked_id():
    with pytest.raises(SelectionError, match="verdict"):
        S.parse_selection(skilled_reply([1], verdict_ids=[2]), {1, 2, 3}, 1, "skilled")


def test_skilled_tolerates_missing_and_duplicate_verdicts_for_unpicked_ids():
    reply = json.loads(skilled_reply([1], verdict_ids=[1, 1, 2]))     # duplicate id 1, id 3 not assessed
    picks, verdicts = S.parse_selection(json.dumps(reply), {1, 2, 3}, 1, "skilled")
    assert sorted(v["id"] for v in verdicts) == [1, 2]


def test_skilled_requires_all_rubric_dimensions_with_integer_scores_and_quotes():
    bad = json.loads(skilled_reply([1], [1]))
    del bad["picks"][0]["rubric"][DIMS[0]]
    with pytest.raises(SelectionError, match="rubric"):
        S.parse_selection(json.dumps(bad), {1}, 1, "skilled")
    bad = json.loads(skilled_reply([1], [1]))
    bad["picks"][0]["rubric"][DIMS[1]]["score"] = 9
    with pytest.raises(SelectionError, match="1-5"):
        S.parse_selection(json.dumps(bad), {1}, 1, "skilled")
    bad = json.loads(skilled_reply([1], [1]))
    bad["picks"][0]["rubric"][DIMS[2]]["quote"] = ""
    with pytest.raises(SelectionError, match="quote"):
        S.parse_selection(json.dumps(bad), {1}, 1, "skilled")


def test_run_arm_retries_with_error_appended_then_succeeds():
    pool = make_pool(6)
    call = Seq(["not json", basic_reply([1, 3, 5, 2, 4])])
    s = S.run_arm("C", "basic", call, pool, brief="", k=2, pack=PACK, episode="e", retries=2)
    assert s.ok and [p["id"] for p in s.picks] == [1, 3]
    assert "rejected" in call.seen[1][1] and "no JSON object" in call.seen[1][1]
    assert [c["ok"] for c in s.calls] == [False, True] and s.calls[0]["attempt"] == 1


def test_run_arm_marks_failed_after_retries_and_never_fabricates_picks():
    call = Seq(["bad", "bad", "bad"])
    s = S.run_arm("C", "basic", call, make_pool(6), brief="", k=2, pack=PACK, episode="e", retries=2)
    assert not s.ok and s.picks == [] and "no JSON object" in s.error and len(call.seen) == 3


def test_basic_and_skilled_prompts_share_the_same_candidate_block_but_not_instructions():
    pool = make_pool(4)
    sb, ub = S.build_prompt("basic", PACK, pool, "BRIEF", 2)
    ss, us = S.build_prompt("skilled", PACK, pool, "BRIEF", 2)
    block = S.format_pool(pool)
    assert block in ub and block in us
    assert "gate" not in sb.lower() and "rubric" not in sb.lower()
    assert "hard gate" in ss.lower() and "hook" in ss.lower() and len(ss) > 5 * len(sb)
    assert "BRIEF" in ub and "BRIEF" in us


def shown_ids(user):
    import re
    return [int(x) for x in re.findall(r"\[id (\d+)\]", user)]


def test_staged_run_screens_batches_then_picks_from_finalists():
    pool = make_pool(50)
    state = {"n": 0}

    def fake(system, user):
        state["n"] += 1
        shown = shown_ids(user)
        if state["n"] <= 3:  # screening batches: odd ids pass the gates, even ids fail
            return res(json.dumps({"verdicts": [{"id": i, "gate_pass": bool(i % 2), "gate_failed": "",
                                                 "score_1_10": i % 10, "reason": "r"} for i in shown]}))
        return res(skilled_reply(shown[:5], shown))

    s = S.run_arm("D", "skilled", fake, pool, brief="", k=2, pack=PACK, episode="e", retries=0, batch_size=20)
    assert s.ok and state["n"] == 4 and len(s.picks) == 2
    assert all(p["id"] % 2 == 1 for p in s.picks)  # only gate-passing candidates reached the final round
    assert s.settings["staged"] is True and s.settings["batches"] == 3


def test_write_moments_uses_candidate_times_and_no_headline(tmp_path):
    pool = make_pool(3)
    sel = S.Selection("C", "e", [{"id": 2, "rank": 1, "reason": "r"}, {"id": 1, "rank": 2, "reason": "r"}],
                      [], {}, [], True, None)
    p = S.write_moments(sel, pool, tmp_path / "moments.json")
    data = json.loads(p.read_text())
    assert data == [{"start": 200.0, "end": 240.0, "title": "Standalone idea number 2"},
                    {"start": 100.0, "end": 140.0, "title": "Standalone idea number 1"}]


def test_save_selection_round_trips(tmp_path):
    sel = S.Selection("D", "ep", [{"id": 1}], [{"id": 1, "gate_pass": True}], {"mode": "skilled"},
                      [{"attempt": 1}], True, None)
    p = S.save_selection(sel, tmp_path / "sel.json")
    back = json.loads(p.read_text())
    assert back["arm"] == "D" and back["episode"] == "ep" and back["verdicts"][0]["gate_pass"] is True


def test_run_arm_keeps_top_k_non_overlapping_and_records_drops():
    pool = make_pool(6)
    pool[1] = Candidate(2, 110.0, 150.0, "Overlaps one.", "", "")      # id 2 overlaps id 1 (100-140)
    call = Seq([basic_reply([1, 2, 3, 4, 5, 6])])
    s = S.run_arm("C", "basic", call, pool, brief="", k=3, pack=PACK, episode="e")
    assert s.ok and [p["id"] for p in s.picks] == [1, 3, 4]
    assert s.settings["ranked_requested"] == 6 and s.settings["dropped"] == {"overlap": [2], "gate": []}


def test_output_schema_restricts_ids_and_pick_count():
    sch = S.output_schema("basic", [3, 5, 7], 2)
    item = sch["properties"]["picks"]["items"]["properties"]["id"]
    assert item["enum"] == [3, 5, 7]
    assert sch["properties"]["picks"]["minItems"] == 2 and sch["properties"]["picks"]["maxItems"] == 2
    sk = S.output_schema("skilled", [3, 5, 7], 2)
    assert set(sk["required"]) == {"verdicts", "picks"}
    assert "minItems" not in sk["properties"]["verdicts"] and sk["properties"]["verdicts"]["maxItems"] == 3


def test_format_pool_lists_overlapping_candidates():
    pool = [Candidate(1, 0, 40, "a b c.", "", ""), Candidate(2, 20, 60, "d e f.", "", ""),
            Candidate(3, 200, 240, "g h i.", "", "")]
    block = S.format_pool(pool)
    assert "OVERLAPS WITH: 2" in block.split("[id 2]")[0]          # candidate 1 overlaps 2
    assert "OVERLAPS WITH: 1" in block.split("[id 3]")[0].split("[id 2]")[1]
    assert block.split("[id 3]")[1].count("OVERLAPS WITH") == 0   # candidate 3 overlaps nothing


def test_call_records_keep_raw_model_text_for_debugging():
    s = S.run_arm("C", "basic", Seq([basic_reply([1, 3, 5, 2, 4])]), make_pool(6), brief="", k=2, pack=PACK,
                  episode="e")
    assert s.calls[0]["raw"] == basic_reply([1, 3, 5, 2, 4])


def test_quote_check_counts_verbatim_quotes_across_text_and_context():
    c = Candidate(1, 0, 40, "Nobody tells founders this. Focus beats money.", "Earlier we said hello.", "Later talk.")
    picks = [{"id": 1, "rubric": {"hook": {"score": 5, "quote": "Focus beats money"},
                                  "payoff": {"score": 4, "quote": "earlier we SAID hello"},
                                  "emotion": {"score": 3, "quote": "a line that is not there"}}}]
    found, total, missing = S.quote_check(picks, {1: c})
    assert (found, total) == (2, 3) and missing == [(1, "emotion", "a line that is not there")]


def test_run_arm_records_quote_check_and_deterministic_gate_flags():
    pool = make_pool(6)
    pool[0] = Candidate(1, 100.0, 140.0, "But that is another story entirely.", "", "")
    reply = json.loads(skilled_reply([1, 2, 3, 4, 5], [1, 2, 3, 4, 5, 6]))
    for p in reply["picks"]:
        for d in DIMS:
            p["rubric"][d]["quote"] = "payoff"       # appears in every make_pool text: "clear payoff"
    s = S.run_arm("D", "skilled", Seq([json.dumps(reply)]), pool, brief="", k=2, pack=PACK, episode="e")
    assert s.ok and s.settings["quote_check"]["total"] == 2 * len(DIMS) and s.settings["quote_check"]["found"] > 0
    assert s.settings["deterministic_flags"] == {"1": ["dangling_opener"]}


def test_candidates_are_shown_chronologically_with_neutral_ids_and_mapped_back():
    """Ids and order must carry no information (Clipsmith numbers candidates by heuristic score)."""
    pool = [Candidate(30, 300.0, 340.0, "Third in time. A payoff.", "", ""),
            Candidate(10, 100.0, 140.0, "First in time. A payoff.", "", ""),
            Candidate(20, 200.0, 240.0, "Second in time. A payoff.", "", "")]
    seen = {}

    def fake(system, user):
        seen["ids"] = shown_ids(user)
        seen["first_text"] = user.split("CLIP: ")[1].split("\n")[0]
        return res(basic_reply([1, 2, 3]))                 # picks by SHOWN id

    s = S.run_arm("C", "basic", fake, pool, brief="", k=3, pack=PACK, episode="e", retries=0)
    assert seen["ids"] == [1, 2, 3] and seen["first_text"].startswith("First in time")
    assert [p["id"] for p in s.picks] == [10, 20, 30]      # mapped back to the original ids
    assert s.settings["id_alias"] == {"1": 10, "2": 20, "3": 30}


def test_mapping_back_covers_verdicts_dropped_flags_and_quotes():
    pool = [Candidate(30, 300.0, 340.0, "But third in time. A clear payoff.", "", ""),
            Candidate(10, 100.0, 140.0, "First in time. A clear payoff.", "", ""),
            Candidate(20, 110.0, 150.0, "Overlaps the first. A clear payoff.", "", "")]
    reply = json.loads(skilled_reply([1, 2, 3], [1, 2, 3]))
    for p in reply["picks"]:
        for d in DIMS:
            p["rubric"][d]["quote"] = "clear payoff"
    s = S.run_arm("D", "skilled", Seq([json.dumps(reply)]), pool, brief="", k=2, pack=PACK, episode="e", retries=0)
    assert s.ok and [p["id"] for p in s.picks] == [10, 30]                    # shown 1 and 3 kept; shown 2 overlaps 1
    assert s.settings["dropped"]["overlap"] == [20]
    assert sorted(v["id"] for v in s.verdicts) == [10, 20, 30]
    assert s.settings["deterministic_flags"] == {"30": ["dangling_opener"]}   # keyed by ORIGINAL id


def test_staged_finalists_are_topped_up_with_best_failing_candidates_when_few_pass():
    pool = make_pool(50)
    state = {"n": 0, "final_ids": None}

    def fake(system, user):
        state["n"] += 1
        shown = shown_ids(user)
        if state["n"] <= 3:                       # only the first three candidates pass the gates; others score by id
            return res(json.dumps({"verdicts": [{"id": i, "gate_pass": i <= 3, "gate_failed": "G1" if i > 3 else "",
                                                 "score_1_10": i % 10, "reason": "r"} for i in shown]}))
        state["final_ids"] = shown
        return res(skilled_reply(shown[:5], shown, gate_pass=True))

    s = S.run_arm("D", "skilled", fake, pool, brief="", k=2, pack=PACK, episode="e", retries=0, batch_size=20)
    assert s.ok and len(state["final_ids"]) == 20           # the final round has room to choose
    assert {1, 2, 3} <= set(state["final_ids"])              # gate-passing candidates are always included


def test_candidates_closer_than_the_render_margin_clash_even_without_overlapping():
    """Clipsmith's render drops moments that overlap or sit within ~1 s of each other; we keep a 2 s margin so every
    arm gets the same number of rendered clips."""
    a = Candidate(1, 0, 40, "a.", "", "")
    touching = Candidate(2, 41, 80, "b.", "", "")          # 1 s gap
    apart = Candidate(3, 43, 83, "c.", "", "")              # 3 s gap
    assert S.clash(a, touching) and not S.clash(a, apart)
    picks, verdicts = [{"id": 1, "rank": 1}, {"id": 2, "rank": 2}, {"id": 3, "rank": 3}], []
    kept, dropped = S.select_from_ranked(picks, verdicts, {1: a, 2: touching, 3: apart}, 3)
    assert [p["id"] for p in kept] == [1, 3] and dropped["overlap"] == [2]


# ------------------------------------------------------------------ order-balanced voting (position-bias control)
def _idea_by_shown_id(user):
    """{shown id: the idea number written in that candidate's text} for the fake models below."""
    import re
    blocks = re.split(r"\n\n(?=\[id )", user.split("CANDIDATES")[-1] if "CANDIDATES" in user else user)
    out = {}
    for b in blocks:
        m = re.search(r"\[id (\d+)\]", b)
        t = re.search(r"idea number (\d+)", b)
        if m and t:
            out[int(m.group(1))] = int(t.group(1))
    return out


def test_single_order_default_is_unchanged_and_shows_chronological_order():
    pool = make_pool(10)
    s = S.run_arm("C", "basic", lambda sy, u: res(basic_reply([1, 2, 3, 4, 5, 6])), pool, brief="", k=3,
                  pack=PACK, episode="e", retries=0)
    assert s.ok and "orders" not in s.settings and [p["id"] for p in s.picks] == [1, 2, 3]


def test_pure_position_bias_is_balanced_by_the_order_vote():
    """A model that always picks the first-listed candidates would pick only the start of the episode in one order."""
    pool = make_pool(30)
    first = lambda sy, u: res(basic_reply(list(range(1, 9))))  # noqa: E731  always the first 8 SHOWN ids
    one = S.run_arm("C", "basic", first, pool, brief="", k=5, pack=PACK, episode="e", retries=0)
    assert max(p["id"] for p in one.picks) <= 8
    many = S.run_arm("C", "basic", first, pool, brief="", k=5, pack=PACK, episode="e", retries=0,
                     orders=("chrono", "reversed", "shuffle-7"))
    ids = [p["id"] for p in many.picks]
    assert many.ok and len(ids) == 5
    assert min(ids) <= 8 and max(ids) >= 23            # both ends of the episode are represented


def test_content_preference_survives_every_order_with_full_agreement():
    pool = make_pool(30)
    good = {4, 11, 17, 23, 29}

    def fake(system, user):
        idea = _idea_by_shown_id(user)
        ranked = [i for i, n in idea.items() if n in good] + [i for i, n in idea.items() if n not in good]
        return res(basic_reply(ranked[:8]))

    s = S.run_arm("C", "basic", fake, pool, brief="", k=5, pack=PACK, episode="e", retries=0,
                  orders=("chrono", "reversed", "shuffle-3"))
    assert sorted(p["id"] for p in s.picks) == sorted(good)
    st = s.settings
    assert [o["name"] for o in st["orders"]] == ["chrono", "reversed", "shuffle-3"]
    assert all(sorted(o["picks"]) == sorted(good) for o in st["orders"])      # original ids
    assert st["order_agreement"] == 1.0 and all(v == 3 for v in st["votes"].values())
    assert len(s.calls) == 3 and st["shortfall"] == 0


def test_voted_picks_never_clash_and_a_shortfall_is_reported_not_padded():
    pool = [Candidate(i, 100.0 * i, 100.0 * i + 40, f"Standalone idea number {i}. Payoff.", "", "") for i in range(1, 5)]
    pool.append(Candidate(5, 100.0 * 4 + 10, 100.0 * 4 + 50, "Standalone idea number 5. Payoff.", "", ""))  # overlaps 4

    def fake(system, user):
        return res(basic_reply(sorted(shown_ids(user))[:5]))

    s = S.run_arm("C", "basic", fake, pool, brief="", k=5, pack=PACK, episode="e", retries=0,
                  orders=("chrono", "reversed"))
    ids = [p["id"] for p in s.picks]
    assert s.ok and len(ids) == 4 and s.settings["shortfall"] == 1 and not ({4, 5} <= set(ids))
    assert [p["rank"] for p in s.picks] == [1, 2, 3, 4]


def test_if_any_order_fails_the_whole_arm_fails_without_picks():
    pool = make_pool(10)
    replies = [res(basic_reply([1, 2, 3, 4, 5, 6])), res("not json"), res("not json"), res("not json")]
    it = iter(replies)
    s = S.run_arm("C", "basic", lambda sy, u: next(it), pool, brief="", k=3, pack=PACK, episode="e", retries=0,
                  orders=("chrono", "reversed"))
    assert not s.ok and s.picks == [] and "reversed" in s.error


def test_order_names_are_validated():
    with pytest.raises(ValueError):
        S.run_arm("C", "basic", lambda sy, u: res(basic_reply([1])), make_pool(5), brief="", k=1, pack=PACK,
                  orders=("sideways",))
