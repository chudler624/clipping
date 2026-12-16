"""Production orchestration with the fake adapter and fake model: register an authorised source, start, chain stages, register clips with headline options, never auto-approve."""
import json, sys
from pathlib import Path
import pytest
from backend import models, production as PR, services as S
from backend.worker import Worker
from conftest import make_mp4

FAKE = [sys.executable, str(Path(__file__).parent / "fake_adapter.py")]
def _opt(text, approach, ev): return {"text": text, "approach": approach, "evidence_lines": list(ev), "why": "because", "claims": []}
import re
def ask(system, user, **k):
    m = re.search(r"Clip covers lines (\d+) to (\d+)", user); a = int(m.group(1))
    return {**ANSWER, "payoff_line": a, "options": [{**o, "evidence_lines": [a]} for o in ANSWER["options"]]}
ANSWER = {"payoff_line": 1, "payoff": "the new episode", "options": [_opt("This is the new episode", "story", (1,)), _opt("The sentence that starts the episode", "practical", (1,)),
                                                                     _opt("Why this new sentence matters", "contrarian", (1,)), _opt("Number of sentences in the episode", "specific_result", (1,))]}
PROBE = lambda p: {"duration_s": 120.0, "width": 1920, "height": 1080}
MODELS = ["gpt-oss:20b", "qwen3.5:9b"]


@pytest.fixture
def world(session, settings, tmp_path):
    settings.adapter_cmd = FAKE
    camp = models.Campaign(id="cmp_n", key="acme", name="Acme clipping"); session.add(camp); session.commit()
    src_file = tmp_path / "ep.mp4"; make_mp4(src_file, b"episode bytes")
    wm = tmp_path / "wm.png"; wm.write_bytes(b"png")
    return {"campaign": camp, "file": src_file, "wm": wm}


def ready_kit(session, world):
    from backend import requirements as R
    R.add_version(session, "cmp_n", {"watermark_files": {"value": {"Instagram": str(world["wm"])}, "state": "owner_confirmed", "source": "owner"},
                                      "disclosure_wording": {"value": {"wording": "ad", "overlay_seconds": 5}, "state": "owner_confirmed", "source": "owner"}}, actor="owner"); session.commit()


def test_start_is_blocked_with_exact_reasons_until_everything_it_needs_exists(session, settings, world, monkeypatch):
    r = PR.readiness(session, settings, "cmp_n", installed_models=MODELS)
    assert r["can_start"] is False and any("No source footage" in m for m in r["missing"]) and not any("watermark" in m.lower() for m in r["missing"])         # a watermark is never a render blocker
    src = PR.register_source(session, "cmp_n", str(world["file"]), prober=PROBE); session.commit()
    assert src.authorized is False and src.sha256 and src.width == 1920
    r = PR.readiness(session, settings, "cmp_n", installed_models=MODELS)
    assert any("not confirmed as authorised" in m for m in r["missing"])
    with pytest.raises(PR.ProductionError) as e: PR.start(session, settings, "cmp_n", src.id, {}, installed_models=MODELS)
    assert e.value.code == "not_ready"
    from backend import ollama as O
    def down(): raise O.ModelUnavailable("down")
    monkeypatch.setattr(O, "installed_models", down)
    assert any("Ollama" in m for m in PR.readiness(session, settings, "cmp_n", installed_models=None)["missing"])
    assert any("gpt-oss" in m for m in PR.readiness(session, settings, "cmp_n", installed_models=["qwen3.5:9b"])["missing"])


def test_authorization_needs_a_real_note_and_relevance_is_not_authorization(session, settings, world):
    src = PR.register_source(session, "cmp_n", str(world["file"]), prober=PROBE); session.commit()
    with pytest.raises(PR.ProductionError): PR.authorize_source(session, src.id, "ok")
    PR.authorize_source(session, src.id, "Supplied by the campaign brief, Google Drive link, downloaded by me"); session.commit()
    assert session.get(models.Source, src.id).authorized is True


def test_register_source_rejects_non_video_and_relative_paths(session, world, tmp_path):
    (tmp_path / "x.txt").write_text("hi")
    for bad in (str(tmp_path / "x.txt"), "relative/ep.mp4", str(tmp_path / "missing.mp4"), ""):
        with pytest.raises(PR.ProductionError): PR.register_source(session, "cmp_n", bad, prober=PROBE)
    assert PR.register_source(session, "cmp_n", str(world["file"]), prober=PROBE).id == PR.register_source(session, "cmp_n", str(world["file"]), prober=PROBE).id    # same file: one record


def test_config_is_validated_target_is_a_target(session):
    ok = PR.clean_config(session, "cmp_n", {"target_count": 2, "direction": "stories about  failure\x00", "label": "integration test"})
    assert ok["target_count"] == 2 and "\x00" not in ok["direction"] and ok["label"] == "integration test"
    for bad in ({"target_count": 0}, {"target_count": 11}, {"target_count": "3"}, {"duration_min_s": 60, "duration_max_s": 30}, {"duration_min_s": 2}):
        with pytest.raises(PR.ProductionError): PR.clean_config(session, "cmp_n", bad)


def test_full_production_runs_stage_by_stage_and_lands_clips_in_review_unapproved(session, settings, factory, world):
    ready_kit(session, world)
    src = PR.register_source(session, "cmp_n", str(world["file"]), prober=PROBE); PR.authorize_source(session, src.id, "Owner-supplied episode file for this campaign"); session.commit()
    run = PR.start(session, settings, "cmp_n", src.id, {"target_count": 2}, installed_models=MODELS); session.commit()
    assert run.stage == "prepare" and run.status == "queued"
    with pytest.raises(PR.ProductionError) as e: PR.start(session, settings, "cmp_n", src.id, {}, installed_models=MODELS)           # duplicate prevention
    assert "already running" in e.value.message
    w = Worker(settings, factory, ask=ask)
    seen = []
    while w.tick():
        session.expire_all(); seen.append(session.get(models.ProductionRun, run.id).stage)
    run = session.get(models.ProductionRun, run.id)
    assert run.status == "completed" and seen[:3] == ["select", "plan", "import"]
    clips = session.query(models.Clip).filter_by(campaign_id="cmp_n").order_by(models.Clip.code).all()
    assert [c.code for c in clips] == ["G01", "G02"]                                              # target 2: only 2 of the 5 planned are made
    for c in clips:
        v = S.current_version(session, c.id)
        assert v.kind == "production" and S.approval_state(session, v.id)["state"] == "undecided" and S.latest_checks(session, v.id)
        sets = S.headline_sets(session, c.id)
        assert len(sets) == 1 and len(sets[0]["options"]) == 3 and all(o["state"] == "proposed" for o in sets[0]["options"])
    view = PR.run_view(session, run)
    assert [s["status"] for s in view["stages"]] == ["done", "done", "done", "done", "done"] and len(view["clips"]) == 2 and view["clips"][0]["status"] == "ready_for_review"
    assert session.query(models.TranscriptLine).filter_by(source_id=src.id).count() == 40


def test_a_failed_stage_fails_the_run_with_its_reason_and_creates_no_clips(session, settings, factory, world):
    ready_kit(session, world)
    src = PR.register_source(session, "cmp_n", str(world["file"]), prober=PROBE); PR.authorize_source(session, src.id, "Owner-supplied episode file for this campaign"); session.commit()
    run = PR.start(session, settings, "cmp_n", src.id, {"target_count": 1, "direction": "FAIL_SELECT"}, installed_models=MODELS); session.commit()
    w = Worker(settings, factory, ask=ask)
    while w.tick(): pass
    session.expire_all(); run = session.get(models.ProductionRun, run.id)
    assert run.status == "failed" and "simulated select failure" in run.error_json and session.query(models.Clip).count() == 0
    assert PR.run_view(session, run)["stages"][1]["status"] == "failed"


def test_revision_and_headline_jobs_run_before_the_next_production_stage(session, settings, factory, world):
    ready_kit(session, world)
    src = PR.register_source(session, "cmp_n", str(world["file"]), prober=PROBE); PR.authorize_source(session, src.id, "Owner-supplied episode file for this campaign"); session.commit()
    run = PR.start(session, settings, "cmp_n", src.id, {"target_count": 1}, installed_models=MODELS); session.commit()
    w = Worker(settings, factory, ask=ask)
    assert w.tick()                                                                                    # prepare runs
    session.add(models.Clip(id="clp_x", campaign_id="cmp_n", source_id=src.id, code="X1")); session.commit()
    j = S.enqueue_job(session, kind="verify_version", resource="gpu", key="k", subject=("clip", "x"), payload={}, priority=0); session.commit()
    nxt = S.claim_next_job(session, settings, "w"); session.commit()
    assert nxt.id == j.id                                                                              # the short job jumps ahead of the queued 'select' stage


def test_cancel_while_a_stage_runs_stops_after_that_stage_and_queues_nothing_more(session, settings, factory, world):
    ready_kit(session, world)
    src = PR.register_source(session, "cmp_n", str(world["file"]), prober=PROBE); PR.authorize_source(session, src.id, "Owner-supplied episode file for this campaign"); session.commit()
    run = PR.start(session, settings, "cmp_n", src.id, {"target_count": 1}, installed_models=MODELS); session.commit()
    job = S.claim_next_job(session, settings, "w"); session.commit()                      # 'prepare' is running
    PR.cancel(session, run.id); session.commit()
    assert session.get(models.ProductionRun, run.id).status != "cancelled"               # a running stage cannot be killed; the run says so until it ends
    PR.stage_done(session, settings, run.id, "prepare", {}); S.succeed_job(session, job.id, {}, None); session.commit()
    run = session.get(models.ProductionRun, run.id)
    assert run.status == "cancelled" and run.finished_at is not None
    w = Worker(settings, factory, ask=ask)
    assert w.tick() is False and session.query(models.Clip).count() == 0


def test_stored_transcript_must_match_the_engines_sentences_exactly(session, settings, world):
    ready_kit(session, world)
    src = PR.register_source(session, "cmp_n", str(world["file"]), prober=PROBE); PR.authorize_source(session, src.id, "Owner-supplied episode file for this campaign"); session.commit()
    run = PR.start(session, settings, "cmp_n", src.id, {"target_count": 1}, installed_models=MODELS); session.commit()
    lines = [{"start": k * 4.0, "end": k * 4.0 + 3.8, "speaker": "S1", "text": f"line {k}"} for k in range(3)]
    for k, l in enumerate(lines): session.add(models.TranscriptLine(source_id=src.id, k=k, **l))
    session.commit()
    run_res = json.loads(session.get(models.ProductionRun, run.id).result_json or "{}"); run_res["plan"] = {"clips": []}; session.get(models.ProductionRun, run.id).result_json = json.dumps(run_res)
    with pytest.raises(PR.ProductionError) as e: PR.register_plan(session, settings, run.id, lines[:2])
    assert e.value.code == "transcript_mismatch"
    assert PR.register_plan(session, settings, run.id, lines)["made"] == []                      # identical lines are accepted


def test_run_reads_as_running_as_soon_a_stage_is_running(session, settings, world):
    ready_kit(session, world)
    src = PR.register_source(session, "cmp_n", str(world["file"]), prober=PROBE); PR.authorize_source(session, src.id, "Owner-supplied episode file for this campaign"); session.commit()
    run = PR.start(session, settings, "cmp_n", src.id, {"target_count": 1}, installed_models=MODELS); session.commit()
    assert PR.run_view(session, run)["status"] == "queued"
    S.claim_next_job(session, settings, "w"); session.commit()
    assert PR.run_view(session, run)["status"] == "running"


def test_a_watermark_image_is_never_demanded_to_start_a_non_serhant_production(session, settings, world):
    from backend import requirements as R, watermark as W
    k = PR.kit(session, session.get(models.Campaign, "cmp_n"))
    assert k["ok"] is True and k["missing"] == []
    # a required rule without an image: still startable, with a visible warning and a clean treatment
    W.set_rule(session, "cmp_n", {"default": "required"}, state="owner_confirmed", source="owner"); session.commit()
    t = W.render_treatment(session, "cmp_n")
    assert t["treatment"] == "none" and any(w["id"] == "watermark.needed" for w in PR.publication_warnings(session, "cmp_n"))
    ready_kit(session, world)
    assert W.render_treatment(session, "cmp_n")["treatment"] == "mark"


def test_clips_made_by_a_production_can_be_packaged_for_the_platform_the_engine_rendered():
    from backend import packages as PK
    v = models.ClipVersion(spec_json='{"profile": "run_0123456789"}')
    assert PK.export_platform(v) == "Instagram"
    assert PK.export_platform(models.ClipVersion(spec_json='{"profile": "serhant-v35"}')) == "Instagram"
    assert PK.export_platform(models.ClipVersion(spec_json='{"profile": "run_zz"}')) is None


def _auth_source(session, world):
    src = PR.register_source(session, "cmp_n", str(world["file"]), prober=PROBE); PR.authorize_source(session, src.id, "Owner-supplied episode file for this campaign"); session.commit()
    return src


def test_a_search_that_finds_nothing_says_so_and_shows_why(session, settings, factory, world):
    ready_kit(session, world); src = _auth_source(session, world)
    run = PR.start(session, settings, "cmp_n", src.id, {"target_count": 2, "direction": "NO_CLIPS"}, installed_models=MODELS); session.commit()
    w = Worker(settings, factory, ask=ask)
    while w.tick(): pass
    session.expire_all(); run = session.get(models.ProductionRun, run.id)
    v = PR.run_view(session, run)
    assert run.status == "completed" and v["clips"] == [] and v["outcome"] == "no_clips"
    assert v["plan"]["evaluated"] == 6 and [r["candidate_id"] for r in v["plan"]["rejected"]] == [1, 2] and "middle of a thought" in v["plan"]["rejected"][0]["reason"]
    assert session.query(models.Clip).count() == 0


def test_the_search_budget_grows_with_the_target_so_a_low_pass_rate_still_yields_clips(session, settings, world):
    ready_kit(session, world); src = _auth_source(session, world)
    run = PR.start(session, settings, "cmp_n", src.id, {"target_count": 2}, installed_models=MODELS); session.commit()
    job = session.query(models.Job).filter_by(subject_id=run.id).one()
    assert json.loads(job.input_json)["max_eval"] >= 20


def test_a_second_run_reuses_the_moment_ranking_for_the_same_footage_and_instructions(session, settings, factory, world, tmp_path, monkeypatch):
    ready_kit(session, world); src = _auth_source(session, world)
    prepared = tmp_path / "prepared"; prepared.mkdir()
    monkeypatch.setattr(PR, "find_cached_prepared", lambda s, x: (prepared, "reused transcript"))
    w = Worker(settings, factory, ask=ask)
    r1 = PR.start(session, settings, "cmp_n", src.id, {"target_count": 1, "direction": "NO_CLIPS"}, installed_models=MODELS); session.commit()
    assert r1.stage == "select"
    while w.tick(): pass
    session.expire_all()
    r2 = PR.start(session, settings, "cmp_n", src.id, {"target_count": 2, "direction": "NO_CLIPS"}, installed_models=MODELS); session.commit()    # same instructions: ranking reused
    assert r2.stage == "plan" and (settings.data_dir / "productions" / r2.id / "engine" / "ep" / "arm_D" / "selection_D.json").exists()
    v = PR.run_view(session, r2)
    assert [s["status"] for s in v["stages"]][:2] == ["reused", "reused"] and r1.id in v["stages"][1]["note"]
    while w.tick(): pass
    session.expire_all(); assert session.get(models.ProductionRun, r2.id).status == "completed"
    r3 = PR.start(session, settings, "cmp_n", src.id, {"target_count": 2, "direction": "NO_CLIPS but different words"}, installed_models=MODELS); session.commit()   # different instructions: ranked again
    assert r3.stage == "select"


def test_cuts_only_the_reviewer_vetoed_become_flagged_near_misses_never_silently_accepted(session, settings, factory, world):
    ready_kit(session, world); src = _auth_source(session, world)
    run = PR.start(session, settings, "cmp_n", src.id, {"target_count": 3, "direction": "NEAR_MISS"}, installed_models=MODELS); session.commit()
    w = Worker(settings, factory, ask=ask)
    while w.tick(): pass
    session.expire_all(); run = session.get(models.ProductionRun, run.id)
    v = PR.run_view(session, run)
    assert run.status == "completed" and v["outcome"] == "near_misses_only"
    assert len(v["clips"]) == 2 and {c["headline"] for c in v["clips"]} == {"Near miss number 0", "Near miss number 1"}
    assert all(c["near_miss"] and c["near_miss"]["recommendation"] == "publish_candidate_with_flags" and c["near_miss"]["flags"] for c in v["clips"])
    assert [f["candidate_id"] for f in v["near_misses"]["fix_required"]] == [22] and v["near_misses"]["rendered"] == 2         # listed with the reason, never rendered
    clips = session.query(models.Clip).all()
    assert len(clips) == 2 and all(c.note.startswith("Near miss, flagged") for c in clips)
    job = session.query(models.Job).filter(models.Job.kind == "render_revision").first()
    assert json.loads(job.input_json)["discovery"]["path"] == "v3"
    assert session.query(models.Approval).count() == 0                                                  # nothing is approved; the owner decides


def test_near_misses_can_be_switched_off_and_then_the_run_reports_no_clips(session, settings, factory, world):
    ready_kit(session, world); src = _auth_source(session, world)
    run = PR.start(session, settings, "cmp_n", src.id, {"target_count": 3, "direction": "NEAR_MISS", "include_near_misses": False}, installed_models=MODELS); session.commit()
    w = Worker(settings, factory, ask=ask)
    while w.tick(): pass
    session.expire_all(); run = session.get(models.ProductionRun, run.id)
    v = PR.run_view(session, run)
    assert v["outcome"] == "no_clips" and v["clips"] == [] and session.query(models.Clip).count() == 0
    assert v["near_misses"]["offered"] == 2 and v["near_misses"]["rendered"] == 0                        # still reported, not rendered


def test_the_near_miss_count_is_capped_by_the_configured_maximum(session, settings, factory, world):
    ready_kit(session, world); src = _auth_source(session, world)
    run = PR.start(session, settings, "cmp_n", src.id, {"target_count": 3, "direction": "NEAR_MISS", "near_miss_max": 1}, installed_models=MODELS); session.commit()
    w = Worker(settings, factory, ask=ask)
    while w.tick(): pass
    session.expire_all(); run = session.get(models.ProductionRun, run.id)
    v = PR.run_view(session, run)
    assert len(v["clips"]) == 1 and v["near_misses"]["rendered"] == 1 and v["near_misses"]["deferred"] == 1


class _Plan(dict):
    pass


def _story_run(session, settings, factory, world, monkeypatch, cfg, plan_edits=2, fail=None):
    from backend import story_edit as SE
    calls = {"render": []}
    def propose(s, st, v, chat, model, catalog=None):
        if fail: raise SE.PlanError(fail, "No caption timing on disk.")
        return {"edits": [{"edit_id": f"e{i}"} for i in range(plan_edits)], "validation": {"problems": [], "ok": True}}
    class Row: id = "stp_fake"
    monkeypatch.setattr(SE, "propose", propose); monkeypatch.setattr(SE, "store_plan", lambda s, cid, plan: Row())
    def render(s, st, plan_id, variant):
        calls["render"].append(variant)
        if plan_edits == 0: raise SE.PlanError("nothing_to_render", "This plan has nothing to render for that variant: an empty plan is valid, and means the clip stays as it is.")
        return S.enqueue_job(s, kind="noop_story_render", resource="cpu", key=f"x:{variant}", subject=("clip", s.query(models.Clip).first().id), payload={"kind": "story_edit"})
    monkeypatch.setattr(SE, "render_from_plan", render)
    ready_kit(session, world); src = _auth_source(session, world)
    run = PR.start(session, settings, "cmp_n", src.id, {"target_count": 1, **cfg}, installed_models=MODELS); session.commit()
    w = Worker(settings, factory, ask=ask)
    for _ in range(40):
        if not w.tick(): break
    session.expire_all()
    return session.get(models.ProductionRun, run.id), calls


def test_story_edit_production_plans_each_clip_after_its_clean_render_and_renders_the_permitted_variant(session, settings, factory, world, monkeypatch):
    run, calls = _story_run(session, settings, factory, world, monkeypatch, {"edit_mode": "story", "story_visuals": True, "story_audio": False})
    assert json.loads(run.config_json)["edit_mode"] == "story" and calls["render"] == ["visuals"]            # only the permitted treatment; the clean version was rendered first
    assert session.query(models.ClipVersion).filter(models.ClipVersion.kind == "production").count() == 1
    assert session.query(models.Approval).count() == 0


def test_a_story_edit_production_with_both_treatments_renders_pictures_and_audio_together(session, settings, factory, world, monkeypatch):
    run, calls = _story_run(session, settings, factory, world, monkeypatch, {"edit_mode": "story"})
    assert calls["render"] == ["visuals_audio"]


def test_clean_edit_never_asks_the_planner(session, settings, factory, world, monkeypatch):
    run, calls = _story_run(session, settings, factory, world, monkeypatch, {"edit_mode": "clean"})
    assert calls["render"] == [] and session.query(models.Job).filter(models.Job.kind == "story_plan").count() == 0
    assert PR.run_view(session, run)["clips"][0]["story"] is None


def test_no_plan_or_an_empty_plan_is_reported_and_the_run_still_finishes(session, settings, factory, world, monkeypatch):
    run, _ = _story_run(session, settings, factory, world, monkeypatch, {"edit_mode": "story"}, fail="no_cues")
    v = PR.run_view(session, run)
    assert run.status == "completed" and v["clips"][0]["story"]["state"] == "no_plan" and "caption timing" in v["clips"][0]["story"]["detail"]


def test_an_empty_story_plan_leaves_the_clip_as_it_is_and_says_so(session, settings, factory, world, monkeypatch):
    run, calls = _story_run(session, settings, factory, world, monkeypatch, {"edit_mode": "story"}, plan_edits=0)
    st = PR.run_view(session, run)["clips"][0]["story"]
    assert st["state"] == "nothing" and "stays as it is" in st["detail"]


def test_story_edit_needs_a_permitted_treatment_and_a_known_style(session, settings, world):
    ready_kit(session, world); src = _auth_source(session, world)
    for bad in ({"edit_mode": "story", "story_visuals": False, "story_audio": False}, {"edit_mode": "cinematic"}):
        with pytest.raises(PR.ProductionError) as e: PR.start(session, settings, "cmp_n", src.id, bad, installed_models=MODELS)
        assert e.value.code == "bad_config"


def test_the_start_endpoint_passes_the_edit_style_through(tmp_path):
    from fastapi.testclient import TestClient
    from backend.main import ProductionIn
    cfg = ProductionIn(source_id="s", edit_mode="story", story_visuals=False).model_dump(exclude={"source_id"}, exclude_none=True)
    assert cfg["edit_mode"] == "story" and cfg["story_visuals"] is False and cfg["story_audio"] is True and cfg["near_miss_max"] == 6


def test_J_real_blockers_are_separate_from_publication_warnings(session, settings, world):
    """Acceptance J: an unauthorised, missing or unreadable source, or an invalid configuration, stops production. An unknown watermark rule or unchosen disclosure never does; those are warnings."""
    src = PR.register_source(session, "cmp_n", str(world["file"]), prober=PROBE); session.commit()
    r = PR.readiness(session, settings, "cmp_n", src.id, installed_models=MODELS)
    assert r["can_start"] is False and any("not confirmed as authorised" in m for m in r["missing"])
    assert {w["id"] for w in r["warnings"]} >= {"watermark.rules", "disclosure.wording"} and not any(w["label"] in " ".join(r["missing"]) for w in r["warnings"])      # warnings are never listed as blockers
    PR.authorize_source(session, src.id, "Owner confirms this is licensed footage for this campaign")
    session.commit()
    ok = PR.readiness(session, settings, "cmp_n", src.id, installed_models=MODELS)
    assert ok["can_start"] is True and ok["missing"] == [] and ok["warnings"], "warnings alone must not stop production"
    world["file"].unlink()                                                                                                     # the registered file disappears: a genuine blocker
    gone = PR.readiness(session, settings, "cmp_n", src.id, installed_models=MODELS)
    assert gone["can_start"] is False and any("no longer at its path" in m for m in gone["missing"])
    with pytest.raises(PR.ProductionError) as e: PR.start(session, settings, "cmp_n", src.id, {}, installed_models=MODELS)
    assert e.value.code == "not_ready" and "no longer at its path" in e.value.message


def test_J_an_invalid_configuration_is_a_genuine_error(session, settings, world):
    src = PR.register_source(session, "cmp_n", str(world["file"]), prober=PROBE); PR.authorize_source(session, src.id, "Owner confirms this is licensed footage for this campaign"); session.commit()
    with pytest.raises(PR.ProductionError) as e: PR.start(session, settings, "cmp_n", src.id, {"target_count": 0}, installed_models=MODELS)
    assert e.value.code == "bad_config"


# ------------------------------------------------------------------ resume (pilot Checkpoint B)
def _started(session, settings, world, **cfg):
    ready_kit(session, world)
    src = PR.register_source(session, "cmp_n", str(world["file"]), prober=PROBE); PR.authorize_source(session, src.id, "Owner-supplied episode file for this campaign"); session.commit()
    run = PR.start(session, settings, "cmp_n", src.id, {"target_count": 2, **cfg}, installed_models=MODELS); session.commit()
    return run


def _drain(w, session):
    while w.tick(): pass
    session.expire_all()


def _jobs(session, run_id):
    return {j.idempotency_key: j for j in session.query(models.Job).filter(models.Job.idempotency_key.like(f"produce:{run_id}:%"))}


def test_resume_requeues_only_the_failed_import_and_never_repeats_completed_stages(session, settings, factory, world):
    run = _started(session, settings, world, direction="FAIL_SENTENCES")
    w = Worker(settings, factory, ask=ask)
    _drain(w, session)
    run = session.get(models.ProductionRun, run.id)
    assert run.status == "failed" and json.loads(run.error_json)["stage"] == "import" and session.query(models.Clip).count() == 0
    before = {k: j.id for k, j in _jobs(session, run.id).items()}
    assert sorted(before) == [f"produce:{run.id}:{s}" for s in ("import", "plan", "prepare", "select")]
    out = PR.resume(session, run.id); session.commit()
    assert out["stage"] == "import" and out["requeued"] == 1
    run = session.get(models.ProductionRun, run.id)
    assert run.status == "queued" and run.error_json is None and run.stage == "import" and run.finished_at is None
    hist = json.loads(run.result_json)["history"]
    assert hist[-1]["event"] == "resumed" and hist[-1]["stage"] == "import" and hist[-1]["previous_error"]["code"] == "sentences_failed"
    _drain(w, session)
    run = session.get(models.ProductionRun, run.id)
    assert run.status == "completed" and session.query(models.Clip).count() == 2
    after = _jobs(session, run.id)
    assert {k: after[k].id for k in before if "import" not in k} == {k: v for k, v in before.items() if "import" not in k}          # prepare, select, plan: the same single job each, never re-queued
    assert sorted(k for k in after if k not in before) == [f"produce:{run.id}:import:retry1"]
    view = PR.run_view(session, run)
    assert [s["status"] for s in view["stages"]] == ["done"] * 5 and view["error"] is None


def test_resume_is_refused_unless_there_is_something_to_resume(session, settings, factory, world):
    run = _started(session, settings, world)
    with pytest.raises(PR.ProductionError) as e: PR.resume(session, run.id)
    assert e.value.code == "not_resumable" and "still" in e.value.message                                    # queued/running
    w = Worker(settings, factory, ask=ask); _drain(w, session)
    with pytest.raises(PR.ProductionError) as e: PR.resume(session, run.id)
    assert e.value.code == "not_resumable" and "nothing" in e.value.message.lower()                          # completed, every clip rendered
    with pytest.raises(PR.ProductionError) as e: PR.resume(session, "run_0000000000")
    assert e.value.code == "not_found"
    c = session.get(models.ProductionRun, run.id); c.status = "cancelled"; session.commit()
    with pytest.raises(PR.ProductionError) as e: PR.resume(session, run.id)
    assert "cancelled" in e.value.message


def test_resume_requeues_only_the_failed_clip_render(session, settings, factory, world):
    run = _started(session, settings, world)
    w = Worker(settings, factory, ask=ask)
    while session.get(models.ProductionRun, run.id).stage != "render":
        assert w.tick()
        session.expire_all()
    session.expire_all()
    clips = json.loads(session.get(models.ProductionRun, run.id).result_json)["clips"]
    assert len(clips) == 2
    S.fail_job(session, clips[1]["job_id"], {"code": "engine_error", "message": "simulated render crash", "stage": "render"}); session.commit()
    _drain(w, session)
    run_row = session.get(models.ProductionRun, run.id)
    assert run_row.status == "completed" and session.query(models.ClipVersion).count() == 1                  # clip 1 rendered; clip 2 did not
    ok_job = session.get(models.Job, clips[0]["job_id"]).id
    out = PR.resume(session, run.id); session.commit()
    assert out["stage"] == "render" and out["requeued"] == 1
    assert session.get(models.ProductionRun, run.id).status == "running"
    _drain(w, session)
    run_row = session.get(models.ProductionRun, run.id)
    assert run_row.status == "completed" and session.query(models.ClipVersion).count() == 2
    res = json.loads(run_row.result_json)
    assert res["clips"][0]["job_id"] == ok_job                                                              # the good clip's job was never touched
    assert res["clips"][1]["job_id"] != clips[1]["job_id"] and res["rendered"] == 2
    assert session.get(models.Job, clips[1]["job_id"]).status == "failed"                                   # the failed attempt stays on record


def test_production_renders_all_finish_before_any_scoring_starts(session, settings, factory, world):
    run = _started(session, settings, world)
    w = Worker(settings, factory, ask=ask)
    _drain(w, session)
    assess = session.query(models.Job).filter_by(kind="assess").all()
    assert assess and all(j.priority == 20 for j in assess)
    # claim order: a queued render goes before a queued assessment even if the assessment was queued first
    v = S.current_version(session, session.query(models.Clip).first().id)
    a = S.enqueue_assessment_job(session, version_id=v.id, priority=20)
    r = S.enqueue_job(session, kind="render_revision", resource="gpu", key="later-render", subject=("clip", "x"), payload={}, priority=10); session.commit()
    first = S.claim_next_job(session, settings, "w"); session.commit()
    assert first.id == r.id
