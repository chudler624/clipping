"""Watermark rule x version treatment x Ready to Post, the revision queue and the HTTP surface (acceptance matrix A-J at the package level). Isolated DB, no media rendering."""
import pytest
from fastapi.testclient import TestClient
from backend import models as M, packages as P, requirements as R, services as S, watermark as W
from backend.main import create_app
from backend.security import COOKIE
from conftest import seed_data, good_checks, make_mp4

H = {"x-clipops": "1"}


def own(v): return {"value": v, "state": "owner_confirmed", "source": "test"}


@pytest.fixture
def camp(session, settings, tmp_path):
    seed_data(session, settings)
    session.get(M.Campaign, "cmp_1").key = "acme"
    R.add_version(session, "cmp_1", {"required_hashtags": own(["#Acme"]), "platforms": own(["TikTok", "Instagram", "YouTube"]),
                                    "disclosure_wording": own({"wording": "ad", "partner": None, "overlay_seconds": 3.0})}, actor="owner")
    session.commit()
    png = tmp_path / "wm.png"; png.write_bytes(b"\x89PNG\r\n\x1a\nfake")
    return {"png": png}


def rule(session, value, state="owner_confirmed"):
    W.set_rule(session, "cmp_1", value, state=state, source="test"); session.commit()


def make_version(session, settings, vid, spec_extra, wm_status, wm_detail="x"):
    base = S.current_version(session, "clp_1")
    spec = {k: base.spec[k] for k in ("start_k", "end_k", "payoff_k", "emphasis")} | {"headline": f"h {vid}", **spec_extra}
    mp4 = settings.versions_dir / vid / "clip.mp4"
    sha = make_mp4(mp4, vid.encode())
    v = S.register_version(session, clip_id="clp_1", version_id=vid, kind="revision", parent_version_id=base.id, spec=spec, preset="serhant-v4", profile=base.spec["profile"],
                           mp4_path=str(mp4), engine_dir=None, sha256=sha, nbytes=9, duration_s=33.0, source_start=0.0, source_end=33.0, meta={})
    checks = [c for c in good_checks() if c["id"] != "watermark.present"]
    checks.append({"id": "watermark.present", "title": "wm", "severity": "mandatory" if wm_status in ("pass", "fail") else "advisory", "status": wm_status, "detail": wm_detail, "evidence": {}})
    S.record_checks(session, vid, checks, sha256=sha)
    S.decide(session, settings, vid, "approve"); session.commit()
    return v


def package(session, settings, vid, platform="Instagram", handle="@page"):
    p = P.create_package(session, settings, version_id=vid, platform=platform, handle=handle); session.commit()
    return p, P.readiness(session, p.id)


def blockers(r): return " | ".join(r["blockers"])


CLEAN = {"watermark": {"treatment": "none"}}
MARK = {"watermark": {"treatment": "mark", "platform": "Instagram", "asset_sha256": "a" * 64}}


def test_C_optional_clean_draft_is_ready_to_post_with_no_score_or_failure(session, settings, camp):
    rule(session, {"default": "optional"})
    make_version(session, settings, "ver_c", CLEAN, "not_applicable")
    p, r = package(session, settings, "ver_c")
    assert "watermark" not in blockers(r).lower(), blockers(r)
    row = {x["id"]: x for x in P.checks(session, p.id)}["watermark.present"]
    assert row["status"] == "passed" and "Watermark optional" in row["detail"]


def test_D_prohibited_clean_draft_is_ready_and_a_marked_one_is_blocked(session, settings, camp):
    rule(session, {"default": "prohibited"})
    make_version(session, settings, "ver_d", CLEAN, "not_applicable")
    _, r = package(session, settings, "ver_d")
    assert "watermark" not in blockers(r).lower()
    make_version(session, settings, "ver_dm", {**MARK, "headline": "x"}, "pass")
    _, r2 = package(session, settings, "ver_dm", handle="@other")
    assert "watermark" in blockers(r2).lower()


def test_B_required_but_clean_draft_blocks_with_watermark_needed(session, settings, camp):
    rule(session, {"default": "required"})
    make_version(session, settings, "ver_b", CLEAN, "not_applicable")
    _, r = package(session, settings, "ver_b")
    assert r["ready"] is False and "Watermark needed" in blockers(r)


def test_A_required_present_and_measured_passes(session, settings, camp):
    rule(session, {"default": "required"})
    make_version(session, settings, "ver_a", MARK, "pass")
    p, r = package(session, settings, "ver_a")
    assert "watermark" not in blockers(r).lower() and {x["id"]: x for x in P.checks(session, p.id)}["watermark.present"]["status"] == "passed"


def test_E_unknown_rule_blocks_ready_to_post_but_not_the_draft(session, settings, camp):
    make_version(session, settings, "ver_e", CLEAN, "not_applicable")
    _, r = package(session, settings, "ver_e")
    assert r["ready"] is False and "Check watermark rules" in blockers(r)


def test_G_wrong_platform_watermark_blocks_only_that_destination(session, settings, camp):
    rule(session, {"default": "required"})
    make_version(session, settings, "ver_g", MARK, "pass")
    _, ok = package(session, settings, "ver_g", "Instagram")
    assert "watermark" not in blockers(ok).lower()
    with pytest.raises(P.PackageError) as e:                           # a file with the Instagram mark cannot be packaged for TikTok at all
        package(session, settings, "ver_g", "TikTok")
    assert e.value.code == "no_export"


def test_a_clean_file_can_be_packaged_for_any_platform(session, settings, camp):
    rule(session, {"default": "optional"})
    make_version(session, settings, "ver_any", CLEAN, "not_applicable")
    for plat in ("TikTok", "YouTube"):
        p, r = package(session, settings, "ver_any", plat)
        assert "watermark" not in blockers(r).lower()
        assert {x["id"]: x for x in P.checks(session, p.id)}["export.platform_matches"]["status"] == "passed"


def test_H_unresolved_disclosure_is_independent_of_the_watermark(session, settings, camp):
    rule(session, {"default": "optional"})
    # the disclosure wording is chosen in the fixture; clearing the rule/wording interplay: remove the wording and the watermark row must stay green
    R.add_version(session, "cmp_1", {"disclosure_wording": {"value": None, "state": "unknown", "source": "cleared"}}, actor="owner"); session.commit()
    make_version(session, settings, "ver_h", CLEAN, "not_applicable")
    p, r = package(session, settings, "ver_h")
    assert r["ready"] is False and "wording" in blockers(r).lower() and "watermark" not in blockers(r).lower()


# ---- revisions: adding or removing a watermark is a NEW version, never an edit --------------------------------------------------------------------------------
def test_I_revision_queues_a_new_version_job_and_never_touches_the_approved_file(session, settings, camp):
    rule(session, {"default": "required"}); W.associate_asset(session, "cmp_1", "Instagram", str(camp["png"])); session.commit()
    v = make_version(session, settings, "ver_i", CLEAN, "not_applicable")
    before = (v.sha256, open(v.mp4_path, "rb").read())
    out = W.revise(session, "ver_i", "follow_rule"); session.commit()
    job = session.get(M.Job, out["job_id"])
    import json
    pl = json.loads(job.input_json)
    assert pl["spec"]["watermark"]["treatment"] == "mark" and pl["spec"]["watermark"]["asset_sha256"] and pl["base_version_id"] == "ver_i" and pl["version_id"] != "ver_i"
    assert S.approval_state(session, "ver_i")["state"] == "approved" and (v.sha256, open(v.mp4_path, "rb").read()) == before
    assert S.approval_state(session, pl["version_id"])["state"] != "approved" if session.get(M.ClipVersion, pl["version_id"]) else True


def test_revision_refusals_are_explicit(session, settings, camp):
    make_version(session, settings, "ver_r", CLEAN, "not_applicable")
    with pytest.raises(W.RevisionRefused) as e: W.revise(session, "ver_r", "mark")
    assert e.value.code == "no_asset"
    rule(session, {"default": "prohibited"}); W.associate_asset(session, "cmp_1", "Instagram", str(camp["png"])); session.commit()
    with pytest.raises(W.RevisionRefused) as e: W.revise(session, "ver_r", "mark")
    assert e.value.code == "prohibited"
    with pytest.raises(W.RevisionRefused) as e: W.revise(session, "ver_r", "none")
    assert e.value.code == "no_change"


def test_disclosure_revision_needs_a_chosen_wording(session, settings, camp):
    R.add_version(session, "cmp_1", {"disclosure_wording": {"value": None, "state": "unknown", "source": "cleared"}}, actor="owner"); session.commit()
    make_version(session, settings, "ver_x", {**CLEAN, "disclosure": {"overlay_text": None}}, "not_applicable")
    with pytest.raises(W.RevisionRefused) as e: W.revise_disclosure(session, "ver_x")
    assert e.value.code == "no_wording"
    R.add_version(session, "cmp_1", {"disclosure_wording": own({"wording": "ad", "partner": None, "overlay_seconds": 3.0})}, actor="owner"); session.commit()
    assert W.disclosure_state(session, session.get(M.ClipVersion, "ver_x"))["state"] == "needs_render"
    out = W.revise_disclosure(session, "ver_x"); session.commit()
    import json
    assert json.loads(session.get(M.Job, out["job_id"]).input_json)["spec"]["disclosure"]["overlay_text"]


# ---- HTTP -------------------------------------------------------------------------------------------------------------------------------------------------
@pytest.fixture
def client(settings, tmp_path):
    a = create_app(settings)
    with a.state.factory() as s:
        seed_data(s, settings)
        s.get(M.Campaign, "cmp_1").key = "acme"
        R.add_version(s, "cmp_1", {"required_hashtags": own(["#Acme"]), "disclosure_wording": own({"wording": "ad", "partner": None, "overlay_seconds": 3.0})}, actor="owner")
        s.commit()
    png = tmp_path / "wm.png"; png.write_bytes(b"\x89PNG\r\n\x1a\nfake")
    c = TestClient(a, base_url="http://127.0.0.1:8765"); c.cookies.set(COOKIE, a.state.token)
    c.png = png
    return c


def test_api_rule_asset_status_and_review_card(client, settings):
    r = client.get("/api/campaigns/cmp_1/watermark").json()
    assert r["campaign"]["label"] == "Check watermark rules" and any(w["id"] == "watermark.rules" for w in r["warnings"])
    assert client.put("/api/campaigns/cmp_1/watermark-rule", json={"default": "maybe"}, headers=H).status_code == 400
    r = client.put("/api/campaigns/cmp_1/watermark-rule", headers=H, json={"default": "required", "excerpt": "Watermark must be visible", "source": "brief section 3"}).json()
    assert r["campaign"]["state"] == "required" and r["campaign"]["label"] == "Watermark needed" and r["campaign"]["confirmed"] and r["campaign"]["evidence"][0]["excerpt"].startswith("Watermark")
    assert client.post("/api/campaigns/cmp_1/watermark-asset", headers=H, json={"platform": "Instagram", "path": "relative.png"}).status_code == 400
    r = client.post("/api/campaigns/cmp_1/watermark-asset", headers=H, json={"platform": "Instagram", "path": str(client.png)}).json()
    assert r["campaign"]["label"] == "Watermark required — asset available"
    with client.app.state.factory() as s:
        make_version(s, settings, "ver_api", CLEAN, "not_applicable")
    vs = client.get("/api/clips/clp_1").json()
    v = next(x for x in vs["versions"] if x["id"] == "ver_api")
    assert v["watermark"]["state"] == "expected_present" and v["watermark"]["ok"] is False and v["watermark"]["blocks_ready_to_post"] and v["watermark"]["label"] == "Watermark needed"
    q = client.post("/api/versions/ver_api/watermark-revision", headers=H, json={"treatment": "follow_rule"})
    assert q.status_code == 202 and q.json()["version_id"]
    assert client.post("/api/versions/ver_api/watermark-revision", headers=H, json={"treatment": "none"}).status_code == 409
