"""Posting packages: pinned to one approved version, file re-verified, wrong platform refused, no duplicates, honest technical vs manual checks."""
import pytest
from backend import models, packages as P, requirements as R, services as S
from conftest import good_checks


@pytest.fixture
def ready(session, seeded, settings):
    """P05 v1 verified and approved; the campaign is the Serhant reference (so the requirement values are known)."""
    camp = session.get(models.Campaign, "cmp_1"); camp.key = "serhant-insidedeal"; session.commit()
    R.seed_reference(session, "cmp_1"); session.commit()
    S.record_checks(session, "ver_v1", good_checks(), sha256=seeded["v1"].sha256)
    S.decide(session, settings, "ver_v1", "approve"); session.commit()
    return seeded


def test_cannot_package_an_unapproved_version(session, seeded, settings):
    S.record_checks(session, "ver_v1", good_checks(), sha256=seeded["v1"].sha256); session.commit()
    with pytest.raises(P.PackageError) as e:
        P.create_package(session, settings, version_id="ver_v1", platform="Instagram", handle="@mypage")
    assert e.value.code == "not_approved"


def test_package_is_pinned_to_the_exact_version_approval_file_and_requirements(session, ready, settings):
    p = P.create_package(session, settings, version_id="ver_v1", platform="Instagram", handle="@mypage"); session.commit()
    assert p.version_id == "ver_v1" and p.file_sha256 == ready["v1"].sha256 and p.approval_id and p.platform == "Instagram" and p.handle == "@mypage"
    assert p.requirement_version_id == R.current(session, "cmp_1").id and p.status == "ready"
    assert p.caption.startswith("#ad") and "#TheInsideDeal" in p.caption and "#SamSchneider" in p.caption and "The Inside Deal" in p.caption


def test_platform_without_a_rendered_export_is_rejected(session, ready, settings):
    for plat in ("TikTok", "YouTube"):
        with pytest.raises(P.PackageError) as e:
            P.create_package(session, settings, version_id="ver_v1", platform=plat, handle="@x")
        assert e.value.code == "no_export" and plat in e.value.message
    with pytest.raises(P.PackageError) as e:
        P.create_package(session, settings, version_id="ver_v1", platform="Myspace", handle="@x")
    assert e.value.code == "unknown_platform"


def test_duplicate_package_for_the_same_version_platform_and_handle_is_refused(session, ready, settings):
    p = P.create_package(session, settings, version_id="ver_v1", platform="Instagram", handle="@mypage"); session.commit()
    with pytest.raises(P.PackageError) as e:
        P.create_package(session, settings, version_id="ver_v1", platform="Instagram", handle="@mypage")
    assert e.value.code == "duplicate" and e.value.detail["package_id"] == p.id
    p2 = P.create_package(session, settings, version_id="ver_v1", platform="Instagram", handle="@otherpage"); session.commit()     # a different account is a different package
    assert p2.id != p.id


def test_a_changed_file_is_detected_at_creation_and_at_handoff(session, ready, settings):
    p = P.create_package(session, settings, version_id="ver_v1", platform="Instagram", handle="@mypage"); session.commit()
    assert P.reverify(session, p.id)["ok"] is True
    from pathlib import Path
    Path(ready["v1"].mp4_path).write_bytes(b"tampered"); session.commit()
    r = P.reverify(session, p.id); session.commit()
    assert r["ok"] is False and "no longer matches" in r["message"]
    assert P.readiness(session, p.id)["ready"] is False
    with pytest.raises(P.PackageError) as e:
        P.create_package(session, settings, version_id="ver_v1", platform="Instagram", handle="@new")
    assert e.value.code == "file_changed"


def test_technical_and_manual_checks_are_distinct_and_unknown_is_not_pass(session, ready, settings):
    p = P.create_package(session, settings, version_id="ver_v1", platform="Instagram", handle="@mypage"); session.commit()
    c = {x["id"]: x for x in P.checks(session, p.id)}
    assert c["file.hash_matches"]["kind"] == "technical" and c["file.hash_matches"]["status"] == "passed"
    assert c["caption.required_hashtags"]["status"] == "passed" and c["caption.credit"]["status"] == "passed"
    assert c["campaign.duration"]["status"] == "unknown"                                   # the brief states no duration: unknown, never an invented pass or fail
    assert c["video.disclosure_overlay"]["status"] == "unchecked"
    assert c["manual.source_authorized"]["kind"] == "manual" and c["manual.source_authorized"]["status"] == "unchecked"


def test_manual_confirmation_is_recorded_and_cannot_be_applied_to_technical_checks(session, ready, settings):
    p = P.create_package(session, settings, version_id="ver_v1", platform="Instagram", handle="@mypage"); session.commit()
    P.confirm_manual(session, p.id, "manual.source_authorized", note="from the brief"); session.commit()
    assert {x["id"]: x for x in P.checks(session, p.id)}["manual.source_authorized"]["status"] == "owner_confirmed"
    with pytest.raises(P.PackageError):
        P.confirm_manual(session, p.id, "file.hash_matches")


def test_caption_missing_a_required_hashtag_fails_and_blocks(session, ready, settings):
    p = P.create_package(session, settings, version_id="ver_v1", platform="Instagram", handle="@mypage", caption="#ad A caption with no hashtags at all. Credit: The Inside Deal"); session.commit()
    c = {x["id"]: x for x in P.checks(session, p.id)}
    assert c["caption.required_hashtags"]["status"] == "failed"
    r = P.readiness(session, p.id)
    assert r["ready"] is False and any("hashtag" in b.lower() for b in r["blockers"])


def test_the_owners_thirty_second_preference_is_not_a_campaign_rule(session, ready, settings):
    p = P.create_package(session, settings, version_id="ver_v1", platform="Instagram", handle="@mypage"); session.commit()
    c = {x["id"]: x for x in P.checks(session, p.id)}
    assert c["campaign.duration"]["status"] == "unknown" and "owner preference" not in c["campaign.duration"]["detail"].lower().replace("not a campaign rule", "")


def test_new_requirements_flag_the_package_for_revalidation_without_editing_it(session, ready, settings):
    p = P.create_package(session, settings, version_id="ver_v1", platform="Instagram", handle="@mypage"); session.commit()
    R.add_version(session, "cmp_1", {"duration_max_s": {"value": 60, "state": "owner_confirmed", "source": "brief v2"}}, actor="owner"); session.commit()
    session.expire_all()
    p = session.get(models.PostingPackage, p.id)
    assert p.needs_revalidation is True and p.caption.startswith("#ad")
    c = {x["id"]: x for x in P.checks(session, p.id)}
    assert c["campaign.requirements_current"]["status"] == "requires_attention" and P.readiness(session, p.id)["ready"] is False
    P.revalidate(session, p.id); session.commit()
    c = {x["id"]: x for x in P.checks(session, p.id)}
    assert c["campaign.requirements_current"]["status"] == "passed" and c["campaign.duration"]["status"] == "passed"
