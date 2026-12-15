"""Story Edit planning: quote placement on the clip's own caption timing, figure grounding, restraint, conflicts, plan validation, rights at render time, and the API job flow."""
import json, math, struct, wave
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from backend import assets as AST, models as M, services as S, story_catalog as CAT, story_edit as SE
from backend.main import create_app
from backend.security import COOKIE
from backend.worker import Worker
from conftest import seed_data, good_checks, make_mp4

H = {"x-clipops": "1"}
SRT = """1
00:00:00,120 --> 00:00:04,580
You know, we did a property tour in
LA and 20 million people watched it.

2
00:00:04,580 --> 00:00:10,390
And it's like, not that many people
don't watch Bravo as a network.

3
00:00:10,907 --> 00:00:15,767
So the network has shifted and then COVID
hits and we're starting the company and

4
00:00:15,767 --> 00:00:19,557
every seller we had and every developer
we had said, everything's got to be video.

5
00:00:19,647 --> 00:00:23,327
Every agent starts scrambling and I'm
sitting there with a production company

6
00:00:23,327 --> 00:00:30,000
saying, thank you. That is how we survived,
and honestly the best decision we ever made.
"""
import json as _json
CAT_ = CAT.load()
for _t in CAT_["techniques"]:
    _t.pop("owner_retired", None)          # plumbing tests: the retired techniques' render code still exists for old versions (see test_story_catalog for the retirement itself)


@pytest.fixture(autouse=True)
def _plumbing(plumbing_catalog):
    return plumbing_catalog


class V:                                          # the few fields of a version the planner reads
    id, sha256, duration_s, headline = "ver_x", "ab" * 32, 30.0, "20M watched our LA property tour"


CUES = SE.cues_from_srt(SRT)


def test_cues_come_from_the_versions_own_captions_on_the_clip_timeline():
    assert len(CUES) == 6 and CUES[0]["start"] == pytest.approx(0.12) and CUES[0]["end"] == pytest.approx(4.58)
    assert "20 million people watched it" in CUES[0]["text"]


def test_quote_is_placed_inside_its_caption_cue_and_unknown_quotes_are_refused():
    loc = SE.locate(CUES, "20 million people watched it")
    assert loc and 0.12 < loc["start"] < 4.58 and loc["end"] == pytest.approx(4.58, abs=0.1) and "estimated" in loc["timing"]
    assert SE.locate(CUES, "twenty five million people watched it") is None
    assert SE.locate(CUES, "tiny") is None


def test_quote_may_span_two_cues_and_ignores_punctuation_and_case():
    loc = SE.locate(CUES, "Watched it and it's like not that many people")
    assert loc and loc["cue_index"] == 0 and loc["cue_end_index"] == 1


@pytest.mark.parametrize("fig,ev,ok", [("$20M", "and 20 million people watched it", True), ("20M", "twenty million people", True), ("20 million", "20 million people", True), ("$25M", "20 million people watched it", False),
                                       ("20", "20 million people", False), ("20%", "20 million people", False), ("Bravo", "don't watch Bravo as a network", True), ("Netflix", "don't watch Bravo as a network", False),
                                       ("2M", "2 million viewers watched live weekly", True), ("2M", "two million viewers", True), ("1.5B", "one point five billion", False)])
def test_figures_on_screen_must_be_exactly_what_was_said(fig, ev, ok):
    assert (SE.figure_problems(fig, ev) == []) is ok


def sug(tid, quote, **kw):
    return {"technique_id": tid, "quote": quote, "beat": "payoff", "rationale": "the number is the point", "confidence": "high", **kw}


def build(*s, version=V):
    return SE.build_plan(version=version, cues=CUES, suggestions=list(s), catalog=CAT_, planner={"kind": "test"})


def test_grounded_chip_is_placed_from_the_quote_with_evidence_and_a_clear_status():
    p = build(sug("stat_chip", "20 million people watched it", figure="$20M", label="watched the property tour"))
    e = p["edits"][0]
    assert e["technique_id"] == "stat_chip" and 0.6 <= e["start_s"] < 4.6 and e["end_s"] - e["start_s"] == pytest.approx(2.6, abs=0.01)
    assert e["evidence"]["quote"] == "20 million people watched it" and e["verification"] == {"status": "unverified"} and p["absence"] is None
    assert SE.validate_plan(p, V, CUES, CAT_)["ok"]


def test_a_figure_that_was_not_said_is_dropped_with_the_reason():
    p = build(sug("stat_chip", "20 million people watched it", figure="$25M"))
    assert p["edits"] == [] and "not what was said" in p["dropped"][0]["reason"] and p["absence"]["reason"]


def test_unbuilt_unknown_and_unlocatable_suggestions_are_dropped_not_guessed():
    p = build(sug("photo_cutaway", "20 million people watched it"), sug("hologram", "20 million people watched it"), sug("stat_chip", "words that were never said at all", figure="$1M"))
    assert p["edits"] == [] and [d["reason"] for d in p["dropped"]][0].startswith("photo_cutaway is 'cataloged'")
    assert "unknown technique" in p["dropped"][1]["reason"] and "not in the clip's captions" in p["dropped"][2]["reason"]


def test_restraint_rules_keep_cutaways_off_the_opening_and_ending_and_zooms_off_the_first_second():
    p = build(sug("fact_card_cutaway", "20 million people watched it", figure="20M", heading="Property tour"))
    assert p["edits"] and p["edits"][0]["start_s"] >= 2.0                 # pushed past the opening, or refused
    late = build(sug("fact_card_cutaway", "honestly the best decision we ever made", heading="x", figure="", body=""))
    assert all(e["end_s"] <= 28.0 for e in late["edits"])                 # never inside the last 2 s
    z = build(sug("emphasis_push_in", "You know, we did a property tour in"))
    assert z["edits"][0]["start_s"] >= 1.2


def test_conflicting_edits_resolve_by_priority_and_the_loser_is_recorded():
    p = build(sug("emphasis_push_in", "20 million people watched it"), sug("fact_card_cutaway", "20 million people watched it", figure="20M", heading="Tour"))
    kinds = [e["technique_id"] for e in p["edits"]]
    assert kinds == ["fact_card_cutaway"] and "conflicts with fact_card_cutaway" in p["dropped"][0]["reason"]


def test_too_many_edits_for_the_length_are_cut_not_kept():
    quotes = ["20 million people watched it", "don't watch Bravo as a network", "the network has shifted and then COVID", "every seller we had and every developer", "Every agent starts scrambling and I'm", "That is how we survived"]
    p = build(*[sug("emphasis_push_in", q) for q in quotes])
    assert len(p["edits"]) <= SE.max_edits(30.0) == 3 and any("too many" in d["reason"] or "conflicts" in d["reason"] for d in p["dropped"])


def test_empty_plan_is_valid_and_says_why():
    p = SE.build_plan(version=V, cues=CUES, suggestions=[], catalog=CAT_, planner={"kind": "test"}, absence_reason="the speech is already clear and intimate")
    assert p["edits"] == [] and p["absence"]["reason"].startswith("the speech") and SE.validate_plan(p, V, CUES, CAT_)["ok"]
    assert SE.plan_to_story(p) == {}


def test_validation_catches_a_tampered_or_stale_plan():
    p = build(sug("stat_chip", "20 million people watched it", figure="$20M"))
    t = json.loads(json.dumps(p)); t["edits"][0]["params"]["figure"] = "$200M"
    assert any("not what was said" in x for x in SE.validate_plan(t, V, CUES, CAT_)["problems"])
    t = json.loads(json.dumps(p)); t["edits"][0]["evidence"]["quote"] = "never said anywhere"
    assert any("not in the clip" in x for x in SE.validate_plan(t, V, CUES, CAT_)["problems"])
    t = json.loads(json.dumps(p)); t["target_sha256"] = "00" * 32
    assert any("different version" in x for x in SE.validate_plan(t, V, CUES, CAT_)["problems"])
    t = json.loads(json.dumps(p)); t["edits"][0]["end_s"] = 99
    assert any("outside" in x for x in SE.validate_plan(t, V, CUES, CAT_)["problems"])
    t = json.loads(json.dumps(p)); t["edits"].append({**t["edits"][0], "edit_id": "e9", "technique_id": "fact_card_cutaway"})
    assert not SE.validate_plan(t, V, CUES, CAT_)["ok"]


def test_story_payload_has_ids_and_hashes_never_paths_and_variants_differ():
    p = build(sug("emphasis_push_in", "That is how we survived"), sug("stat_chip", "20 million people watched it", figure="$20M"))
    p["audio"] = {"music": {"asset_id": "ast_1", "sha256": "cd" * 32, "start_s": 0.0, "level_db_under_dialogue": -17.0, "fade_in_s": 1.0, "fade_out_s": 1.5, "title": "x", "rights_state": "local_preview_only"},
                  "sfx": [{"asset_id": "ast_2", "sha256": "ef" * 32, "t": 1.0, "db": -10.0, "edit_id": "e2", "title": "t"}], "dialogue_only": False, "why": "calm"}
    full = SE.plan_to_story(p)
    assert full["zooms"] and full["graphics"] and full["audio"]["music"]["asset_id"] == "ast_1" and "path" not in json.dumps(full) and "title" not in json.dumps(full["audio"])
    vis = SE.plan_to_story(p, {"visuals"})
    assert "audio" not in vis and vis["zooms"] == full["zooms"]
    assert len(SE.applied_edits(p, {"visuals"})) == 2 and SE.applied_edits(p, {"audio"}) == []


# --------------------------------------------------------------------------------------------------------------------- with a database
def tone(path, seconds=2.0):
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000)
        w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(i / 7))) for i in range(int(8000 * seconds))))
    return path


def good(**o):
    d = dict(creator="Me", license_name="Original work", origin="original", creation_method="synthesised", commercial_use="yes", sync_permission="yes", modification_permission="yes",
             attribution_required="no", has_lyrics="no", owner_confirmed=True, use_scope="experiment")
    d.update(o)
    return d


@pytest.fixture
def app(settings):
    a = create_app(settings)
    with a.state.factory() as s:
        seed = seed_data(s, settings)
        v = s.get(M.ClipVersion, "ver_v1")
        eng = settings.versions_dir / "ver_v1" / "engine"
        (eng / "ep" / "clips").mkdir(parents=True)
        (eng / "ep" / "clips" / "01_x.srt").write_text(SRT, encoding="utf-8")
        s.execute(M.ClipVersion.__table__.update().where(M.ClipVersion.id == "ver_v1").values(engine_dir=str(eng), duration_s=30.0))
        S.record_checks(s, "ver_v1", good_checks(), sha256=v.sha256)
        s.commit()
    return a


@pytest.fixture
def client(app):
    c = TestClient(app, base_url="http://127.0.0.1:8765")
    c.cookies.set(COOKIE, app.state.token)
    return c


MODEL_ANSWER = {"edits": [{"technique_id": "stat_chip", "quote": "20 million people watched it", "beat": "hook", "rationale": "The number is the point of the hook.", "figure": "$20M", "label": "watched the tour", "confidence": "high"},
                          {"technique_id": "emphasis_push_in", "quote": "That is how we survived", "beat": "payoff", "rationale": "The payoff line.", "confidence": "medium"},
                          {"technique_id": "stat_chip", "quote": "don't watch Bravo as a network", "beat": "setup", "rationale": "invented", "figure": "$9B", "confidence": "low"}],
                "music_asset_id": "", "music_why": "", "sfx_on_edits": [0], "no_edit_reason": ""}


def fake_chat(answer):
    def chat(model, system, user, schema, **kw):
        fake_chat.last = {"model": model, "system": system, "user": user}
        return answer
    return chat


def run_worker(app, settings, chat):
    w = Worker(settings, app.state.factory, ask=chat)
    while w.tick():
        pass


def test_propose_job_stores_a_validated_plan_drops_the_invented_figure_and_lists_it(app, client, settings):
    r = client.post("/api/versions/ver_v1/story-plans", headers=H)
    assert r.status_code == 202
    run_worker(app, settings, fake_chat(MODEL_ANSWER))
    d = client.get("/api/clips/clp_1/story-plans").json()
    assert len(d["plans"]) == 1 and d["job"] is None
    p = d["plans"][0]
    assert [e["technique_id"] for e in p["edits"]] == ["stat_chip", "emphasis_push_in"] and p["validation"]["ok"] and p["planner"]["model"] == settings.story_model
    assert any("not what was said" in x["reason"] for x in p["dropped"])
    assert "20 million people watched it" in fake_chat.last["user"] and "(no music is available)" in fake_chat.last["user"]
    assert client.get("/api/story/catalog").json()["catalog_version"] == CAT_["catalog_version"]
    with app.state.factory() as s:
        row = s.query(M.StoryPlan).one()
        row.plan_json = "{}"
        with pytest.raises(Exception):
            s.commit()                                                  # plans are insert-only


def test_empty_model_answer_gives_a_valid_plan_that_cannot_be_rendered(app, client, settings):
    client.post("/api/versions/ver_v1/story-plans", headers=H)
    run_worker(app, settings, fake_chat({"edits": [], "no_edit_reason": "The speaker is clear and the picture needs nothing."}))
    p = client.get("/api/clips/clp_1/story-plans").json()["plans"][0]
    assert p["edits"] == [] and p["absence"]["reason"].startswith("The speaker is clear")
    r = client.post(f"/api/story-plans/{p['plan_id']}/render", headers=H, json={"variant": "visuals"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "nothing_to_render"


def test_missing_caption_timing_fails_the_job_honestly(app, client, settings):
    with app.state.factory() as s:
        s.execute(M.ClipVersion.__table__.update().where(M.ClipVersion.id == "ver_v1").values(engine_dir=None)); s.commit()
    client.post("/api/versions/ver_v1/story-plans", headers=H)
    run_worker(app, settings, fake_chat(MODEL_ANSWER))
    with app.state.factory() as s:
        j = s.query(M.Job).filter_by(kind="story_plan").one()
        assert j.status == "failed" and json.loads(j.error_json)["code"] == "no_cues"


def test_render_queues_a_new_version_job_with_the_story_in_its_spec_and_refuses_duplicates(app, client, settings):
    client.post("/api/versions/ver_v1/story-plans", headers=H)
    run_worker(app, settings, fake_chat(MODEL_ANSWER))
    pid = client.get("/api/clips/clp_1/story-plans").json()["plans"][0]["plan_id"]
    r = client.post(f"/api/story-plans/{pid}/render", headers=H, json={"variant": "visuals"})
    assert r.status_code == 202
    with app.state.factory() as s:
        j = s.query(M.Job).filter_by(kind="render_revision").one()
        pl = json.loads(j.input_json)
        assert pl["kind"] == "story_edit" and pl["base_version_id"] == "ver_v1" and pl["variant"] == "visuals" and pl["spec"]["story"]["graphics"][0]["figure"] == "$20M"
        assert pl["spec"]["story"]["zooms"] and "audio" not in pl["spec"]["story"] and [e["technique_id"] for e in pl["applied_edits"]] == ["stat_chip", "emphasis_push_in"]
        assert S.spec_hash("serhant-v35", "serhant-v4", {**S.normalized_spec(pl["spec"])}) != s.get(M.ClipVersion, "ver_v1").spec_hash       # a story is part of a version's identity
    assert client.post(f"/api/story-plans/{pid}/render", headers=H, json={"variant": "bogus"}).status_code == 422
    assert client.post("/api/story-plans/nope/render", headers=H, json={"variant": "visuals"}).status_code == 404


def test_a_plan_for_a_changed_file_does_not_validate_at_render_time(app, client, settings):
    client.post("/api/versions/ver_v1/story-plans", headers=H)
    run_worker(app, settings, fake_chat(MODEL_ANSWER))
    pid = client.get("/api/clips/clp_1/story-plans").json()["plans"][0]["plan_id"]
    with app.state.factory() as s:
        row = s.get(M.StoryPlan, pid)
        d = json.loads(row.plan_json); d["edits"][0]["params"]["figure"] = "$99M"
        s.expunge(row)
        s.add(M.StoryPlan(id="stp_tampered", clip_id="clp_1", base_version_id="ver_v1", catalog_version=d["catalog_version"], planner="owner", model="", plan_json=json.dumps(d))); s.commit()
    r = client.post("/api/story-plans/stp_tampered/render", headers=H, json={"variant": "visuals"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "plan_invalid"


def test_audio_is_chosen_only_from_cleared_instrumental_assets_and_rights_are_rechecked_at_render(app, client, settings, tmp_path):
    with app.state.factory() as s:
        bed, _ = AST.register_asset(s, settings, type="music", title="Calm bed", path=str(tone(tmp_path / "bed.wav", 6)), mood="calm", **good())
        lyr, _ = AST.register_asset(s, settings, type="music", title="Song with words", path=str(tone(tmp_path / "song.wav", 5)), **good(has_lyrics="unknown"))
        unk, _ = AST.register_asset(s, settings, type="music", title="No licence", path=str(tone(tmp_path / "unk.wav", 4)))
        hit, _ = AST.register_asset(s, settings, type="sfx", title="Soft hit", path=str(tone(tmp_path / "hit.wav", 1)), purposes=["reveal accent for a figure"], **good())
        s.commit(); ids = (bed.id, lyr.id, unk.id, hit.id)
        lib = SE.library_for_planner(s, settings, "cmp_1")
    assert [m["title"] for m in lib["music"]] == ["Calm bed"] and [m["title"] for m in lib["sfx"]] == ["Soft hit"]
    ans = {**MODEL_ANSWER, "music_asset_id": ids[0], "music_why": "calm business explanation", "sfx_on_edits": [0]}
    client.post("/api/versions/ver_v1/story-plans", headers=H)
    run_worker(app, settings, fake_chat(ans))
    p = client.get("/api/clips/clp_1/story-plans").json()["plans"][0]
    assert p["audio"]["music"]["asset_id"] == ids[0] and p["audio"]["music"]["rights_state"] == "local_preview_only" and p["audio"]["sfx"][0]["asset_id"] == ids[3] and p["audio"]["sfx"][0]["db"] < 0
    ask_music = fake_chat.last["user"]
    assert "Calm bed" in ask_music and "Song with words" not in ask_music and "No licence" not in ask_music        # the model is only offered usable beds
    bad = {**MODEL_ANSWER, "music_asset_id": ids[1]}
    client.post("/api/versions/ver_v1/story-plans", headers=H); run_worker(app, settings, fake_chat(bad))
    p2 = client.get("/api/clips/clp_1/story-plans").json()["plans"][0]
    assert p2["audio"]["music"] is None and any("not an available music bed" in d["reason"] for d in p2["dropped"])
    # revoke the licence after planning: the render is refused before the engine runs
    r = client.post(f"/api/story-plans/{p['plan_id']}/render", headers=H, json={"variant": "visuals_audio"})
    assert r.status_code == 202
    with app.state.factory() as s:
        AST.update_asset(s, ids[0], {"sync_permission": "no"}); s.commit()
    w = Worker(settings, app.state.factory)
    w.tick()
    with app.state.factory() as s:
        j = s.query(M.Job).filter_by(kind="render_revision").one()
        assert j.status == "failed" and json.loads(j.error_json)["code"] == "asset_blocked" and s.query(M.ClipVersion).count() == 1


def test_a_chip_without_a_figure_takes_the_one_number_the_speaker_said_and_says_so():
    p = build(sug("stat_chip", "20 million people watched it"))
    e = p["edits"][0]
    assert e["params"]["figure"] == "20M" and "taken from the quoted words" in e["rationale"] and SE.validate_plan(p, V, CUES, CAT_)["ok"]
    assert SE.figure_from_quote("2 million viewers, 30 percent more") == ""       # two numbers: nothing is guessed
    assert SE.figure_from_quote("no number here") == "" and SE.figure_from_quote("grew 40%") == "40%"
    assert build(sug("stat_chip", "every seller we had and every developer"))["edits"] == []


def test_story_edit_is_never_stacked_on_a_story_version(app, settings):
    with app.state.factory() as s:
        v = s.get(M.ClipVersion, "ver_v1")
        spec = {**v.spec, "story": {"zooms": [{"t0": 3.0, "t1": 5.0, "zoom": 1.1, "ramp": 0.5}]}}
        fake = M.ClipVersion(id="ver_story", clip_id=v.clip_id, number=2, kind="story_edit", spec_json=json.dumps(spec), spec_hash="x" * 64, headline=v.headline, duration_s=30.0, sha256="aa" * 32, mp4_path=v.mp4_path, engine_dir=v.engine_dir)
        with pytest.raises(SE.PlanError) as e:
            SE.propose(s, settings, fake, fake_chat({"edits": []}), "m")
        assert e.value.code == "already_story"


def test_a_story_render_identical_to_the_original_is_never_registered(app, client, settings, monkeypatch):
    """Regression: a render that 'succeeded' with the original's exact bytes (the story was dropped upstream) used to be registered as a new Story version."""
    client.post("/api/versions/ver_v1/story-plans", headers=H)
    run_worker(app, settings, fake_chat(MODEL_ANSWER))
    pid = client.get("/api/clips/clp_1/story-plans").json()["plans"][0]["plan_id"]
    assert client.post(f"/api/story-plans/{pid}/render", headers=H, json={"variant": "visuals"}).status_code == 202
    with app.state.factory() as s:
        base = s.get(M.ClipVersion, "ver_v1"); base_sha, base_mp4, bspec = base.sha256, base.mp4_path, base.spec
    w = Worker(settings, app.state.factory)

    def fake_run(command, request, job_id, req_name):
        plan = {"start": 1.0, "end": 31.0, "duration": 30.0, "start_k": bspec["start_k"], "end_k": bspec["end_k"], "payoff_k": bspec.get("payoff_k"), "first_line": "a", "last_line": "b.", "payoff_line": "p"}
        if command == "render-version":
            out = Path(request["out_dir"]); out.mkdir(parents=True); (out / "clip.mp4").write_bytes(Path(base_mp4).read_bytes()); (out / "engine" / "render" / "v").mkdir(parents=True)
            return {"status": "rendered", "mp4": "clip.mp4", "sha256": base_sha, "bytes": 1, "duration_s": 30.0, "plan": plan, "headline": bspec["headline"], "emphasis": [], "preset": request["preset"],
                    "preset_sha256": "0" * 64, "engine": {"project_head": "x", "fork_head": "y"}, "engine_dir": "engine/render/v", "artifacts": {}, "wall_s": 0.1, "story_edit": {"requested": {}}}
        return {"status": "verified", "sha256": base_sha, "checks": [], "summary": {"mandatory_failed": 0, "advisory_flags": 0, "unchecked": 0, "approvable": True}}
    monkeypatch.setattr(w, "run_adapter", fake_run)
    w.tick()
    with app.state.factory() as s:
        j = s.query(M.Job).filter_by(kind="render_revision").one()
        assert j.status == "failed" and json.loads(j.error_json)["code"] == "story_not_applied", j.error_json
        assert s.query(M.ClipVersion).count() == 1


def test_any_two_graphics_that_overlap_in_time_conflict_because_the_renderer_draws_one_at_a_time():
    """Regression from a real run: a location card (2.0-4.2 s) and a figure chip (2.8-5.4 s) were both planned; the renderer refused 'graphics overlap at 2.80 s'."""
    p = build(sug("stat_chip", "20 million people watched it", figure="20M"), sug("location_card", "property tour in LA", figure="LA"))
    assert [e["technique_id"] for e in p["edits"]] == ["location_card"] or [e["technique_id"] for e in p["edits"]] == ["stat_chip"]
    assert len(p["edits"]) == 1 and "conflicts with" in p["dropped"][0]["reason"]
    both = build(sug("stat_chip", "20 million people watched it", figure="20M"))
    both["edits"].append({**both["edits"][0], "edit_id": "e9", "technique_id": "location_card", "start_s": 3.0, "end_s": 5.0, "params": {"figure": "LA", "heading": "Location", "palette": "slate"}})
    assert any("conflict" in x for x in SE.validate_plan(both, V, CUES, CAT_)["problems"])


# ------------------------------------------------------------------------------------------------------- source cutaway (a real alternate shot)
SHOTS = {"ast_shot": {"asset_id": "ast_shot", "title": "Host listening, smiling", "duration_s": 1.9, "focus_x": 0.62, "subject": "Sam Schneider (host)", "rights_state": "local_preview_only"}}


def build_c(*s, shots=SHOTS):
    return SE.build_plan(version=V, cues=CUES, suggestions=list(s), catalog=CAT_, planner={"kind": "test"}, shots=shots)


def test_a_source_cutaway_goes_on_its_quote_inside_the_shot_length_and_keeps_the_opening_and_ending_clear():
    p = build_c(sug("source_cutaway", "And it's like, not that many people", shot_id="ast_shot", rationale="a beat to let the number land, with the other person in the room"))
    e = p["edits"][0]
    assert e["technique_id"] == "source_cutaway" and e["asset_id"] == "ast_shot" and e["params"]["focus_x"] == 0.62
    assert e["start_s"] >= 2.0 and 0.8 <= e["end_s"] - e["start_s"] <= 1.9 + 1e-6 and e["end_s"] <= V.duration_s - 2.0
    assert e["params"]["subject"] == "Sam Schneider (host)" and "elsewhere" in e["params"]["disclosure"]
    assert SE.validate_plan(p, V, CUES, CAT_, shots=SHOTS)["ok"]


def test_a_source_cutaway_needs_a_known_shot_and_a_quote_in_the_clip():
    assert build_c(sug("source_cutaway", "And it's like, not that many people", shot_id="ast_nope"))["edits"] == []
    assert "shot" in build_c(sug("source_cutaway", "And it's like, not that many people"))["dropped"][0]["reason"]
    assert build_c(sug("source_cutaway", "words that were never said", shot_id="ast_shot"))["edits"] == []
    assert build_c(sug("source_cutaway", "And it's like, not that many people", shot_id="ast_shot"), shots={})["edits"] == []


def test_a_cutaway_conflicts_with_a_zoom_or_graphic_on_the_same_seconds_and_wins_the_conflict():
    p = build_c(sug("emphasis_push_in", "And it's like, not that many people"), sug("source_cutaway", "And it's like, not that many people", shot_id="ast_shot"))
    assert [e["technique_id"] for e in p["edits"]] == ["source_cutaway"] and "conflicts with source_cutaway" in p["dropped"][0]["reason"]


def test_validation_refuses_a_cutaway_longer_than_its_shot_or_with_a_changed_shot_reference():
    p = build_c(sug("source_cutaway", "And it's like, not that many people", shot_id="ast_shot"))
    t = json.loads(json.dumps(p)); t["edits"][0]["end_s"] = t["edits"][0]["start_s"] + 3.0
    assert any("longer than its shot" in x for x in SE.validate_plan(t, V, CUES, CAT_, shots=SHOTS)["problems"])
    t = json.loads(json.dumps(p)); t["edits"][0]["params"]["shot_id"] = "ast_other"
    assert any("shot" in x for x in SE.validate_plan(t, V, CUES, CAT_, shots=SHOTS)["problems"])
    assert any("shot" in x for x in SE.validate_plan(p, V, CUES, CAT_, shots={})["problems"])


def test_cutaway_story_payload_has_ids_and_hashes_and_the_audio_only_variant_has_no_cutaway():
    p = build_c(sug("source_cutaway", "And it's like, not that many people", shot_id="ast_shot"))
    p["edits"][0]["params"]["sha256"] = "ab" * 32
    full = SE.plan_to_story(p)
    c = full["cutaways"][0]
    assert c["asset_id"] == "ast_shot" and c["sha256"] == "ab" * 32 and c["src_start"] == 0.0 and c["focus_x"] == 0.62 and "path" not in json.dumps(full)
    assert "cutaways" not in SE.plan_to_story(p, {"audio"})
    assert SE.applied_edits(p, {"visuals"})[0]["technique_id"] == "source_cutaway"


def make_shot(path, seconds=2.0):
    import subprocess
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size=320x180:rate=24:duration={seconds}", "-an", str(path)], check=True)
    return path


def shot_asset(s, settings, path, **o):
    d = good(origin="third_party", license_name="Campaign-provided episode footage", license_evidence="owner statement; brief lists this episode", attribution_required="yes", **o)
    d.pop("creation_method", None)
    return AST.register_asset(s, settings, type="broll", title="Host listening", path=str(path), purposes=["listening", "focus_x:0.62", "subject:Sam Schneider (host)"], **d)[0]


def test_broll_assets_are_listed_with_a_playable_url_and_offered_to_the_planner_as_shots(app, client, settings, tmp_path):
    f = make_shot(settings.data_dir / "assets" / "broll" / "shot.mp4") if False else make_shot(tmp_path / "shot.mp4")
    with app.state.factory() as s:
        a = shot_asset(s, settings, f)
        s.commit()
        lib = SE.library_for_planner(s, settings, "cmp_1")
    assert lib["shots"] and lib["shots"][0]["asset_id"] == a.id and lib["shots"][0]["focus_x"] == 0.62 and lib["shots"][0]["subject"] == "Sam Schneider (host)"
    row = next(x for x in client.get("/api/assets?type=broll").json()["assets"] if x["id"] == a.id)
    assert row["media_url"] == f"/media/assets/{a.id}"
    assert "preview" in row["rights"]["label"].lower() or row["rights"]["state"] == "local_preview_only"


def test_a_manual_plan_goes_through_the_same_checks_as_a_model_plan_and_is_labelled_as_operator_made(app, client, settings, tmp_path):
    f = make_shot(tmp_path / "shot.mp4")
    with app.state.factory() as s:
        a = shot_asset(s, settings, f); s.commit(); sid = a.id
    ans = {"edits": [{"technique_id": "source_cutaway", "quote": "And it's like, not that many people", "beat": "setup", "rationale": "A beat for the number to land.", "shot_id": sid, "confidence": "medium"},
                     {"technique_id": "stat_chip", "quote": "20 million people watched it", "beat": "hook", "rationale": "The figure.", "figure": "$99M", "confidence": "high"}], "no_edit_reason": ""}
    r = client.post("/api/versions/ver_v1/story-plans/manual", headers=H, json={"answer": ans, "note": "owner asked for a real cutaway"})
    assert r.status_code == 201
    plan = r.json()
    assert plan["planner"]["kind"] == "operator" and [e["technique_id"] for e in plan["edits"]] == ["source_cutaway"]
    assert any("not what was said" in d["reason"] for d in plan["dropped"]) and plan["validation"]["ok"]
    assert client.get("/api/clips/clp_1/story-plans").json()["plans"][0]["plan_id"] == plan["plan_id"]
    assert client.post("/api/versions/ver_nope/story-plans/manual", headers=H, json={"answer": ans}).status_code == 404


def test_a_cutaway_render_resolves_the_shot_after_a_fresh_rights_check_and_is_refused_if_the_shot_changed(app, client, settings, tmp_path):
    f = make_shot(tmp_path / "shot.mp4")
    with app.state.factory() as s:
        a = shot_asset(s, settings, f); s.commit(); sid, sha = a.id, a.sha256
    story = {"cutaways": [{"start": 3.0, "end": 4.8, "asset_id": sid, "sha256": sha, "src_start": 0.0, "focus_x": 0.62}]}
    with app.state.factory() as s:
        out, log = SE.resolve_story_for_render(s, settings, story, "cmp_1")
        assert out["cutaways"][0]["path"] == str(f.resolve()) and log[0]["kind"] == "cutaway" and log[0]["rights_state"] == "local_preview_only"
        with pytest.raises(AST.AssetError):
            SE.resolve_story_for_render(s, settings, {"cutaways": [{**story["cutaways"][0], "sha256": "00" * 32}]}, "cmp_1")
        AST.update_asset(s, sid, {"sync_permission": "no"}); s.flush()
        with pytest.raises(AST.AssetError):
            SE.resolve_story_for_render(s, settings, story, "cmp_1")


def test_the_operator_may_set_how_far_under_the_voice_the_bed_sits_within_safe_limits(app, client, settings, tmp_path):
    with app.state.factory() as s:
        bed, _ = AST.register_asset(s, settings, type="music", title="Calm bed", path=str(tone(tmp_path / "bed.wav", 6)), mood="calm", **good()); s.commit(); bid = bed.id
    for asked, expect in ((-13.0, -13.0), (-3.0, -6.0), (-60.0, -24.0)):
        r = client.post("/api/versions/ver_v1/story-plans/manual", headers=H, json={"answer": {"edits": [], "music_asset_id": bid, "music_level_db": asked, "no_edit_reason": "x"}})
        assert r.status_code == 201 and r.json()["audio"]["music"]["level_db_under_dialogue"] == expect



# ------------------------------------------------------------------------------------------------------- owner review of live versions (2026-12-15)
ZONE = {"position_x": 0.88, "position_y": 0.40, "scale": 0.6, "label_kept": False, "clear_of_face": True, "frames_checked": 5, "frames_with_face": 5, "rect": {}, "method": "test"}


def build_placed(placer, *s):
    return SE.build_plan(version=V, cues=CUES, suggestions=list(s), catalog=CAT_, planner={"kind": "test"}, placer=placer)


def test_a_chip_is_placed_where_the_placer_measured_it_clear_of_the_face_and_loses_its_label_when_it_must():
    p = build_placed(lambda e: (ZONE, None), sug("stat_chip", "20 million people watched it", figure="20M", label="watched the property tour"))
    e = p["edits"][0]
    assert e["params"]["position_x"] == 0.88 and e["params"]["position_y"] == 0.40 and e["params"]["scale"] == 0.6 and "label" not in e["params"]
    assert e["placement"]["clear_of_face"] is True and e["placement"]["frames_checked"] == 5
    g = SE.plan_to_story(p)["graphics"][0]
    assert g["position_x"] == 0.88 and g["scale"] == 0.6 and "label" not in g and g["figure"] == "20M"


def test_a_chip_with_no_clear_position_is_left_out_and_the_reason_is_on_the_plan():
    p = build_placed(lambda e: (None, "no position for the chip is clear of the speaker's head"), sug("stat_chip", "20 million people watched it", figure="20M"))
    assert p["edits"] == [] and "clear of the speaker" in p["dropped"][0]["reason"]


def test_a_wide_view_is_the_same_shot_at_the_same_moment_with_nothing_borrowed():
    p = build(sug("wide_view", "And it's like, not that many people", rationale="a visual reset on the turn of the story"))
    e = p["edits"][0]
    assert e["technique_id"] == "wide_view" and e["asset_id"] is None and e["clearance"] == "not_applicable"
    assert e["start_s"] >= 2.0 and e["end_s"] <= V.duration_s - 2.0 and 0.8 <= e["end_s"] - e["start_s"] <= 3.0
    assert "same shot" in e["params"]["disclosure"] and SE.validate_plan(p, V, CUES, CAT_)["ok"]
    assert SE.plan_to_story(p)["cutaways"] == [{"kind": "wide", "start": e["start_s"], "end": e["end_s"]}]
    assert "cutaways" not in SE.plan_to_story(p, {"audio"})
    early = {**e, "start_s": 0.5, "end_s": 1.5}
    assert any("first 2 s" in x for x in SE.validate_plan({**p, "edits": [early]}, V, CUES, CAT_)["problems"])


def test_a_person_from_another_moment_is_never_offered_as_a_cutaway(app, settings, tmp_path):
    """Owner review: a host visibly speaking (or laughing) under the guest's voice misleads, and a disclosure in the plan does not cure a misleading picture."""
    f = make_shot(tmp_path / "shot.mp4")
    with app.state.factory() as s:
        d = good(origin="third_party", license_name="Campaign-provided episode footage", license_evidence="owner statement", attribution_required="yes"); d.pop("creation_method", None)
        a = AST.register_asset(s, settings, type="broll", title="Host laughing", path=str(f), purposes=["laughing", "reaction", "host", "focus_x:0.5", "subject:Sam Schneider (host)"], **d)[0]
        s.commit()
        lib = SE.library_for_planner(s, settings, "cmp_1")
    assert lib["shots"] == [] and lib["withheld_shots"][0]["asset_id"] == a.id and "reaction" in lib["withheld_shots"][0]["reason"]


def test_the_music_bed_controls_reach_the_render(app, client, settings, tmp_path):
    with app.state.factory() as s:
        bed, _ = AST.register_asset(s, settings, type="music", title="Calm bed", path=str(tone(tmp_path / "bed.wav", 6)), mood="calm", **good()); s.commit(); bid = bed.id
    r = client.post("/api/versions/ver_v1/story-plans/manual", headers=H, json={"answer": {"edits": [], "music_asset_id": bid, "music_level_db": -8, "music_lowpass_hz": 5000, "no_edit_reason": "x"}})
    plan = r.json()
    assert plan["audio"]["music"]["lowpass_hz"] == 5000
    st = SE.plan_to_story(plan)
    assert st["audio"]["music"]["lowpass_hz"] == 5000 and st["audio"]["music"]["level_db_under_dialogue"] == -8


def test_the_audio_only_variant_carries_no_pictures_and_the_variants_are_validated(client):
    plan = {"edits": [{"edit_id": "e1", "technique_id": "stat_chip", "start_s": 3.0, "end_s": 5.0, "params": {"figure": "20M", "label": ""}}],
            "audio": {"music": {"asset_id": "a", "path": "m.wav", "sha256": "x" * 64, "title": "Bed", "rights_state": "local_preview_only", "level_db_under_dialogue": -7.0, "fade_in_s": 0.5, "fade_out_s": 1.0, "start_s": 0.0},
                      "sfx": [], "dialogue_only": False}}
    st = SE.plan_to_story(plan, {"audio"})
    assert st.get("audio") and not st.get("graphics") and not st.get("cutaways") and not st.get("zooms")
    r = client.post("/api/story-plans/nope/render", headers=H, json={"variant": "audio"})
    assert r.status_code == 404                                         # a known variant, an unknown plan


# ------------------------------------------------------------------------------------------------------------------------------ Stage E: owner revisions and preferences
def _plan_id(app, client, settings, answer=None):
    client.post("/api/versions/ver_v1/story-plans", headers=H)
    run_worker(app, settings, fake_chat(answer or MODEL_ANSWER))
    return client.get("/api/clips/clp_1/story-plans").json()["plans"][0]["plan_id"]


def test_a_plain_english_revision_makes_a_new_plan_and_leaves_the_old_one_alone(app, client, settings):
    pid = _plan_id(app, client, settings)
    old = client.get("/api/clips/clp_1/story-plans").json()["plans"][0]
    z0 = next(e for e in old["edits"] if e["technique_id"] == "emphasis_push_in")["params"]["zoom"]
    r = client.post(f"/api/story-plans/{pid}/revise", headers=H, json={"instruction": "Use a more subtle punch-in"})
    assert r.status_code == 200
    d = r.json()
    assert d["applied"] == 1 and d["state"] == "planned, not rendered" and d["plan_id"] and d["plan_id"] != pid and d["plan"]["revision"]["from_plan_id"] == pid
    z1 = next(e for e in d["plan"]["edits"] if e["technique_id"] == "emphasis_push_in")["params"]["zoom"]
    assert z1 < z0
    plans = client.get("/api/clips/clp_1/story-plans").json()["plans"]
    assert len(plans) == 2 and next(p for p in plans if p["plan_id"] == pid)["edits"] == old["edits"]          # the earlier plan is exactly as it was
    assert not client.get("/api/clips/clp_1").json()["versions"][0].get("story")                                # and nothing was rendered or applied


def test_a_revision_that_changes_nothing_stores_nothing_and_says_why(app, client, settings):
    pid = _plan_id(app, client, settings)
    d = client.post(f"/api/story-plans/{pid}/revise", headers=H, json={"instruction": "Remove the camera shutter. Make it feel like a Netflix documentary"}).json()
    assert d["applied"] == 0 and d["plan_id"] is None and d["state"] == "nothing changed"
    assert d["report"][0]["status"] == "refused" and d["interpretation"]["unmapped"]
    assert len(client.get("/api/clips/clp_1/story-plans").json()["plans"]) == 1


def test_preview_shows_what_would_happen_without_storing(app, client, settings):
    pid = _plan_id(app, client, settings)
    d = client.post(f"/api/story-plans/{pid}/revise", headers=H, json={"instruction": "Remove the graphic", "preview": True}).json()
    assert d["preview"] is True and d["applied"] == 1 and d["plan_id"] is None and all(e["technique_id"] != "stat_chip" for e in d["plan"]["edits"])
    assert len(client.get("/api/clips/clp_1/story-plans").json()["plans"]) == 1


def test_a_recurring_change_is_proposed_then_confirmed_with_a_scope_and_recorded_on_the_next_render(app, client, settings):
    with app.state.factory() as s:
        s.add(M.Clip(id="clp_2", campaign_id="cmp_1", source_id="src_1", code="P06")); s.commit()
    pid = _plan_id(app, client, settings)
    d1 = client.post(f"/api/story-plans/{pid}/revise", headers=H, json={"instruction": "Use a more subtle punch-in"}).json()
    assert d1["proposed_preferences"] == []                                                                       # one change is not a preference
    with app.state.factory() as s:                                                                                # the same taste on a second, different clip
        v1 = s.get(M.ClipVersion, "ver_v1")
        s.add(M.StoryPreferenceSignal(id="psg_other", clip_id="clp_2", plan_id="stp_o", kind="zoom_factor", value_json="0.6", campaign_id="cmp_1")); s.commit()
    d2 = client.post(f"/api/story-plans/{d1['plan_id']}/revise", headers=H, json={"instruction": "Use a more subtle punch-in"}).json()
    props = d2["proposed_preferences"]
    assert len(props) == 1 and props[0]["status"] == "proposed" and props[0]["kind"] == "zoom_factor"
    assert client.get("/api/story-preferences").json()["version"] == "prefs-none"                               # proposing changed nothing
    bad = client.post(f"/api/story-preferences/{props[0]['id']}/confirm", headers=H, json={"scope": "campaign"})
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "scope_key_required"
    ok = client.post(f"/api/story-preferences/{props[0]['id']}/confirm", headers=H, json={"scope": "campaign", "scope_key": "cmp_1"})
    assert ok.status_code == 200 and ok.json()["status"] == "confirmed"
    ver = client.get("/api/story-preferences").json()["version"]
    assert ver != "prefs-none"
    client.post("/api/versions/ver_v1/story-plans", headers=H); run_worker(app, settings, fake_chat(MODEL_ANSWER))
    newest = client.get("/api/clips/clp_1/story-plans").json()["plans"][0]
    assert newest["preferences"]["version"] == ver and newest["preferences"]["applied"][0]["kind"] == "zoom_factor"
    assert client.post(f"/api/story-plans/{newest['plan_id']}/render", headers=H, json={"variant": "visuals"}).status_code == 202
    with app.state.factory() as s:
        j = [x for x in s.query(M.Job).filter_by(kind="render_revision").all()][-1]
        assert json.loads(j.input_json)["preference_version"] == ver                                           # the render job says which preferences shaped it


def test_direct_preference_declining_and_clip_category_endpoints(app, client, settings):
    r = client.post("/api/story-preferences", headers=H, json={"kind": "music_off", "value": True, "scope": "content_category", "scope_key": "advice"})
    assert r.status_code == 201 and r.json()["status"] == "confirmed" and r.json()["scope_key"] == "advice"
    assert client.post("/api/story-preferences", headers=H, json={"kind": "music_level_db_offset", "value": 99, "scope": "global"}).status_code == 422
    assert client.put("/api/clips/clp_1/category", headers=H, json={"category": "Advice"}).json()["category"] == "advice"
    d = client.get("/api/clips/clp_1/story-plans").json()
    assert d["category"] == "advice" and d["preferences"]["kinds"]["music_off"]["scope"] == "content_category"
    assert client.post(f"/api/story-preferences/{r.json()['id']}/retire", headers=H).json()["status"] == "retired"
    assert client.get("/api/clips/clp_1/story-plans").json()["preferences"]["kinds"] == {}


def test_a_failed_story_render_can_be_asked_for_again_but_a_live_one_is_not_duplicated(app, client, settings):
    pid = _plan_id(app, client, settings)
    j1 = client.post(f"/api/story-plans/{pid}/render", headers=H, json={"variant": "visuals"}).json()["id"]
    assert client.post(f"/api/story-plans/{pid}/render", headers=H, json={"variant": "visuals"}).json()["id"] == j1       # still queued: same job
    with app.state.factory() as s:
        s.get(M.Job, j1).status = "failed"; s.commit()
    j2 = client.post(f"/api/story-plans/{pid}/render", headers=H, json={"variant": "visuals"})
    assert j2.status_code == 202 and j2.json()["id"] != j1 and j2.json()["status"] == "queued"


def test_retry_is_per_variant_a_finished_sibling_variant_does_not_block_it(app, client, settings):
    pid = _plan_id(app, client, settings)
    a = client.post(f"/api/story-plans/{pid}/render", headers=H, json={"variant": "visuals_audio"}).json()["id"]
    b = client.post(f"/api/story-plans/{pid}/render", headers=H, json={"variant": "visuals"}).json()["id"]
    with app.state.factory() as s:
        s.get(M.Job, b).status = "failed"; s.get(M.Job, a).status = "succeeded"; s.commit()
    assert client.post(f"/api/story-plans/{pid}/render", headers=H, json={"variant": "visuals"}).json()["id"] != b


def test_background_music_pick_is_exact_and_queues_audio_only(client, app, settings):
    with app.state.factory() as s:
        song, _ = AST.register_asset(s, settings, type="music", title="Slow It Down (Instrumental)",
                                     path=str(tone(settings.data_dir/"assets"/"exact.wav")), **good())
        other, _ = AST.register_asset(s, settings, type="music", title="Uncleared",
                                      path=str(tone(settings.data_dir/"assets"/"other.wav", 3)), **good())
        AST.set_clearance(s, other.id, "cmp_1", "prohibited", "fixture says no")
        song_id, other_id = song.id, other.id
        original_sha = s.get(M.ClipVersion, "ver_v1").sha256
        s.commit()
    url = "/api/versions/ver_v1/background-music"
    choices = client.get(url).json()
    assert choices["base_number"] == 1
    assert [t["asset_id"] for t in choices["tracks"]] == [song_id]
    assert client.post(url, headers=H, json={"asset_id": other_id}).json()["error"]["code"] == "asset_blocked"
    result = client.post(url, headers=H, json={"asset_id": song_id})
    assert result.status_code == 202, result.text
    ids = result.json()
    assert ids["status"] == "queued"
    again = client.post(url, headers=H, json={"asset_id": song_id}).json()
    assert again["job_id"] == ids["job_id"]
    assert client.get("/api/versions/does-not-exist/background-music").status_code == 404
    with app.state.factory() as s:
        j = json.loads(s.get(M.Job, ids["job_id"]).input_json)
        assert j["base_version_id"] == "ver_v1" and j["variant"] == "audio" and not j["applied_edits"]
        story = j["spec"]["story"]
        assert story["audio"]["music"]["asset_id"] == song_id
        assert not story.get("zooms") and not story.get("cutaways") and not story.get("graphics")
        assert s.get(M.ClipVersion, "ver_v1").sha256 == original_sha
