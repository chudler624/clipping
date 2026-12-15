"""Ready to Post handoff: honest platform options, measured vs owner checks (including failed / not applicable), re-verification at handoff, audited caption edits,
explicit additional publications, withdrawal, posting instructions. Isolated test database; nothing is posted."""
from datetime import datetime, timedelta, timezone
import pytest
from backend import models, packages as P, publications as PB, requirements as R, services as S
from conftest import good_checks, make_mp4

POST = "https://www.instagram.com/reel/ABC123/"


def prep(session, seeded, settings, extra=None):
    session.get(models.Campaign, "cmp_1").key = "serhant-insidedeal"; session.get(models.Campaign, "cmp_1").url = "https://contentrewards.com/c/campaigns/0c325871-d6b5-48e5-a19b-1f8f75a4839c"; session.commit()
    R.seed_reference(session, "cmp_1")
    if extra:
        R.add_version(session, "cmp_1", extra, actor="owner"); session.commit()
    S.record_checks(session, "ver_v1", good_checks(), sha256=seeded["v1"].sha256)
    S.decide(session, settings, "ver_v1", "approve"); session.commit()


def make(session, settings, **kw):
    p = P.create_package(session, settings, version_id="ver_v1", platform="Instagram", handle=kw.pop("handle", "@mypage"), **kw)
    pub = PB.open_for_package(session, p.id); session.commit()
    return p, pub


def confirm_all(session, p):
    for c in [*P.MANUAL, *P.DISCLOSURE_MANUAL[:2]]:
        P.confirm_manual(session, p.id, c)
    session.commit()


def row(session, package_id, cid): return {r["id"]: r for r in P.checks(session, package_id)}.get(cid)


@pytest.fixture
def ready(session, seeded, settings):
    prep(session, seeded, settings)
    return seeded


# ------------------------------------------------------------------------------------------------------------- platform options
def test_platform_options_say_which_platforms_have_a_file_and_why_not(session, ready):
    opts = {o["platform"]: o for o in P.platform_options(session, "ver_v1")}
    assert opts["Instagram"]["available"] is True and opts["Instagram"]["reason"] == ""
    for plat in ("TikTok", "YouTube"):
        assert opts[plat]["available"] is False and "Instagram" in opts[plat]["reason"] and plat in opts[plat]["reason"]


def test_an_instagram_only_export_is_never_packaged_for_other_platforms(session, ready, settings):
    for plat in ("TikTok", "YouTube"):
        with pytest.raises(P.PackageError) as e:
            P.create_package(session, settings, version_id="ver_v1", platform=plat, handle="@mypage")
        assert e.value.code == "no_export"
    assert session.query(models.PostingPackage).count() == 0


# ------------------------------------------------------------------------------------------------------------- technical results shown at handoff
def test_the_engines_verification_results_appear_as_measured_checks_and_unmeasured_ones_say_so(session, ready, settings):
    p, _ = make(session, settings)
    assert row(session, p.id, "verify.media.format")["status"] == "passed" and row(session, p.id, "verify.file.gate")["status"] == "passed"
    assert row(session, p.id, "verify.duration.matches")["status"] == "unchecked"                   # not in this fixture's verification: shown as not measured, not as passed
    sync = row(session, p.id, "verify.av_sync")
    assert sync["status"] == "unknown" and "no separate" in sync["detail"].lower()                    # audio/video sync has no dedicated measurement: say so
    assert "33.0 s" in row(session, p.id, "verify.duration.actual")["detail"]


def test_a_failed_engine_check_blocks_the_handoff_after_revalidation(session, ready, settings):
    p, pub = make(session, settings); confirm_all(session, p)
    S.record_checks(session, "ver_v1", good_checks(**{"file.gate": "fail"}), sha256=ready["v1"].sha256); session.commit()
    P.reverify(session, p.id); session.commit()
    assert row(session, p.id, "verify.file.gate")["status"] == "failed"
    with pytest.raises(PB.PublicationError) as e:
        PB.mark_posted(session, pub.id, post_url=POST)
    assert e.value.code == "not_ready"


# ------------------------------------------------------------------------------------------------------------- approval and file integrity at handoff
def test_an_approval_withdrawn_after_packaging_blocks_the_handoff(session, ready, settings):
    p, pub = make(session, settings); confirm_all(session, p)
    S.decide(session, settings, "ver_v1", "reject"); session.commit()
    with pytest.raises(PB.PublicationError) as e:
        PB.mark_posted(session, pub.id, post_url=POST)
    assert e.value.code == "not_ready" and any("approval" in b for b in e.value.detail["blockers"])


def test_a_missing_file_blocks_the_handoff(session, ready, settings):
    from pathlib import Path
    p, pub = make(session, settings); confirm_all(session, p)
    Path(ready["v1"].mp4_path).unlink()
    r = P.reverify(session, p.id); session.commit()
    assert r["ok"] is False
    with pytest.raises(PB.PublicationError) as e:
        PB.mark_posted(session, pub.id, post_url=POST)
    assert e.value.code == "file_changed"


def test_a_new_render_never_inherits_approval_or_replaces_the_existing_package(session, ready, settings):
    p, _ = make(session, settings)
    sha = make_mp4(settings.versions_dir / "ver_v2" / "clip.mp4", b"a different render")
    spec = {**ready["spec"], "headline": "A different headline"}
    S.register_version(session, clip_id="clp_1", version_id="ver_v2", kind="revision", parent_version_id="ver_v1", spec=spec, preset="serhant-v4", profile="serhant-v35",
                       mp4_path=str(settings.versions_dir / "ver_v2" / "clip.mp4"), engine_dir=None, sha256=sha, nbytes=18, duration_s=31.0, source_start=0.0, source_end=31.0, meta={}); session.commit()
    with pytest.raises(P.PackageError) as e:
        P.create_package(session, settings, version_id="ver_v2", platform="Instagram", handle="@mypage")
    assert e.value.code == "not_approved"
    session.refresh(p); assert p.version_id == "ver_v1" and p.file_sha256 == ready["v1"].sha256 and p.status == "ready"


# ------------------------------------------------------------------------------------------------------------- owner checks: failed / not applicable
def test_an_owner_check_marked_failed_blocks_and_not_applicable_resolves(session, ready, settings):
    p, pub = make(session, settings)
    for c in [*P.MANUAL, *P.DISCLOSURE_MANUAL[:2]]:
        P.confirm_manual(session, p.id, c)
    P.set_manual(session, p.id, "manual.account_eligible", "failed", "This account has too few followers for the campaign"); session.commit()
    assert row(session, p.id, "manual.account_eligible")["status"] == "failed"
    r = P.readiness(session, p.id)
    assert r["ready"] is False and any("manual.account_eligible" in b for b in r["blockers"])
    with pytest.raises(PB.PublicationError) as e:
        PB.mark_posted(session, pub.id, post_url=POST)
    assert e.value.code == "not_ready"
    P.set_manual(session, p.id, "manual.account_eligible", "not_applicable", "The campaign has no account rule"); session.commit()
    r = P.readiness(session, p.id)
    assert r["ready"] is True and "manual.account_eligible" not in r["to_confirm"]
    PB.mark_posted(session, pub.id, post_url=POST); session.commit()


def test_set_manual_rejects_unknown_checks_and_statuses_and_never_touches_measured_checks(session, ready, settings):
    p, _ = make(session, settings)
    with pytest.raises(P.PackageError): P.set_manual(session, p.id, "file.hash_matches", "owner_confirmed")
    with pytest.raises(P.PackageError): P.set_manual(session, p.id, "manual.account_eligible", "passed")
    with pytest.raises(P.PackageError): P.set_manual(session, p.id, "manual.account_eligible", "failed", "")        # a failure needs its reason


def test_an_unconfirmed_owner_check_is_unchecked_never_passed(session, ready, settings):
    p, _ = make(session, settings)
    assert row(session, p.id, "manual.source_authorized")["status"] == "unchecked"
    assert "manual.source_authorized" in P.readiness(session, p.id)["to_confirm"]


def test_unknown_campaign_rules_stay_unknown_and_the_owners_length_preference_is_not_a_rule(session, ready, settings):
    p, _ = make(session, settings)
    d = row(session, p.id, "campaign.duration")
    assert d["status"] == "unknown" and "preference" in d["detail"].lower()


# ------------------------------------------------------------------------------------------------------------- caption editing
def test_a_caption_edit_is_audited_rechecked_and_asks_for_a_new_review(session, ready, settings):
    p, _ = make(session, settings); confirm_all(session, p)
    old = p.caption
    P.update_caption(session, p.id, "#ad My own take #TheInsideDeal #SamSchneider Credit: The Inside Deal", "shortened for the phone"); session.commit()
    session.refresh(p)
    assert p.caption.startswith("#ad My own take")
    assert row(session, p.id, "manual.caption_reviewed")["status"] == "unchecked"                  # the owner must read the new caption
    h = P.caption_history(session, p.id)
    assert h[-1]["old"] == old and h[-1]["new"] == p.caption and "phone" in h[-1]["reason"]


def test_an_edited_caption_missing_required_hashtags_fails_the_check_and_blocks(session, ready, settings):
    p, pub = make(session, settings); confirm_all(session, p)
    P.update_caption(session, p.id, "#ad just the headline", "test"); P.confirm_manual(session, p.id, "manual.caption_reviewed"); session.commit()
    assert row(session, p.id, "caption.required_hashtags")["status"] == "failed"
    assert P.readiness(session, p.id)["ready"] is False


def test_the_caption_cannot_be_changed_after_posting_and_must_have_a_length(session, ready, settings):
    p, pub = make(session, settings); confirm_all(session, p)
    with pytest.raises(P.PackageError): P.update_caption(session, p.id, "", "x")
    with pytest.raises(P.PackageError): P.update_caption(session, p.id, "x" * 2201, "x")
    PB.mark_posted(session, pub.id, post_url=POST); session.commit()
    with pytest.raises(P.PackageError) as e:
        P.update_caption(session, p.id, "#ad new", "too late")
    assert e.value.code == "locked"


# ------------------------------------------------------------------------------------------------------------- duplicates, additional publications, withdrawal
def test_an_additional_publication_needs_an_explicit_reason(session, ready, settings):
    p, _ = make(session, settings)
    with pytest.raises(P.PackageError) as e:
        P.create_package(session, settings, version_id="ver_v1", platform="Instagram", handle="@mypage")
    assert e.value.code == "duplicate"
    with pytest.raises(P.PackageError) as e:
        P.create_package(session, settings, version_id="ver_v1", platform="Instagram", handle="@mypage", additional=True, additional_reason="again")
    assert e.value.code == "reason_required"
    p2 = P.create_package(session, settings, version_id="ver_v1", platform="Instagram", handle="@mypage", additional=True, additional_reason="Re-posting after a week on purpose, owner decision"); session.commit()
    assert p2.copy_number == 2 and p2.id != p.id
    assert any(e.action == "package.additional_authorized" for e in session.query(models.AuditEvent).all())


def test_another_version_of_the_same_clip_for_the_same_account_is_flagged_as_a_duplicate(session, ready, settings):
    make(session, settings)
    sha = make_mp4(settings.versions_dir / "ver_v2" / "clip.mp4", b"second render")
    S.register_version(session, clip_id="clp_1", version_id="ver_v2", kind="revision", parent_version_id="ver_v1", spec={**ready["spec"], "headline": "Another"}, preset="serhant-v4", profile="serhant-v35",
                       mp4_path=str(settings.versions_dir / "ver_v2" / "clip.mp4"), engine_dir=None, sha256=sha, nbytes=13, duration_s=31.0, source_start=0.0, source_end=31.0, meta={})
    S.record_checks(session, "ver_v2", good_checks(), sha256=sha); S.decide(session, settings, "ver_v2", "approve"); session.commit()
    with pytest.raises(P.PackageError) as e:
        P.create_package(session, settings, version_id="ver_v2", platform="Instagram", handle="@mypage")
    assert e.value.code == "duplicate_clip"
    P.create_package(session, settings, version_id="ver_v2", platform="Instagram", handle="@other"); session.commit()            # a different account is a different publication


def test_withdrawing_a_package_frees_the_slot_for_a_corrected_one(session, ready, settings):
    p, pub = make(session, settings)
    PB.withdraw(session, pub.id, "wrong handle chosen"); session.commit()
    p2 = P.create_package(session, settings, version_id="ver_v1", platform="Instagram", handle="@mypage"); session.commit()
    assert p2.id != p.id and p2.status == "ready" and session.get(models.PostingPackage, p.id).status == "withdrawn"


# ------------------------------------------------------------------------------------------------------------- requirement versions
def test_new_confirmed_requirements_flag_the_package_and_keep_the_old_version(session, ready, settings):
    p, _ = make(session, settings)
    old_rv = p.requirement_version_id
    R.add_version(session, "cmp_1", {"required_hashtags": {"value": ["#TheInsideDeal", "#SamSchneider", "#NewTag"], "state": "owner_confirmed", "source": "updated brief"}}, actor="owner"); session.commit()
    session.refresh(p)
    assert p.requirement_version_id == old_rv and p.needs_revalidation is True                    # still pinned; flagged
    assert session.get(models.RequirementVersion, old_rv) is not None
    assert row(session, p.id, "campaign.requirements_current")["status"] == "requires_attention"
    assert P.readiness(session, p.id)["ready"] is False
    P.revalidate(session, p.id); session.commit()
    session.refresh(p); assert p.requirement_version_id != old_rv and p.needs_revalidation is False
    assert row(session, p.id, "caption.required_hashtags")["status"] == "failed"                  # the caption lacks the new tag, so revalidation caught it


def test_a_posted_publication_stays_pinned_when_requirements_change(session, ready, settings):
    p, pub = make(session, settings); confirm_all(session, p)
    PB.mark_posted(session, pub.id, post_url=POST); session.commit()
    old_rv = p.requirement_version_id
    R.add_version(session, "cmp_1", {"required_hashtags": {"value": ["#Other"], "state": "owner_confirmed", "source": "updated brief"}}, actor="owner"); session.commit()
    session.refresh(p)
    assert p.requirement_version_id == old_rv and session.get(models.Publication, pub.id).state == "posted"       # history is not declared invalid


# ------------------------------------------------------------------------------------------------------------- instructions
def test_posting_instructions_list_what_to_do_and_what_is_not_confirmed(session, ready, settings):
    p, _ = make(session, settings)
    t = P.posting_instructions(session, p.id)
    assert "@mypage" in t and "Instagram" in t and "#TheInsideDeal" in t and "The Inside Deal" in t
    assert "does not post" in t.lower() or "never posts" in t.lower()
    assert "submission window is not confirmed" in t.lower()                                       # the deadline is not invented
    assert "https://contentrewards.com/c/campaigns/0c325871" in t


def test_posting_instructions_state_a_confirmed_window_with_its_source(session, seeded, settings):
    prep(session, seeded, settings, extra={"submission_window_minutes": {"value": 30, "state": "owner_confirmed", "source": "Content Rewards policy, confirmed by owner"}})
    p, _ = make(session, settings)
    t = P.posting_instructions(session, p.id)
    assert "within 30 minutes of posting" in t and "Content Rewards policy" in t


# ------------------------------------------------------------------------------------------------------------- preview before creating
def test_the_preview_shows_the_caption_requirements_and_unknowns_before_a_package_exists(session, ready, settings):
    pv = P.preview(session, "ver_v1", "Instagram")
    assert pv["available"] is True and pv["caption"].startswith("#ad") and "#TheInsideDeal" in pv["caption"]
    by = {r["id"]: r for r in pv["requirements"]}
    assert by["required_hashtags"]["state"] == "owner_confirmed" and by["credit"]["value"] == "The Inside Deal"
    assert by["submission_window_minutes"]["state"] == "unknown" and by["submission_window_minutes"]["value"] is None          # not invented
    assert "Submission window after posting (min)" in pv["unconfirmed"]
    p, _ = make(session, settings)
    assert p.caption == pv["caption"]                                                                                          # the preview is exactly the suggestion the package gets
    assert session.query(models.PostingPackage).count() == 1                                                                   # previewing created nothing


def test_the_preview_for_an_unavailable_platform_says_why_and_offers_no_caption_as_a_deliverable(session, ready, settings):
    pv = P.preview(session, "ver_v1", "TikTok")
    assert pv["available"] is False and "no TikTok export" in pv["reason"]
