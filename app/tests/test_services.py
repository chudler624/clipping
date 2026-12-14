"""Versioning, approvals and job lifecycle rules (isolated temp database and temp media)."""
import json
import pytest
from sqlalchemy.exc import SQLAlchemyError
from backend import models, services as S
from conftest import good_checks, make_mp4


def verify(session, version, checks=None):
    S.record_checks(session, version.id, checks or good_checks(), sha256=version.sha256)
    session.commit()


# ---------------------------------------------------------------- versions
def test_versions_are_insert_only(session, seeded):
    v = seeded["v1"]
    v.headline = "changed"
    with pytest.raises(ValueError):
        session.commit()
    session.rollback()
    with pytest.raises(ValueError):
        session.delete(session.get(models.ClipVersion, v.id)); session.commit()
    session.rollback()


def test_same_spec_cannot_create_a_second_version(session, seeded, settings):
    with pytest.raises(S.DuplicateVersion) as e:
        S.register_version(session, clip_id="clp_1", version_id="ver_dup", kind="revision", parent_version_id="ver_v1", spec=seeded["spec"], preset="serhant-v4",
                           profile="serhant-v35", mp4_path="x", engine_dir=None, sha256="a", nbytes=1, duration_s=1, source_start=0, source_end=1, meta={})
    assert e.value.existing_id == "ver_v1"


def test_new_version_gets_the_next_number_and_a_distinct_id(session, seeded, settings):
    spec2 = dict(seeded["spec"], headline="Regret what you didn't try")
    v2 = S.register_version(session, clip_id="clp_1", version_id="ver_v2", kind="revision", parent_version_id="ver_v1", spec=spec2, preset="serhant-v4",
                            profile="serhant-v35", mp4_path=str(settings.versions_dir / "ver_v2" / "clip.mp4"), engine_dir=None, sha256=make_mp4(settings.versions_dir / "ver_v2" / "clip.mp4", b"v2"),
                            nbytes=2, duration_s=33.0, source_start=0, source_end=33.35, meta={})
    session.commit()
    assert v2.number == 2 and v2.id != seeded["v1"].id and v2.parent_version_id == "ver_v1" and v2.sha256 != seeded["v1"].sha256
    assert S.current_version(session, "clp_1").id == "ver_v2"


# ---------------------------------------------------------------- approvals
def test_approval_requires_verification(session, seeded, settings):
    with pytest.raises(S.ApprovalBlocked) as e:
        S.decide(session, settings, "ver_v1", "approve")
    assert e.value.code == "not_verified"


def test_mandatory_failure_blocks_approval(session, seeded, settings):
    verify(session, seeded["v1"], good_checks(**{"watermark.present": "fail"}))
    with pytest.raises(S.ApprovalBlocked) as e:
        S.decide(session, settings, "ver_v1", "approve")
    assert e.value.code == "mandatory_failed" and "watermark.present" in e.value.detail["failed"]


def test_advisory_warning_needs_explicit_acknowledgement_then_is_recorded(session, seeded, settings):
    verify(session, seeded["v1"], good_checks(**{"duration.owner_preference": "warn"}))
    with pytest.raises(S.ApprovalBlocked) as e:
        S.decide(session, settings, "ver_v1", "approve")
    assert e.value.code == "acknowledgement_required" and e.value.detail["required"] == ["duration.owner_preference"]
    a = S.decide(session, settings, "ver_v1", "approve", acknowledged=["duration.owner_preference"], note="short on purpose")
    session.commit()
    assert a.decision == "approve" and json.loads(a.acknowledged_json) == ["duration.owner_preference"] and a.sha256 == seeded["v1"].sha256


def test_unchecked_and_passing_advisories_do_not_block(session, seeded, settings):
    verify(session, seeded["v1"])
    assert S.decide(session, settings, "ver_v1", "approve").decision == "approve"


def test_approval_is_bound_to_the_file_hash_on_disk(session, seeded, settings):
    verify(session, seeded["v1"])
    (settings.versions_dir / "ver_v1" / "clip.mp4").write_bytes(b"tampered")
    with pytest.raises(S.ApprovalBlocked) as e:
        S.decide(session, settings, "ver_v1", "approve")
    assert e.value.code == "file_changed"


def test_approval_does_not_transfer_to_a_new_version(session, seeded, settings):
    verify(session, seeded["v1"])
    S.decide(session, settings, "ver_v1", "approve"); session.commit()
    spec2 = dict(seeded["spec"], headline="Another")
    p = settings.versions_dir / "ver_v2" / "clip.mp4"
    S.register_version(session, clip_id="clp_1", version_id="ver_v2", kind="revision", parent_version_id="ver_v1", spec=spec2, preset="serhant-v4", profile="serhant-v35",
                       mp4_path=str(p), engine_dir=None, sha256=make_mp4(p, b"v2"), nbytes=2, duration_s=33, source_start=0, source_end=33.35, meta={}); session.commit()
    assert S.approval_state(session, "ver_v1")["state"] == "approved"
    assert S.approval_state(session, "ver_v2")["state"] == "undecided"
    with pytest.raises(S.ApprovalBlocked):
        S.decide(session, settings, "ver_v2", "approve")           # not verified yet, and v1's approval is irrelevant


def test_reject_and_defer_are_always_allowed_and_latest_decision_wins(session, seeded, settings):
    S.decide(session, settings, "ver_v1", "defer"); session.commit()
    assert S.approval_state(session, "ver_v1")["state"] == "deferred"
    S.decide(session, settings, "ver_v1", "reject", note="no"); session.commit()
    assert S.approval_state(session, "ver_v1")["state"] == "rejected"


def test_test_approvals_are_labelled_and_never_count_as_owner_approvals(session, seeded, settings):
    verify(session, seeded["v1"])
    a = S.decide(session, settings, "ver_v1", "approve", is_test=True); session.commit()
    st = S.approval_state(session, "ver_v1")
    assert a.is_test and st["state"] == "approved" and st["is_test"] is True
    assert S.owner_approved_count(session) == 0


def test_approval_rows_cannot_be_edited(session, seeded, settings):
    S.decide(session, settings, "ver_v1", "defer"); session.commit()
    a = session.query(models.Approval).one()
    a.decision = "approve"
    with pytest.raises(ValueError):
        session.commit()
    session.rollback()


def test_approving_says_nothing_about_publishing(session, seeded, settings):
    verify(session, seeded["v1"])
    S.decide(session, settings, "ver_v1", "approve"); session.commit()
    assert S.approval_state(session, "ver_v1")["published"] is False


# ---------------------------------------------------------------- revisions and jobs
def make_revision(session, settings, text='Change the headline to "Regret what you didn\'t try"'):
    r = S.create_revision(session, settings, clip_id="clp_1", base_version_id="ver_v1", instruction=text)
    session.commit()
    return r


def test_revision_is_interpreted_and_waits_for_confirmation(session, seeded, settings):
    r = make_revision(session, settings)
    assert r.status == "awaiting_confirmation" and json.loads(r.interpretation_json)["proposed_spec"]["headline"] == "Regret what you didn't try"
    assert session.query(models.Job).count() == 0               # nothing is queued before the owner confirms


def test_unsupported_revision_never_creates_a_job(session, seeded, settings):
    r = make_revision(session, settings, "add upbeat music")
    assert r.status == "unsupported"
    with pytest.raises(S.RevisionError):
        S.confirm_revision(session, settings, r.id)
    assert session.query(models.Job).count() == 0


def test_blocking_warning_cannot_be_confirmed(session, seeded, settings):
    r = make_revision(session, settings, "change the headline to 'Serhant raised $5 billion in 2019'")
    assert r.status == "awaiting_confirmation" and json.loads(r.interpretation_json)["blockers"]
    with pytest.raises(S.RevisionError) as e:
        S.confirm_revision(session, settings, r.id)
    assert e.value.code == "blocked"


def test_confirm_queues_exactly_one_render_job_even_if_confirmed_twice(session, seeded, settings):
    r = make_revision(session, settings)
    j1 = S.confirm_revision(session, settings, r.id); session.commit()
    j2 = S.confirm_revision(session, settings, r.id); session.commit()
    assert j1.id == j2.id and session.query(models.Job).count() == 1
    assert j1.kind == "render_revision" and j1.status == "queued" and j1.resource == "gpu"
    assert session.get(models.RevisionRequest, r.id).status == "queued"


def test_two_revisions_with_the_same_resulting_spec_share_one_job(session, seeded, settings):
    r1 = make_revision(session, settings); r2 = make_revision(session, settings)
    j1 = S.confirm_revision(session, settings, r1.id); session.commit()
    j2 = S.confirm_revision(session, settings, r2.id); session.commit()
    assert j1.id == j2.id


def test_revision_that_changes_nothing_is_reported_not_rendered(session, seeded, settings):
    r = make_revision(session, settings, 'Change the headline to "Regret what you did, not what you missed"')
    with pytest.raises(S.RevisionError) as e:
        S.confirm_revision(session, settings, r.id)
    assert e.value.code == "no_change"


def test_only_one_gpu_job_runs_at_a_time(session, seeded, settings):
    r1 = make_revision(session, settings); r2 = make_revision(session, settings, 'Change the headline to "Use your twenties"')
    S.confirm_revision(session, settings, r1.id); S.confirm_revision(session, settings, r2.id); session.commit()
    a = S.claim_next_job(session, settings, "w1"); session.commit()
    b = S.claim_next_job(session, settings, "w2"); session.commit()
    assert a is not None and a.status == "running" and a.attempts == 1 and b is None


def test_cpu_jobs_are_not_blocked_by_a_running_gpu_job(session, seeded, settings):
    r1 = make_revision(session, settings); S.confirm_revision(session, settings, r1.id); session.commit()
    S.claim_next_job(session, settings, "w1"); session.commit()
    S.enqueue_job(session, kind="verify_version", resource="cpu", key="verify:ver_v1", subject=("version", "ver_v1"), payload={"version_id": "ver_v1"}); session.commit()
    c = S.claim_next_job(session, settings, "w1"); session.commit()
    assert c is not None and c.kind == "verify_version"


def test_short_revision_jobs_run_before_queued_discovery_jobs(session, seeded, settings):
    S.enqueue_job(session, kind="discover", resource="gpu", key="discover:1", subject=("source", "src_1"), payload={}, priority=10)
    r = make_revision(session, settings); S.confirm_revision(session, settings, r.id); session.commit()
    assert S.claim_next_job(session, settings, "w1").kind == "render_revision"


def test_expired_lease_is_recovered_as_interrupted_and_requeued_once(session, seeded, settings):
    r = make_revision(session, settings); j = S.confirm_revision(session, settings, r.id); session.commit()
    S.claim_next_job(session, settings, "w1"); session.commit()
    j.lease_expires_at = models.now().replace(year=2000); session.commit()
    n = S.recover_interrupted(session, settings); session.commit()
    j = session.get(models.Job, j.id)
    assert n == 1 and j.status == "queued" and session.query(models.JobEvent).filter_by(job_id=j.id, kind="interrupted").count() == 1
    S.claim_next_job(session, settings, "w1"); session.commit()
    j.lease_expires_at = models.now().replace(year=2000); session.commit()
    S.recover_interrupted(session, settings); session.commit()
    assert session.get(models.Job, j.id).status == "failed"          # attempts exhausted: needs the owner, not an endless retry
    assert session.get(models.RevisionRequest, r.id).status == "failed"


def test_failed_job_does_not_create_a_version(session, seeded, settings):
    r = make_revision(session, settings); j = S.confirm_revision(session, settings, r.id); session.commit()
    S.claim_next_job(session, settings, "w1")
    S.fail_job(session, j.id, {"code": "engine_error", "message": "boom", "stage": "render"}); session.commit()
    assert session.query(models.ClipVersion).count() == 1
    assert session.get(models.RevisionRequest, r.id).status == "failed"
    assert json.loads(session.get(models.RevisionRequest, r.id).error_json)["code"] == "engine_error"


def test_comment_persistence_and_timeline_position(session, seeded):
    c = S.add_comment(session, "clp_1", "ver_v1", 4.2, None, "start here"); session.commit()
    assert [x.body for x in S.list_comments(session, "clp_1")] == ["start here"] and c.t_start == 4.2


def test_comment_must_belong_to_the_clip_and_be_within_duration(session, seeded):
    with pytest.raises(S.RevisionError):
        S.add_comment(session, "clp_1", "ver_v1", 999.0, None, "late")
    with pytest.raises(S.RevisionError):
        S.add_comment(session, "clp_1", "ver_v1", 1.0, None, "   ")
