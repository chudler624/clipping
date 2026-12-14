"""The Serhant orchestrator's own rules (distinctness, diversity, derived spec). The frozen engine modules are not tested here."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import serhant_run as SR  # noqa: E402


def sent(i, t0, t1, text):
    return {"i0": i, "i1": i, "start": t0, "end": t1, "text": text, "speaker": "A"}


def rec(cid, start, end, headline, rank, sents):
    plan = {"start": start, "end": end, "start_k": 0, "end_k": 0}
    return {"candidate_id": cid, "final": {"status": "ok", "rank_score": rank, "render_decision": {"plan": plan, "headline": headline}}}


def test_similar_words_ignore_stopwords():
    assert SR.similar("the cat sat on the mat", "a cat sat on a mat") == 1.0
    assert SR.similar("buying a house early", "selling stock options") == 0.0


def test_choose_distinct_skips_near_and_same_story(monkeypatch):
    texts = {0: "buying property in manhattan taught me patience about negotiation"}
    sents = [sent(0, 0, 10, texts[0])]
    monkeypatch.setattr(SR, "plan_text", lambda s, p: p["text"])
    a = rec(1, 100, 150, "Patience wins negotiations", 0.9, sents)
    a["final"]["render_decision"]["plan"]["text"] = "buying property manhattan taught patience negotiation"
    near = rec(2, 160, 200, "Another one", 0.8, sents)       # 10 s after clip 1 ends
    near["final"]["render_decision"]["plan"]["text"] = "completely different words here"
    same = rec(3, 900, 950, "Patience wins deals", 0.7, sents)
    same["final"]["render_decision"]["plan"]["text"] = "buying property manhattan taught patience negotiation again"
    other = rec(4, 1500, 1560, "Cold calling still works", 0.6, sents)
    other["final"]["render_decision"]["plan"]["text"] = "cold calling still works every single day"
    chosen, skipped = SR.choose_distinct([a, near, same, other], sents, n=5)
    assert [r["candidate_id"] for r in chosen] == [1, 4]
    assert {s["candidate_id"] for s in skipped} == {2, 3}
    assert "too close" in next(s["reason"] for s in skipped if s["candidate_id"] == 2)
    assert "same story" in next(s["reason"] for s in skipped if s["candidate_id"] == 3)


def test_choose_distinct_limits_number_led_clips(monkeypatch):
    monkeypatch.setattr(SR, "plan_text", lambda s, p: p["text"])
    rs = []
    for n, (h, txt) in enumerate([("$10M mistake", "alpha beta gamma"), ("Made 5 million fast", "delta epsilon zeta"), ("1000 doors a year", "eta theta iota"),
                                  ("Fear is a tax", "kappa lambda mu")]):
        r = rec(n + 1, n * 400, n * 400 + 60, h, 1.0 - 0.1 * n, [])
        r["final"]["render_decision"]["plan"]["text"] = txt
        rs.append(r)
    chosen, skipped = SR.choose_distinct(rs, [], n=5, max_numeric=2)
    assert [r["candidate_id"] for r in chosen] == [1, 2, 4]
    assert "number-led" in skipped[0]["reason"]


def test_runtime_spec_adds_glossary_and_platform_watermarks(tmp_path, monkeypatch):
    monkeypatch.setattr(SR, "RUNTIME_SPEC", tmp_path / "spec.json")
    spec = SR.runtime_spec()
    assert spec["glossary"]["Serhant"] == ["Serhan", "Sirhan", "Surhand", "Sarhant"]
    assert set(spec["watermark"]["by_platform"]) == {"instagram", "youtube", "tiktok"}
    assert spec["watermark"]["default"].endswith(".png")
    assert spec["duration_s"] == [15.0, 90.0]
    assert spec["tags"]["instagram"] == ["#TheInsideDeal", "#SamSchneider"]
    # the frozen original is untouched: it still says the campaign duration is not stated
    import json
    assert json.loads((ROOT / "config/campaigns/serhant-insidedeal.json").read_text(encoding="utf-8"))["duration_s"] is None
