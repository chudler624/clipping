"""Library: every clip and every version from awaiting review onward, with honest statuses, filters, and no inherited approval."""
import pytest
from backend import library as L, models, services as S
from conftest import make_mp4, good_checks


def approve(session, settings, vid, test=False):
    v = session.get(models.ClipVersion, vid)
    S.record_checks(session, vid, good_checks(), sha256=v.sha256)
    S.decide(session, settings, vid, "approve", is_test=test); session.commit()


def add_v2(session, settings):
    p = settings.versions_dir / "ver_v2" / "clip.mp4"
    sha = make_mp4(p, b"second")
    S.register_version(session, clip_id="clp_1", version_id="ver_v2", kind="revision", parent_version_id="ver_v1", spec={"start_k": 0, "end_k": 7, "payoff_k": 5, "headline": "A new line", "emphasis": []},
                       preset="serhant-v4", profile="serhant-v35", mp4_path=str(p), engine_dir=None, sha256=sha, nbytes=6, duration_s=32.0, source_start=0.0, source_end=33.0, meta={})
    session.commit()


def test_unreviewed_clip_is_listed_as_awaiting_review(session, seeded):
    items = L.library(session)["items"]
    assert len(items) == 1 and items[0]["status"] == "awaiting_review" and items[0]["campaign"]["name"] == "Test campaign"
    assert items[0]["current"]["media_url"] == "/media/versions/ver_v1" and items[0]["approved_versions"] == []


def test_approved_clip_is_in_the_approved_filter(session, seeded, settings):
    approve(session, settings, "ver_v1")
    assert [i["code"] for i in L.library(session, status="approved")["items"]] == ["P05"]
    assert L.library(session, status="awaiting_review")["items"] == []


def test_a_revised_version_does_not_inherit_the_approval(session, seeded, settings):
    approve(session, settings, "ver_v1"); add_v2(session, settings)
    it = L.library(session)["items"][0]
    assert it["status"] == "revised" and it["current"]["number"] == 2 and it["current"]["approval"]["state"] == "undecided"
    assert [v["number"] for v in it["approved_versions"]] == [1]                       # v1 stays approved and reachable
    assert [v["number"] for v in it["versions"]] == [1, 2] and [v["approval"]["state"] for v in it["versions"]] == ["approved", "undecided"]


def test_test_approvals_are_labelled_not_counted_as_owner_approvals(session, seeded, settings):
    approve(session, settings, "ver_v1", test=True)
    it = L.library(session)["items"][0]
    assert it["status"] == "approved" and it["approved_versions"][0]["is_test"] is True and it["owner_approved"] is False


def test_search_matches_code_headline_and_campaign(session, seeded):
    assert len(L.library(session, q="regret")["items"]) == 1 and len(L.library(session, q="p05")["items"]) == 1 and len(L.library(session, q="test camp")["items"]) == 1
    assert L.library(session, q="nothing like this")["items"] == []


def test_filters_by_campaign_and_counts(session, seeded):
    out = L.library(session, campaign_id="cmp_other")
    assert out["items"] == [] and out["counts"]["all"] == 1 and out["counts"]["awaiting_review"] == 1


def test_library_status_follows_the_furthest_publication_but_versions_keep_their_own(session, seeded, settings):
    from backend import packages as P, publications as PB, requirements as R
    session.get(models.Campaign, "cmp_1").key = "serhant-insidedeal"; session.commit(); R.seed_reference(session, "cmp_1")
    approve(session, settings, "ver_v1")
    pkg = P.create_package(session, settings, version_id="ver_v1", platform="Instagram", handle="@mypage"); pub = PB.open_for_package(session, pkg.id); session.commit()
    it = L.library(session)["items"][0]
    assert it["status"] == "ready_to_post" and it["versions"][0]["publications"][0]["state"] == "ready"
    for c in [*P.MANUAL, *P.DISCLOSURE_MANUAL[:2]]: P.confirm_manual(session, pkg.id, c)
    PB.mark_posted(session, pub.id, post_url="https://www.instagram.com/reel/A/"); PB.mark_submitted(session, pub.id); PB.decide(session, pub.id, "accepted"); PB.mark_paid(session, pub.id, 500); session.commit()
    assert L.library(session, status="paid")["items"][0]["status_label"] == "Paid"
    add_v2(session, settings); session.expire_all()
    it = L.library(session)["items"][0]
    assert [v["publications"] for v in it["versions"]][1] == [] and it["current"]["number"] == 2          # the revised version carries nothing over
