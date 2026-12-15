"""Near-miss triage: cuts the engine's own rule planner accepted but the independent reviewer's SUBJECTIVE objections vetoed are not thrown away; they are classified with the project's
review policy (mandatory defects vs advisory flags), de-duplicated, and offered to the owner as flagged candidates. Fixture = the app's real Serhant run run_0f401c2dd6 (0 of 20 accepted)."""
import json
from pathlib import Path

import pytest

from engine_adapter import near_miss as NM

FIX = json.loads((Path(__file__).parent / "fixtures" / "serhant_plan_run_0f401c2dd6.json").read_text(encoding="utf-8"))
no_ground = lambda headline, text: []


def run(**kw):
    return NM.near_misses_from_plan(FIX, sents=[], ground=no_ground, **kw)


def test_the_real_zero_of_twenty_run_has_cuts_the_reviewer_alone_killed():
    r = run(cap=50)
    assert FIX["chosen"] == [] and FIX["evaluated"] == 20
    assert len(r["candidates"]) >= 8, f"only {len(r['candidates'])}"                        # the investigation found 13 of 14 reachable candidates
    assert all(c["recommendation"] in ("publish_candidate_with_flags", "publish_candidate") for c in r["candidates"])
    assert any(c["flags"] for c in r["candidates"]) and all("reviewer" in f["code"] for c in r["candidates"] for f in c["flags"])


def test_fix_required_cuts_are_listed_but_never_offered_for_rendering():
    r = run(cap=50)
    assert r["fix_required"], "the lowercase-fragment starts must be found"
    fx = r["fix_required"][0]
    assert any(m["code"] == "starts_mid_sentence" for m in fx["mandatory"]) and fx["candidate_id"] not in {c["candidate_id"] for c in r["candidates"]}


def test_no_cut_appears_twice_and_overlapping_cuts_keep_the_better_one():
    r = run(cap=50)
    keys = [(c["start_k"], c["end_k"]) for c in r["candidates"]]
    assert len(keys) == len(set(keys))
    spans = [range(c["start_k"], c["end_k"] + 1) for c in r["candidates"]]
    for i, a in enumerate(spans):
        for b in spans[i + 1:]:
            inter = len(set(a) & set(b))
            assert inter / min(len(a), len(b)) < 0.6, "overlapping cuts were not de-duplicated"


def test_the_cap_protects_gpu_time_and_says_how_many_were_left_out_there_is_no_quota():
    r = run(cap=3)
    assert len(r["candidates"]) == 3 and r["deferred"] == len(run(cap=50)["candidates"]) - 3
    assert r["candidates"] == run(cap=50)["candidates"][:3]


def test_candidates_come_with_the_reviewers_own_words_and_the_path_they_came_from():
    c = run(cap=50)["candidates"][0]
    for k in ("candidate_id", "path", "start_k", "end_k", "headline", "first_line", "last_line", "duration_s", "flags", "original_reason", "rank_penalty", "votes"):
        assert k in c
    assert c["path"] in ("v3", "story") and c["original_verdict"] == "reject"


def test_a_headline_the_cut_does_not_support_is_a_mandatory_defect_not_a_flag():
    r = NM.near_misses_from_plan(FIX, sents=[{"text": "x"}] * 3000, ground=lambda h, t: ["number 99 is not stated in the source"], cap=50)
    assert r["candidates"] == [] and r["excluded"] and all(any(m["code"] == "headline_not_grounded" for m in x["mandatory"]) for x in r["excluded"])


def test_when_the_engine_accepted_clips_nothing_is_added():
    plan = json.loads(json.dumps(FIX)); plan["chosen"] = [1]
    r = NM.near_misses_from_plan(plan, sents=[], ground=no_ground, cap=50)
    assert r["candidates"] == [] and "accepted" in r["note"]


def test_a_record_without_a_reviewer_answer_is_not_treated_as_reviewed():
    plan = json.loads(json.dumps(FIX))
    for rec in plan["records"]:
        rec["v3_review"] = None
        if rec.get("story"):
            rec["story"]["review"] = None
    r = NM.near_misses_from_plan(plan, sents=[], ground=no_ground, cap=50)
    assert r["candidates"] == []                                       # no review = nothing was vetoed = not a near miss (those would have been accepted)


def test_truncated_planner_calls_are_reported_as_infrastructure_not_as_rejections():
    plan = json.loads(json.dumps(FIX))
    plan["records"][0]["story"]["cut"] = {"status": "rejected", "reject_reason": "planner output truncated (OutputTruncated)"}
    r = NM.near_misses_from_plan(plan, sents=[], ground=no_ground, cap=50)
    assert any(x["candidate_id"] == plan["records"][0]["candidate_id"] for x in r["infrastructure"])
