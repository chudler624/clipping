"""Paid-promotion disclosure: the five requirements are kept apart, wording is never guessed, and Ready to Post stays blocked while anything is unknown."""
import pytest
from pathlib import Path
from backend import disclosure as D, models, packages as P, requirements as R, services as S
from conftest import good_checks

ASS = ("[V4+ Styles]\nStyle: Disclosure,Arial,38,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,1,0,0,0,100,100,0,0,1,3,0,7,90,90,236,1\n[Events]\n"
       "Dialogue: 2,0:00:00.00,0:00:%s,Disclosure,,0,0,0,,{\\fad(0,300)}%s\n")


def own(v, state="owner_confirmed"): return {"value": v, "state": state, "source": "test"}


@pytest.fixture
def tjr(session, seeded, settings):
    """A non-Serhant campaign whose brief says nothing about disclosure wording."""
    session.get(models.Campaign, "cmp_1").key = "tjr"; session.commit()
    R.add_version(session, "cmp_1", {"required_hashtags": own(["#TJR"]), "platforms": own(["TikTok", "Instagram", "YouTube"]),
                                     "watermark_rule": own({"default": "required", "platforms": {}, "evidence": []})}, actor="owner"); session.commit()     # these tests are about the disclosure, so the watermark rule is settled
    return seeded


def write_ass(settings, text="#ad", end="03.00"):
    (settings.versions_dir / "ver_v1" / "render.ass").write_text(ASS % (end, text), encoding="utf-8")


def choose(session, wording="ad", partner=None, secs=5.0, actor="owner"):
    R.add_version(session, "cmp_1", {"disclosure_wording": own({"wording": wording, "partner": partner, "overlay_seconds": secs})}, actor=actor); session.commit()


def test_accepted_wordings_follow_the_guide_and_partner_is_never_guessed():
    assert D.wording_text({"wording": "ad"}) == "#ad"
    assert D.wording_text({"wording": "paid_to_post"}) == "I was paid to post this"
    assert D.wording_text({"wording": "sponsored_by", "partner": "  Acme  Co "}) == "Sponsored by Acme Co"
    assert D.wording_text({"wording": "sponsored_by"}) is None and D.wording_text({"wording": "paid_partnership", "partner": ""}) is None
    with pytest.raises(ValueError, match="partner"):
        D.validate_choice({"wording": "paid_partnership"})


@pytest.mark.parametrize("bad", ["#collab", "sp", "#spon", "thanks_to", "partnership", None, "ad paid promotion"])
def test_wordings_the_guide_calls_non_compliant_are_refused(bad):
    with pytest.raises(ValueError):
        D.validate_choice({"wording": bad})


def test_overlay_length_is_bounded():
    for secs in (1.0, 11.0):
        with pytest.raises(ValueError):
            D.validate_choice({"wording": "ad", "overlay_seconds": secs})
    assert D.validate_choice({"wording": "ad"})["overlay_seconds"] == D.DEFAULT_OVERLAY_S


def test_the_owner_cannot_save_a_non_compliant_wording_as_a_requirement(session, tjr):
    with pytest.raises(ValueError):
        R.add_version(session, "cmp_1", {"disclosure_wording": own({"wording": "#collab"})}, actor="owner")


def test_unknown_wording_is_unknown_not_the_project_default(session, tjr):
    ch = D.current_choice(session, "cmp_1")
    assert ch["text"] is None and "will not guess" in ch["why"]
    pl = D.plan(session, "cmp_1", "TikTok")
    assert not pl["ready_to_plan"] and any("wording" in b for b in pl["blockers"])


def test_the_serhant_project_default_stays_for_serhant_and_is_labelled_not_a_campaign_rule(session, seeded):
    session.get(models.Campaign, "cmp_1").key = "serhant-insidedeal"; session.commit(); R.seed_reference(session, "cmp_1"); session.commit()
    ch = D.current_choice(session, "cmp_1")
    assert ch["text"] == "#ad" and ch["legacy"] and "not a campaign rule" in ch["source"]
    choose(session, "paid_to_post")
    assert D.current_choice(session, "cmp_1")["text"] == "I was paid to post this"                  # the explicit choice replaces the default


def test_plan_keeps_five_requirements_apart(session, tjr):
    choose(session, "ad")
    pl = D.plan(session, "cmp_1", "YouTube")
    comps = {c["id"]: c for c in pl["components"]}
    assert set(comps) == {"overlay", "caption", "native", "spoken", "thumbnail"}
    assert comps["overlay"]["requirement"] == "required" and comps["caption"]["requirement"] == "required"
    assert comps["spoken"]["requirement"] == "conditional" and comps["thumbnail"]["requirement"] == "conditional"
    assert "does not replace" in comps["native"]["note"] and "#TJR" in comps["caption"]["where"] and comps["native"]["status"] == "owner_must_confirm"
    assert "thumbnail" not in {c["id"] for c in D.plan(session, "cmp_1", "TikTok")["components"]}
    assert pl["ready_to_plan"]


def test_platform_the_campaign_does_not_list_is_a_blocker(session, tjr):
    R.add_version(session, "cmp_1", {"platforms": own(["TikTok"])}, actor="owner"); choose(session)
    assert any("not one of them" in b for b in D.plan(session, "cmp_1", "Instagram")["blockers"])


def test_caption_must_open_with_the_wording():
    assert D.caption_top_problem("#ad Headline #TJR", "#ad") is None
    assert D.caption_top_problem("  #AD Headline", "#ad") is None
    assert "must start" in D.caption_top_problem("Headline #TJR #ad", "#ad")                      # buried at the end
    assert D.caption_top_problem("anything", None)


def test_baked_overlay_is_read_from_the_renders_own_subtitle_record(session, tjr, settings):
    assert D.baked_overlay(settings.versions_dir / "ver_v1" / "clip.mp4") is None
    write_ass(settings, "#ad · paid promotion", "03.00")
    b = D.baked_overlay(settings.versions_dir / "ver_v1" / "clip.mp4")
    assert b["text"] == "#ad · paid promotion" and b["start_s"] == 0 and b["end_s"] == 3.0 and b["margin_v"] == 236 and b["font_size"] == 38


def approved(session, settings, seeded):
    S.record_checks(session, "ver_v1", good_checks(), sha256=seeded["v1"].sha256); S.decide(session, settings, "ver_v1", "approve"); session.commit()


def test_package_is_blocked_until_a_wording_is_chosen_then_ready_with_native_and_spoken_to_confirm(session, tjr, settings, seeded):
    approved(session, settings, seeded)
    p = P.create_package(session, settings, version_id="ver_v1", platform="Instagram", handle="@mypage"); session.commit()
    c = {x["id"]: x for x in P.checks(session, p.id)}
    assert c["disclosure.wording"]["status"] == "failed" and c["caption.disclosure_prefix"]["status"] == "failed"
    assert P.readiness(session, p.id)["ready"] is False and any("wording" in b.lower() for b in P.readiness(session, p.id)["blockers"])
    choose(session, "paid_partnership", "Acme")
    P.revalidate(session, p.id); session.commit()
    c = {x["id"]: x for x in P.checks(session, p.id)}
    assert c["disclosure.wording"]["status"] == "passed" and c["caption.disclosure_prefix"]["status"] == "failed"           # the old caption does not carry the new wording
    p2 = P.create_package(session, settings, version_id="ver_v1", platform="Instagram", handle="@second"); session.commit()
    assert p2.caption.startswith("Paid partnership with Acme ") and p2.caption.rstrip().endswith("#TJR")
    rd = P.readiness(session, p2.id)
    assert rd["ready"] is True and "manual.disclosure_native" in rd["to_confirm"] and "manual.disclosure_spoken" in rd["to_confirm"]
    P.confirm_manual(session, p2.id, "manual.disclosure_native", "Paid partnership label not offered on my account"); session.commit()
    assert "manual.disclosure_native" not in P.readiness(session, p2.id)["to_confirm"]


def test_baked_overlay_that_does_not_carry_the_wording_blocks(session, tjr, settings, seeded):
    approved(session, settings, seeded); choose(session, "paid_to_post"); write_ass(settings, "#ad · paid promotion")
    p = P.create_package(session, settings, version_id="ver_v1", platform="Instagram", handle="@mypage"); session.commit()
    c = {x["id"]: x for x in P.checks(session, p.id)}
    assert c["video.disclosure_overlay"]["status"] == "failed" and "paid to post" in c["video.disclosure_overlay"]["detail"]
    assert P.readiness(session, p.id)["ready"] is False


def test_overlay_too_short_or_late_blocks_and_a_good_one_passes(session, tjr, settings, seeded):
    approved(session, settings, seeded); choose(session, "ad", secs=3.0)
    write_ass(settings, "#ad", "01.50")
    p = P.create_package(session, settings, version_id="ver_v1", platform="Instagram", handle="@a"); session.commit()
    assert {x["id"]: x for x in P.checks(session, p.id)}["video.disclosure_overlay"]["status"] == "failed"
    write_ass(settings, "#ad", "04.00")
    P.revalidate(session, p.id); session.commit()
    c = {x["id"]: x for x in P.checks(session, p.id)}["video.disclosure_overlay"]
    assert c["status"] == "passed" and "not measured from pixels" in c["detail"]


def test_platform_not_in_the_campaign_rules_blocks_the_package(session, tjr, settings, seeded):
    approved(session, settings, seeded); choose(session)
    R.add_version(session, "cmp_1", {"platforms": own(["TikTok"])}, actor="owner"); session.commit()
    p = P.create_package(session, settings, version_id="ver_v1", platform="Instagram", handle="@a"); session.commit()
    assert {x["id"]: x for x in P.checks(session, p.id)}["disclosure.platform_allowed"]["status"] == "failed"


def test_preset_disclosure_block_is_rewritten_without_touching_other_keys():
    src = 'headline:\n  size: 60\ndisclosure:\n  enabled: true\n  text: "#ad · paid promotion"\n  seconds: 3.0\n  position_y: 0.123\ncaptions:\n  text: "keep me"\n  seconds: 9\n'
    out = D.apply_to_preset(src, "Sponsored by Acme", 5)
    assert 'text: "Sponsored by Acme"' in out and "seconds: 5\n" in out and 'text: "keep me"' in out and "seconds: 9" in out and "position_y: 0.123" in out
    with pytest.raises(ValueError):
        D.apply_to_preset("headline:\n  size: 1\n", "#ad", 3)


# ------------------------------------------------------------------ API + production
from fastapi.testclient import TestClient
from backend.main import create_app
from backend.security import COOKIE
H = {"x-clipops": "1"}


@pytest.fixture
def client(settings):
    a = create_app(settings)
    from conftest import seed_data
    with a.state.factory() as s:
        seed_data(s, settings); s.get(models.Campaign, "cmp_1").key = "tjr"; s.commit()
    c = TestClient(a, base_url="http://127.0.0.1:8765"); c.cookies.set(COOKIE, a.state.token)
    return c


def test_api_plan_and_choice(client):
    r = client.get("/api/campaigns/cmp_1/disclosure").json()
    assert r["choice"]["text"] is None and set(r["plans"]) == {"Instagram", "TikTok", "YouTube"} and "#collab" in r["not_accepted"]
    assert client.put("/api/campaigns/cmp_1/disclosure", headers=H, json={"wording": "#collab"}).status_code == 400
    assert client.put("/api/campaigns/cmp_1/disclosure", headers=H, json={"wording": "sponsored_by"}).json()["error"]["code"] == "bad_wording"
    ok = client.put("/api/campaigns/cmp_1/disclosure", headers=H, json={"wording": "sponsored_by", "partner": "Acme", "overlay_seconds": 4}).json()
    assert ok["choice"]["text"] == "Sponsored by Acme" and ok["choice"]["overlay_seconds"] == 4 and ok["plans"]["TikTok"]["ready_to_plan"]
    assert client.get("/api/campaigns/nope/disclosure").status_code == 404
    assert client.put("/api/campaigns/cmp_1/disclosure", json={"wording": "ad"}).status_code in (400, 403)      # needs the app's request header


def test_production_is_blocked_until_wording_is_chosen_and_the_preset_copy_carries_it(session, settings, seeded, tmp_path):
    from backend import production as PR
    r = PR.readiness(session, settings, "cmp_1", installed_models=["x"])
    assert not any("paid-promotion" in m for m in r["missing"])                     # unresolved wording is a publication warning, not a render blocker
    assert [w["label"] for w in r["warnings"] if w["id"] == "disclosure.wording"] == ["Disclosure confirmation needed"]
    choose(session, "advertisement", secs=6)
    assert not any(w["id"] == "disclosure.wording" for w in PR.readiness(session, settings, "cmp_1", installed_models=["x"])["warnings"])
    camp = session.get(models.Campaign, "cmp_1"); camp.key = PR.SERHANT_KEY; session.commit()
    src = session.get(models.Source, "src_1")
    before = PR.SERHANT_PRESET.read_bytes()
    PR.write_profile(session, settings, "run_0123456789", camp, src, {"duration_min_s": None, "duration_max_s": None, "direction": ""})
    import json
    prof = json.loads((settings.data_dir / "productions" / "run_0123456789" / "profile.json").read_text(encoding="utf-8"))
    derived = Path(prof["presets"]["serhant-v4"])
    assert derived != PR.SERHANT_PRESET and 'text: "Advertisement"' in derived.read_text(encoding="utf-8") and "seconds: 6" in derived.read_text(encoding="utf-8")
    assert PR.SERHANT_PRESET.read_bytes() == before                                           # the shared preset file is never edited


def test_safe_layout_moves_the_disclosure_up_and_larger_and_nothing_else():
    from engine_adapter import style as ST
    from engine_adapter import contract as CT
    src = 'disclosure:\n  enabled: true\n  text: "#ad"\n  seconds: 3.0\n  position_y: 0.123\n  font_size: 38\nheadline:\n  position_y: 0.150\n  font_size: 60\n'
    out, applied = ST.apply_style(src, D.DISCLOSURE_SAFE_STYLE)
    assert applied == {"disclosure_y": {"from": 0.123, "to": 0.093}, "disclosure_size": {"from": 38, "to": 44}}
    assert "position_y: 0.150" in out and "font_size: 60" in out
    assert CT.STYLE_BOUNDS["disclosure_y"] == (-4, 0) and CT.STYLE_BOUNDS["disclosure_size"] == (0, 3)         # it can only move up and grow, never hide


def test_the_safe_disclosure_position_clears_the_measured_headline_box():
    # measured on the real P03 export (1080x1920): headline box top 268 px; the old disclosure box spanned 224-286 px
    top_after = round(0.093 * 1920)
    box_h = 62 * 44 / 38
    assert top_after - 12 + box_h < 268 - 20 and top_after - 12 >= D.TOP_SAFE_MARGIN_PX


def test_a_disclosure_that_overlaps_the_headline_is_flagged_for_attention_not_a_blocker(session, tjr, settings, seeded):
    approved(session, settings, seeded); choose(session, "ad", secs=3.0)
    d = settings.versions_dir / "ver_v1"
    (d / "render.ass").write_text(ASS.replace(",236,1", ",236,1") % ("03.00", "#ad"), encoding="utf-8")
    (d / "clipper.effective.yaml").write_text("headline:\n  font_size: 60\n  position_y: 0.150\n", encoding="utf-8")
    p = P.create_package(session, settings, version_id="ver_v1", platform="Instagram", handle="@a"); session.commit()
    c = {x["id"]: x for x in P.checks(session, p.id)}["video.disclosure_overlay"]
    assert c["status"] == "requires_attention" and "overlaps the headline" in c["detail"]
    assert P.readiness(session, p.id)["ready"] is True                                        # shown to the owner; it does not stop a post by itself
    (d / "render.ass").write_text(ASS.replace(",236,1", ",192,1").replace("Disclosure,Arial,38", "Disclosure,Arial,44") % ("03.00", "#ad"), encoding="utf-8")
    P.revalidate(session, p.id); session.commit()
    assert {x["id"]: x for x in P.checks(session, p.id)}["video.disclosure_overlay"]["status"] == "passed"
