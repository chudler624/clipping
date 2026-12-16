"""Worker against a fake adapter: version registration only after render + verification, failures, retries, original files untouched."""
import hashlib, json, sys
from pathlib import Path
import pytest
from backend import models, services as S
from backend.worker import Worker

FAKE = [sys.executable, str(Path(__file__).parent / "fake_adapter.py")]


@pytest.fixture
def worker(settings, factory):
    settings.adapter_cmd = FAKE
    return Worker(settings, factory)


def queue(session, settings, headline):
    r = S.create_revision(session, settings, clip_id="clp_1", base_version_id="ver_v1", instruction=f'Change the headline to "{headline}"')
    session.commit()
    S.confirm_revision(session, settings, r.id); session.commit()
    return r


def test_success_registers_a_new_verified_version_and_leaves_the_original_alone(session, seeded, settings, worker):
    orig = Path(seeded["v1"].mp4_path); before = hashlib.sha256(orig.read_bytes()).hexdigest()
    r = queue(session, settings, "Use your twenties")
    assert worker.tick() is True
    session.expire_all()
    rev = session.get(models.RevisionRequest, r.id)
    assert rev.status == "completed"
    v2 = session.get(models.ClipVersion, rev.result_version_id)
    assert v2.number == 2 and v2.parent_version_id == "ver_v1" and v2.headline == "Use your twenties" and Path(v2.mp4_path).parent == settings.versions_dir / v2.id
    assert hashlib.sha256(orig.read_bytes()).hexdigest() == before == seeded["v1"].sha256
    assert S.check_summary(S.latest_checks(session, v2.id))["approvable"] is True
    assert S.approval_state(session, v2.id)["state"] == "undecided"            # no inherited approval
    assert [e.kind for e in session.query(models.JobEvent).filter_by(job_id=rev.job_id)][:2] == ["queued", "started"]
    assert session.get(models.Job, rev.job_id).status == "succeeded"


def test_render_failure_creates_no_version_and_keeps_the_error(session, seeded, settings, worker):
    r = queue(session, settings, "failrender please")
    worker.tick(); session.expire_all()
    rev = session.get(models.RevisionRequest, r.id)
    assert rev.status == "failed" and json.loads(rev.error_json)["code"] == "engine_error"
    assert session.query(models.ClipVersion).count() == 1
    assert not any(p.name.startswith("ver_") and p.name != "ver_v1" for p in settings.versions_dir.iterdir())   # nothing half-finished is left in the library


def test_adapter_crash_is_a_failed_job_with_a_reason(session, seeded, settings, worker):
    r = queue(session, settings, "crash now")
    worker.tick(); session.expire_all()
    rev = session.get(models.RevisionRequest, r.id)
    assert rev.status == "failed" and json.loads(rev.error_json)["code"] == "adapter_no_result"
    assert session.query(models.ClipVersion).count() == 1
    assert any(settings.failed_dir.iterdir())                                      # the partial folder was kept for diagnosis


def test_version_with_a_failed_mandatory_check_is_registered_but_not_approvable(session, seeded, settings, worker):
    r = queue(session, settings, "badcheck headline")
    worker.tick(); session.expire_all()
    v2 = S.current_version(session, "clp_1")
    assert v2.number == 2 and S.check_summary(S.latest_checks(session, v2.id))["approvable"] is False
    with pytest.raises(S.ApprovalBlocked):
        S.decide(session, settings, v2.id, "approve")


def test_interrupted_job_is_retried_in_a_clean_folder(session, seeded, settings, worker):
    r = queue(session, settings, "Retry me")
    job = S.claim_next_job(session, settings, "dead-worker"); session.commit()      # a worker claims it and dies mid-render
    partial = settings.versions_dir / json.loads(job.input_json)["version_id"]
    partial.mkdir(parents=True); (partial / "half.bin").write_bytes(b"partial")
    job.lease_expires_at = models.now().replace(year=2001); session.commit()
    assert worker.tick() is True; session.expire_all()
    assert session.get(models.RevisionRequest, r.id).status == "completed"
    assert any("half.bin" in {c.name for c in d.iterdir()} for d in settings.failed_dir.iterdir())      # old partial quarantined, not reused
    assert session.get(models.Job, job.id).attempts == 2


def test_nothing_to_do_returns_false(worker):
    assert worker.tick() is False


def test_manual_reverify_passes_the_versions_watermark_and_disclosure_blocks(session, seeded, settings, worker):
    """Regression: `verify_version` omitted the watermark/disclosure blocks, so re-verifying a no-watermark (non-Serhant) version crashed in load_engine."""
    from conftest import make_mp4
    mp4 = settings.versions_dir / "ver_nowm" / "clip.mp4"
    sha = make_mp4(mp4, b"nowatermark")
    v = S.register_version(session, clip_id="clp_1", version_id="ver_nowm", kind="production", parent_version_id=None,
                           spec={**seeded["spec"], "watermark": {"treatment": "none"}, "disclosure": {"overlay_text": None}}, preset="serhant-v4", profile="serhant-v35",
                           mp4_path=str(mp4), engine_dir=None, sha256=sha, nbytes=11, duration_s=33.0, source_start=0.0, source_end=33.35, meta={})
    session.commit()
    j = S.enqueue_job(session, kind="verify_version", resource="cpu", key="verify:t:1", subject=("version", v.id), payload={"version_id": v.id})
    session.commit()
    assert worker.tick() is True
    session.expire_all()
    assert session.get(models.Job, j.id).status == "succeeded"
    seen = json.loads(next((settings.work_dir / "verify").glob(f"{v.id}-*.json")).read_text())["expected"]
    assert seen["watermark"] == {"treatment": "none"} and seen["disclosure"] == {"overlay_text": None}


def test_manual_reverify_of_a_version_without_those_blocks_is_unchanged(session, seeded, settings, worker):
    v = seeded["v1"]
    j = S.enqueue_job(session, kind="verify_version", resource="cpu", key="verify:t:2", subject=("version", v.id), payload={"version_id": v.id})
    session.commit()
    assert worker.tick() is True
    session.expire_all()
    seen = json.loads(next((settings.work_dir / "verify").glob(f"{v.id}-*.json")).read_text())["expected"]
    assert "watermark" not in seen and "disclosure" not in seen
