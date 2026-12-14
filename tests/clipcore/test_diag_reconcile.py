import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from diag_reconcile import reconcile, PUB


def key():
    return {"A": [
        {"id": "D01", "role": "reviewer_rejected", "reviewer_verdict": "reject", "flags": {"opening": True, "ending": False, "headline": False}, "assistant_classification": [{"cat": "C"}]},
        {"id": "D02", "role": "reviewer_rejected", "reviewer_verdict": "reject", "flags": {"opening": False, "ending": True, "headline": False}, "assistant_classification": [{"cat": "E"}]},
        {"id": "D03", "role": "reviewer_rejected", "reviewer_verdict": "reject", "flags": {"opening": False, "ending": True, "headline": False}, "assistant_classification": [{"cat": "E"}, {"cat": "D"}]},
        {"id": "D04", "role": "control_reviewer_accepted", "reviewer_verdict": "accept", "flags": {"opening": False, "ending": False, "headline": False}, "assistant_classification": []}]}


def test_false_rejection_counts_and_flag_means():
    r = {"D01|pub": PUB[3], "D01|hook": "2", "D02|pub": PUB[0], "D02|complete": "6", "D03|pub": PUB[1], "D03|complete": "5", "D04|pub": PUB[0], "D04|overall": "7"}
    out = reconcile({"ratings": r}, key())
    assert out["reviewer_rejected_rated"] == 3
    assert out["false_rejection_strict"] == {"n": 1, "of": 3, "rate": 0.333}
    assert out["false_rejection_lenient"]["n"] == 2
    assert out["by_reviewer_objection"]["ending"]["flagged_mean"] == 5.5          # owner rated completeness 6 and 5 on the two ending-flagged clips
    assert out["by_reviewer_objection"]["opening"]["flagged_publish_ok_n"] == 0
    assert out["by_assistant_reason_category"]["E"]["clips_with_reason_of_category"] == 2
    assert out["by_assistant_reason_category"]["E"]["clips_with_only_this_category"] == 1
    assert out["control_reviewer_accepted"][0]["id"] == "D04"


def test_unrated_clips_are_ignored():
    out = reconcile({"ratings": {}}, key())
    assert out["rated_clips"] == 0 and out["false_rejection_strict"]["rate"] is None
