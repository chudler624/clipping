"""Contextual B-roll: the APP decides whether a visual helps, what, why and when; sources it per story from rights- and campaign-cleared footage (or an accurate graphic, or nothing),
and records why. Nothing here accepts a hand-supplied timestamp or asset as the decision."""
import pytest
from backend import broll as B

CUES = [
    {"start": 0.0, "end": 4.5, "text": "You know, we did a property tour in LA and 20 million people watched it."},
    {"start": 4.5, "end": 10.4, "text": "And it's like, not that many people don't watch Bravo as a network."},
    {"start": 10.9, "end": 15.8, "text": "Then COVID hits and every developer we had said everything has to be video."},
    {"start": 15.8, "end": 24.0, "text": "I would rather regret the things I did than the things I never tried."},
    {"start": 24.0, "end": 30.0, "text": "That is how we survived, and honestly the best decision we ever made."},
]
CUES = [{**c, "index": i} for i, c in enumerate(CUES)]
DUR = 30.0
POLICY = {"real_footage_only": True, "generated_footage": False, "graphics_allowed": True}


def need(quote, concept, kind=None, subject="", helps=True, why="a picture of the idea", subject_type=""):
    return {"quote": quote, "concept": concept, "kind": kind, "subject": subject, "subject_type": subject_type, "helps": helps, "why": why}


def cand(cid, concepts, **kw):
    base = {"asset_id": cid, "title": cid, "concepts": concepts, "depicts": "generic", "subjects": [], "verified_subjects": [], "person_speaking": False, "reaction": False,
            "rights_state": "local_preview_only", "campaign_cleared": True, "origin": "campaign_footage", "source_t": None, "duration_s": 4.0, "sha256": "ab" * 32, "focus_x": 0.5}
    base.update(kw)
    return base


# ------------------------------------------------------------------------------------------------------------ what kind of picture does the line need?
def test_a_general_concept_is_illustrative_and_a_named_thing_is_a_specific_subject():
    assert B.specificity("everything has to be video")["kind"] == "illustrative"
    assert B.specificity("I would rather regret the things I did")["kind"] == "illustrative"
    s = B.specificity("we did a property tour in LA and 20 million people watched it")
    assert s["kind"] == "specific" and "LA" in s["subjects"]
    assert B.specificity("not that many people don't watch Bravo as a network")["kind"] == "specific"
    assert B.specificity("our office in the city was tiny")["kind"] == "specific"          # "our office" is the speaker's own place, not a generic office


def test_the_model_cannot_downgrade_a_specific_subject_to_illustrative():
    n = B.validate_need(need("we did a property tour in LA", "property tour", kind="illustrative"), CUES, DUR)
    assert n["ok"] and n["need"]["kind"] == "specific" and n["need"]["kind_corrected"]


def test_a_need_must_be_in_the_captions_and_outside_the_first_and_last_two_seconds():
    assert not B.validate_need(need("a quote nobody said", "x"), CUES, DUR)["ok"]
    early = B.validate_need(need("You know, we did a property tour in LA", "tour"), CUES, DUR)
    assert early["ok"] and early["need"]["start_s"] >= 2.0
    late = B.validate_need(need("the best decision we ever made", "decision"), CUES, DUR)
    assert not late["ok"] and "ending" in late["reason"]


def test_helps_false_is_respected_and_logged_not_forced():
    r = B.validate_need(need("everything has to be video", "video", helps=False, why="the speaker's face carries the line"), CUES, DUR)
    assert not r["ok"] and r["skipped"] and "face carries" in r["reason"]


# ------------------------------------------------------------------------------------------------------------ matching and rights
def test_illustrative_footage_must_be_relevant_cleared_and_not_a_person_speaking():
    n = B.validate_need(need("everything has to be video", "video camera filming", kind="illustrative"), CUES, DUR)["need"]
    ok = cand("a", ["camera", "filming", "video"])
    speaking = cand("b", ["video", "camera"], person_speaking=True)
    unrelated = cand("c", ["ocean", "sunset"])
    uncleared = cand("d", ["video", "camera"], campaign_cleared=False)
    blocked = cand("e", ["video", "camera"], rights_state="blocked")
    reaction = cand("f", ["video", "camera"], reaction=True)
    d = B.decide(n, [ok, speaking, unrelated, uncleared, blocked, reaction], POLICY)
    assert d["decision"] == "footage" and d["asset_id"] == "a"
    why = {c["asset_id"]: c["verdict"] for c in d["considered"]}
    assert why["a"] == "chosen" and why["b"] == "rejected" and why["c"] == "rejected" and why["d"] == "rejected" and why["e"] == "rejected" and why["f"] == "rejected"
    assert "speaking" in next(c for c in d["considered"] if c["asset_id"] == "b")["reason"]
    assert "not relevant" in next(c for c in d["considered"] if c["asset_id"] == "c")["reason"]
    assert "campaign" in next(c for c in d["considered"] if c["asset_id"] == "d")["reason"]


def test_a_generic_shot_may_illustrate_a_general_concept_but_is_labelled_illustrative():
    n = B.validate_need(need("everything has to be video", "video camera", kind="illustrative"), CUES, DUR)["need"]
    d = B.decide(n, [cand("a", ["camera", "video"])], POLICY)
    assert d["decision"] == "footage" and d["role"] == "illustrative" and "does not show" in d["disclosure"]


def test_a_specific_subject_needs_verified_actual_imagery_never_a_look_alike():
    n = B.validate_need(need("we did a property tour in LA", "property tour LA", kind="specific", subject="LA property tour"), CUES, DUR)["need"]
    lookalike = cand("a", ["property", "tour", "house", "LA"], depicts="generic")                   # a generic shot of "a house tour" must not stand in for THEIR tour
    wrong = cand("b", ["property", "tour"], depicts="specific", subjects=["Miami penthouse"], verified_subjects=["Miami penthouse"])
    unverified = cand("c", ["property", "tour"], depicts="specific", subjects=["LA property tour"], verified_subjects=[])
    d = B.decide(n, [lookalike, wrong, unverified], POLICY)
    assert d["decision"] in ("graphic", "skip") and d["asset_id"] is None
    assert "specific" in d["considered"][0]["reason"] and "verified" in d["considered"][2]["reason"]
    real = cand("d", ["property", "tour"], depicts="specific", subjects=["LA property tour"], verified_subjects=["LA property tour"], source_t=100.0)
    d2 = B.decide(n, [lookalike, real], POLICY)
    assert d2["decision"] == "footage" and d2["asset_id"] == "d" and d2["role"] == "evidence"


def test_a_generic_shot_that_depicts_some_other_specific_place_is_rejected_for_an_illustrative_need():
    n = B.validate_need(need("everything has to be video", "video camera", kind="illustrative"), CUES, DUR)["need"]
    d = B.decide(n, [cand("a", ["camera", "video"], depicts="specific", subjects=["Madison Square Garden"], verified_subjects=["Madison Square Garden"])], POLICY)
    assert d["decision"] != "footage" and "different specific subject" in d["considered"][0]["reason"]


def test_contemporaneous_footage_from_the_same_story_window_is_preferred():
    n = B.validate_need(need("everything has to be video", "video camera", kind="illustrative"), CUES, DUR)["need"]
    far = cand("far", ["camera", "video"], source_t=5000.0)
    near = cand("near", ["camera", "video"], source_t=1203.0)
    d = B.decide(n, [far, near], POLICY, story_window=(1190.0, 1230.0))
    assert d["asset_id"] == "near" and "contemporaneous" in d["why_chosen"]


def test_nothing_relevant_and_permitted_is_an_explicit_logged_skip():
    n = B.validate_need(need("everything has to be video", "video camera", kind="illustrative"), CUES, DUR)["need"]
    d = B.decide(n, [], POLICY)
    assert d["decision"] == "skip" and "no relevant" in d["reason"] and d["considered"] == []


def test_a_specific_place_with_no_imagery_falls_back_to_an_accurate_graphic_only_when_the_words_say_it():
    n = B.validate_need(need("we did a property tour in LA", "property tour", kind="specific", subject="LA", subject_type="place"), CUES, DUR)["need"]
    d = B.decide(n, [], POLICY)
    assert d["decision"] == "graphic" and d["graphic"] == {"technique_id": "location_card", "place": "LA"}
    d2 = B.decide({**n, "subject": "", "subjects": []}, [], POLICY)
    assert d2["decision"] == "skip"                                                                   # no verbatim place in the words: nothing to put on a card
    d3 = B.decide(n, [], {**POLICY, "graphics_allowed": False})
    assert d3["decision"] == "skip" and "graphics" in d3["reason"]


def test_generated_footage_is_never_made_where_the_campaign_prohibits_it():
    n = B.validate_need(need("everything has to be video", "video camera", kind="illustrative"), CUES, DUR)["need"]
    d = B.decide(n, [], POLICY, allow_generated=True)
    assert d["decision"] == "skip" and "AI-generated footage" in d["generation_note"]


def test_the_decision_record_is_complete_enough_to_reproduce_the_choice():
    n = B.validate_need(need("everything has to be video", "video camera", kind="illustrative"), CUES, DUR)["need"]
    d = B.decide(n, [cand("a", ["camera", "video"], sha256="cd" * 32)], POLICY)
    rec = B.provenance("clp_1", "stp_1", [d], {"model": "m", "policy": POLICY, "catalog_version": "1.4.0"})
    assert rec["clip_id"] == "clp_1" and rec["decisions"][0]["chosen_sha256"] == "cd" * 32 and rec["policy"] == POLICY
    assert rec["reproducible_from"] == "sha256 of every chosen excerpt, the need, the candidates considered and the policy"


def test_overlapping_needs_are_resolved_and_the_count_is_restrained():
    needs = [B.validate_need(need("You know, we did a property tour in LA", "tour"), CUES, DUR)["need"], B.validate_need(need("property tour in LA and 20 million people", "tour"), CUES, DUR)["need"],
             B.validate_need(need("everything has to be video", "video"), CUES, DUR)["need"], B.validate_need(need("regret the things I did", "regret"), CUES, DUR)["need"]]
    kept, dropped = B.restrain(needs, DUR)
    assert len(kept) <= 2 and all(a["end_s"] <= b["start_s"] for a, b in zip(kept, kept[1:])) and dropped


# ------------------------------------------------------------------------------------------------------------ the whole job, with a fake model, fake vision and a fake shot finder
import json
from pathlib import Path
from fastapi.testclient import TestClient
from backend import models as M, story_edit as SE
from backend.worker import Worker
from test_story_edit import app, client, good, make_shot, H, SRT   # noqa: F401  (fixtures)

NEEDS = {"needs": [
    {"quote": "everything's got to be video", "helps": True, "concept": "video camera filming", "kind": "illustrative", "subject": "", "subject_type": "", "why": "a general idea of filming"},
    {"quote": "property tour in LA and 20 million", "helps": True, "concept": "property tour", "kind": "illustrative", "subject": "", "subject_type": "", "why": "shows the tour"}]}


def run(app, settings, needs, shots, vision):
    def chat(model, system, user, schema, **kw): return needs
    def indexer(video, a, b, out, **kw):
        out = Path(out); out.mkdir(parents=True, exist_ok=True)
        return {"source": video, "window": [a, b], "scene_threshold": 0.3, "shots": shots(out), "shots_without_a_person": sum(1 for s in shots(out) if "excerpt" in s)}
    w = Worker(settings, app.state.factory, ask=chat, vision=vision, indexer=indexer)
    while w.tick():
        pass




def prepare(app, settings, tmp_path):
    with app.state.factory() as s:
        src = s.get(M.Source, "src_1") or s.query(M.Source).first()
        f = tmp_path / "episode.mp4"; f.write_bytes(b"episode")
        src.path, src.authorized, src.authorization_note = str(f), True, "Owner-supplied episode for this campaign"
        s.execute(M.ClipVersion.__table__.update().where(M.ClipVersion.id == "ver_v1").values(source_start=1200.0, source_end=1230.0))
        s.commit()


def shots_factory(tmp_path):
    def make(out):
        res = []
        for i, (t0, name) in enumerate([(1195.0, "cam"), (1500.0, "far")]):
            f = make_shot(out / f"excerpt{i:02d}.mp4", 3.0)
            import hashlib
            res.append({"index": i, "t0": t0, "t1": t0 + 3, "frame": str(out / f"shot{i:02d}.jpg"), "faces": [], "person_visible": False, "excerpt": str(f), "excerpt_sha256": hashlib.sha256(f.read_bytes()).hexdigest(),
                        "excerpt_s": 3.0, "excerpt_src_start": t0 + 0.1})
        return res
    return make


def test_the_app_finds_cleared_footage_per_story_registers_it_and_writes_provenance(app, client, settings, tmp_path):
    prepare(app, settings, tmp_path)
    def vision(model, img, prompt, schema):
        return {"concepts": ["camera", "filming", "video"] if "shot00" in img else ["ocean", "waves"], "description": "a camera on a tripod", "shows_person": False}
    r = client.post("/api/versions/ver_v1/broll-plan", headers=H); assert r.status_code == 202
    run(app, settings, NEEDS, shots_factory(tmp_path), vision)
    plans = client.get("/api/clips/clp_1/story-plans").json()["plans"]
    plan = plans[0]
    assert plan["planner"]["kind"] == "broll" and plan["validation"]["ok"], plan["validation"]
    cut = [e for e in plan["edits"] if e["technique_id"] == "source_cutaway"]
    assert len(cut) == 1 and cut[0]["params"]["broll"]["role"] == "illustrative" and "does not show" in cut[0]["params"]["disclosure"]
    dec = {d["quote"]: d for d in plan["broll"]["decisions"]}
    video = dec["everything's got to be video"]
    assert video["decision"] == "footage" and video["chosen_sha256"] and any(c["verdict"] == "rejected" and "not relevant" in c["reason"] for c in video["considered"])
    assert "contemporaneous" in video["reason"]                                             # the shot from 1195 s sits next to the 1200-1230 s story; the 1500 s one does not
    tour = dec["property tour in LA and 20 million"]
    assert tour["decision"] == "skip" and tour["kind"] == "specific" and not any(c["verdict"] == "chosen" for c in tour["considered"])           # the model said illustrative; the words name LA, so the app raised it to specific
    assert Path(plan["broll"]["cache_dir"], "provenance.json").is_file()
    with app.state.factory() as s:
        a = s.get(M.Asset, cut[0]["asset_id"])
        assert a.type == "broll" and a.origin == "campaign_footage" and a.sha256 == video["chosen_sha256"] and Path(a.file_path).is_file()


def test_nothing_relevant_is_a_logged_skip_and_an_empty_valid_plan_that_cannot_be_rendered(app, client, settings, tmp_path):
    prepare(app, settings, tmp_path)
    vision = lambda m, img, p, s: {"concepts": ["ocean"], "description": "waves", "shows_person": False}
    client.post("/api/versions/ver_v1/broll-plan", headers=H)
    run(app, settings, NEEDS, shots_factory(tmp_path), vision)
    plan = client.get("/api/clips/clp_1/story-plans").json()["plans"][0]
    assert plan["edits"] == [] and plan["validation"]["ok"] and "No picture was added" in plan["absence"]["reason"]
    assert all(d["decision"] == "skip" and d["considered"] for d in plan["broll"]["decisions"])
    r = client.post(f"/api/story-plans/{plan['plan_id']}/render", headers=H, json={"variant": "visuals"})
    assert r.status_code in (409, 422)


def test_a_shot_with_a_person_in_it_is_never_used_as_broll(app, client, settings, tmp_path):
    prepare(app, settings, tmp_path)
    vision = lambda m, img, p, s: {"concepts": ["camera", "filming", "video"], "description": "a man talking", "shows_person": True}
    client.post("/api/versions/ver_v1/broll-plan", headers=H)
    run(app, settings, NEEDS, shots_factory(tmp_path), vision)
    plan = client.get("/api/clips/clp_1/story-plans").json()["plans"][0]
    assert plan["edits"] == [] and any("speaking" in c["reason"] for d in plan["broll"]["decisions"] for c in d["considered"])


def test_an_unauthorised_source_is_not_searched(app, client, settings, tmp_path):
    prepare(app, settings, tmp_path)
    with app.state.factory() as s:
        src = s.query(M.Source).first(); src.authorized = False; s.commit()
    vision = lambda m, img, p, s: {"concepts": ["camera", "filming", "video"], "description": "x", "shows_person": False}
    client.post("/api/versions/ver_v1/broll-plan", headers=H)
    run(app, settings, NEEDS, shots_factory(tmp_path), vision)
    plan = client.get("/api/clips/clp_1/story-plans").json()["plans"][0]
    assert plan["edits"] == [] and "not authorised" in plan["broll"]["index"]["note"]


def test_a_story_version_cannot_be_the_base_of_a_broll_plan(app, client, settings):
    with app.state.factory() as s:
        v = s.get(M.ClipVersion, "ver_v1"); s.execute(M.ClipVersion.__table__.update().where(M.ClipVersion.id == "ver_v1").values(spec_json=json.dumps({**(v.spec or {}), "story": {"zooms": []}}))); s.commit()
    assert client.post("/api/versions/ver_v1/broll-plan", headers=H).status_code == 409
