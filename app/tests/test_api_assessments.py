"""Assessment API and ranked review queue, with the worker job in the loop (the local model is injected; real-model runs are in the e2e harness)."""
import json
import pytest
from fastapi.testclient import TestClient
from backend.main import create_app
from backend import models as M, scoring as SC, services as S
from backend.security import COOKIE
from backend.worker import Worker
from conftest import seed_data, good_checks, make_mp4

H = {"x-clipops": "1"}


@pytest.fixture
def app(settings):
    a = create_app(settings)
    with a.state.factory() as s:
        seed_data(s, settings)
        S.record_checks(s, "ver_v1", good_checks(), sha256=s.get(M.ClipVersion, "ver_v1").sha256)
        s.commit()
    return a


@pytest.fixture
def client(app):
    c = TestClient(app, base_url="http://127.0.0.1:8765")
    c.cookies.set(COOKIE, app.state.token)
    return c


def fake_chat(model, system, user, schema, **kw):
    return {k: {"score": 3, "quote": "regret the things I did than the things I never tried", "why": "clear", "confidence": "medium"} for k in SC.MODEL_ASPECTS}


def run_worker(app, settings):
    w = Worker(settings, app.state.factory, ask=fake_chat)
    while w.tick():
        pass


def test_unscored_clip_is_listed_without_an_invented_score(client):
    c = client.get("/api/clips").json()["clips"][0]
    assert c["assessment"] is None and c["blocked"] is False


def test_assess_runs_in_the_worker_and_the_queue_shows_the_persisted_score(app, client, settings, monkeypatch):
    monkeypatch.setattr("backend.assessments.audio_measure", lambda p: None)
    r = client.post("/api/versions/ver_v1/assess", headers=H)
    assert r.status_code == 200
    run_worker(app, settings)
    c = client.get("/api/clips").json()["clips"][0]
    a = c["assessment"]
    assert a["rubric_version"] == "editorial-v2" and a["status"] == "provisional" and 0 < a["coverage"] < 1 and a["label"] == "Provisional score"
    d = client.get("/api/versions/ver_v1/assessment").json()
    assert d["assessment"]["criteria"] and len(d["history"]) == 1 and "does not predict" in d["disclaimer"]


def test_assess_all_queues_only_unscored_current_versions(app, client, settings, monkeypatch):
    monkeypatch.setattr("backend.assessments.audio_measure", lambda p: None)
    assert client.post("/api/assessments/assess-all", headers=H).json()["queued"] == 1
    run_worker(app, settings)
    assert client.post("/api/assessments/assess-all", headers=H).json()["queued"] == 0


def test_owner_check_creates_a_new_row_and_keeps_history(app, client, settings, monkeypatch):
    monkeypatch.setattr("backend.assessments.audio_measure", lambda p: {"peak_db": -3, "true_peak_db": -1.5, "lufs": -14.0, "clipped_samples": 0})
    client.post("/api/versions/ver_v1/assess", headers=H); run_worker(app, settings)
    r = client.post("/api/versions/ver_v1/owner-check", json={"caption_accuracy": "ok", "intelligibility": "ok"}, headers=H)
    assert r.status_code == 200 and r.json()["assessment"]["source"] == "owner_check"
    assert len(client.get("/api/versions/ver_v1/assessment").json()["history"]) == 2
    assert client.post("/api/versions/ver_v1/owner-check", json={"caption_accuracy": "great", "intelligibility": "ok"}, headers=H).status_code == 400


def test_blocked_clip_stays_visible_and_sorts_last_even_with_a_high_score(app, client, settings, monkeypatch):
    monkeypatch.setattr("backend.assessments.audio_measure", lambda p: None)
    with app.state.factory() as s:                                    # a second clip with a mandatory failure
        s.add(M.Clip(id="clp_2", campaign_id="cmp_1", source_id="src_1", code="P09")); s.commit()
        p = settings.versions_dir / "ver_b" / "clip.mp4"
        sha = make_mp4(p, b"other")
        S.register_version(s, clip_id="clp_2", version_id="ver_b", kind="import", parent_version_id=None, spec={"start_k": 0, "end_k": 7, "payoff_k": 5, "headline": "Regret what you did", "emphasis": []},
                           preset="serhant-v4", profile="serhant-v35", mp4_path=str(p), engine_dir=None, sha256=sha, nbytes=5, duration_s=33.0, source_start=0.0, source_end=33.0, meta={})
        S.record_checks(s, "ver_b", good_checks(**{"watermark.present": "fail"}), sha256=sha); s.commit()
    client.post("/api/assessments/assess-all", headers=H); run_worker(app, settings)
    cl = client.get("/api/clips").json()["clips"]
    assert [c["code"] for c in cl] == ["P05", "P09"] and cl[1]["blocked"] and cl[1]["blocked_reasons"][0]["id"] == "watermark.present"
    assert cl[1]["assessment"]["awarded"] >= 1                          # scored, but not rescued by it
    asc = client.get("/api/clips?sort=score_asc").json()["clips"]
    assert {c["code"] for c in asc} == {"P05", "P09"}
    assert client.get("/api/clips?sort=nonsense").json()["sort"] == "score_desc"


def test_revision_requests_stored_by_older_versions_still_open(app, client):
    """Found by running the new UI over a copy of the owner's real database: interpretations stored by the first foundation build have no
    issues / pending / notes / operations lists, and the Review page crashed on them. Reads must fill the missing lists."""
    old = {"schema": 1, "instruction": "add ambient lofi background music", "interpreter": "rules", "status": "unsupported", "unsupported": [{"text": "music", "reason": "no"}], "blockers": [], "changes": [], "warnings": [],
           "questions": [], "preserved": [], "target": {}, "expected": None, "proposed_spec": None}
    with app.state.factory() as s:
        s.add(M.RevisionRequest(id="rev_old", clip_id="clp_1", base_version_id="ver_v1", instruction="add ambient lofi background music", interpretation_json=json.dumps(old), interpreter="rules", status="unsupported", spec_hash="x"))
        s.commit()
    i = next(r for r in client.get("/api/clips/clp_1").json()["revisions"] if r["id"] == "rev_old")["interpretation"]
    for k in ("operations", "issues", "pending", "notes", "changes", "warnings", "blockers", "questions", "preserved"):
        assert isinstance(i[k], list), k
