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
