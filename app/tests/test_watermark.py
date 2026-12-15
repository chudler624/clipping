"""Optional watermarks: rule resolution with provenance, render treatment, per-version verification state, scoring and Ready-to-Post effects. Isolated DB, no media rendering."""
import json
import pytest
from backend import models as M, requirements as R, services as S, watermark as W, scoring as SC
from conftest import seed_data, good_checks


@pytest.fixture
def env(session, settings, tmp_path):
    seed_data(session, settings)
    png = tmp_path / "wm.png"; png.write_bytes(b"\x89PNG\r\n\x1a\nfake")
    return {"png": png}


def rule(session, value, state="owner_confirmed", source="owner read the brief"):
    W.set_rule(session, "cmp_1", value, state=state, source=source); session.commit()


def test_nothing_stated_is_unknown_never_optional(session, env):
    s = W.status(session, "cmp_1", "Instagram")
    assert s["state"] == "unknown" and s["label"] == "Check watermark rules" and s["needs_check"] and s["blocks_publication"]
    assert W.render_treatment(session, "cmp_1")["treatment"] == "none"


def test_an_existing_asset_is_not_a_requirement(session, env):
    W.associate_asset(session, "cmp_1", "Instagram", str(env["png"])); session.commit()
    s = W.status(session, "cmp_1", "Instagram")
    assert s["asset"]["available"] and s["state"] == "unknown"
    assert W.render_treatment(session, "cmp_1")["treatment"] == "none"


def test_A_required_with_asset_renders_the_mark(session, env):
    W.associate_asset(session, "cmp_1", "Instagram", str(env["png"]))
    rule(session, {"default": "required"})
    t = W.render_treatment(session, "cmp_1", "Instagram")
    assert t["treatment"] == "mark" and t["asset_path"] == str(env["png"].resolve()) and W.status(session, "cmp_1", "Instagram")["label"] == "Watermark required — asset available"
    assert W.spec_block(t)["treatment"] == "mark" and W.spec_block(t)["asset_sha256"]


def test_B_required_but_missing_asset_renders_clean_and_says_watermark_needed(session, env):
    rule(session, {"default": "required"})
    t = W.render_treatment(session, "cmp_1")
    s = W.status(session, "cmp_1", "Instagram")
    assert t["treatment"] == "none" and s["label"] == "Watermark needed" and s["blocks_publication"] and "still has to be added" in t["reason"]


def test_C_optional_is_a_clean_render_that_may_be_posted(session, env):
    rule(session, {"default": "optional"}, source="the brief says watermarks are not required")
    s = W.status(session, "cmp_1", "TikTok")
    assert s["state"] == "optional" and s["label"] == "Watermark optional" and not s["blocks_publication"]
    assert W.render_treatment(session, "cmp_1")["treatment"] == "none"


def test_extracted_optional_is_not_enough(session, env):
    rule(session, {"default": "optional"}, state="extracted")
    assert W.effective(session, "cmp_1")["state"] == "unknown"


def test_D_prohibited_adds_nothing_and_reads_as_permitted_clean(session, env):
    rule(session, {"default": "prohibited"})
    s = W.status(session, "cmp_1", "Instagram")
    assert s["state"] == "prohibited" and s["label"] == "No watermark permitted" and W.render_treatment(session, "cmp_1")["treatment"] == "none"


def test_stated_logos_not_allowed_is_prohibited_evidence(session, env):
    R.add_version(session, "cmp_1", {"logos_allowed": {"value": False, "state": "public_listing", "source": "campaign page"}}, actor="import"); session.commit()
    assert W.effective(session, "cmp_1")["state"] == "prohibited"


def test_E_conflict_between_required_and_prohibited_needs_the_owner(session, env):
    R.add_version(session, "cmp_1", {"logos_allowed": {"value": False, "state": "public_listing", "source": "page"},
                                     "watermark_handles": {"value": {"Instagram": "@x"}, "state": "public_listing", "source": "page"}}, actor="import"); session.commit()
    # public (unconfirmed) required + prohibited disagree
    e = W.effective(session, "cmp_1", "Instagram")
    assert e["state"] in ("unknown", "prohibited")           # handles are only legacy evidence when owner-confirmed
    rule(session, {"default": "required", "evidence": [{"state": "required", "scope": "all", "excerpt": "must carry watermark"}, {"state": "prohibited", "scope": "all", "excerpt": "no logos"}]},
         state="public_listing")
    e = W.effective(session, "cmp_1", "Instagram")
    assert e["state"] == "conflict" and e["conflicts"] and W.status(session, "cmp_1", "Instagram")["label"] == "Check watermark rules"
    rule(session, {"default": "required"})                   # the owner resolves it
    assert W.effective(session, "cmp_1", "Instagram")["state"] == "required" and W.effective(session, "cmp_1", "Instagram")["confirmed"]


def test_platform_specific_rule_only_binds_that_platform(session, env):
    rule(session, {"platforms": {"Instagram": "required", "TikTok": "prohibited"}})
    assert W.effective(session, "cmp_1", "Instagram")["state"] == "required"
    assert W.effective(session, "cmp_1", "TikTok")["state"] == "prohibited"
    assert W.effective(session, "cmp_1", "YouTube")["state"] == "unknown"


def test_import_cannot_overwrite_the_owners_rule(session, env):
    rule(session, {"default": "optional"})
    _, conflicts = R.add_version(session, "cmp_1", {"watermark_rule": {"value": {"default": "required", "platforms": {}, "evidence": []}, "state": "extracted", "source": "refresh"}}, actor="refresh")
    session.commit()
    assert W.effective(session, "cmp_1")["state"] == "optional" and conflicts


def test_invalid_rule_values_are_refused():
    with pytest.raises(ValueError):
        W.clean_rule({"default": "maybe"})
    with pytest.raises(ValueError):
        W.clean_rule({})


def _version(session, settings, spec_extra=None, vid="ver_w"):
    base = S.current_version(session, "clp_1")
    spec = {**{k: base.spec[k] for k in ("start_k", "end_k", "payoff_k", "headline", "emphasis")}, "headline": f"h {vid}", **(spec_extra or {})}
    mp4 = settings.versions_dir / vid / "clip.mp4"
    from conftest import make_mp4
    sha = make_mp4(mp4, vid.encode())
    v = S.register_version(session, clip_id="clp_1", version_id=vid, kind="revision", parent_version_id=base.id, spec=spec, preset="serhant-v4", profile=base.spec["profile"],
                           mp4_path=str(mp4), engine_dir=None, sha256=sha, nbytes=9, duration_s=33.0, source_start=0.0, source_end=33.0, meta={})
    session.commit()
    return v


def chk(**kw):
    return {k: {"status": v} for k, v in kw.items()}


def test_F_version_states(session, settings, env):
    clean = _version(session, settings, {"watermark": {"treatment": "none"}}, "ver_clean")
    # optional + clean -> not selected, ok
    rule(session, {"default": "optional"})
    st = W.version_state(session, clean, "Instagram", chk(**{"watermark.present": "not_applicable"}))
    assert st["state"] == "not_selected" and st["ok"] and not st["blocks"]
    # prohibited + clean -> expected absent, ok
    rule(session, {"default": "prohibited"})
    st = W.version_state(session, clean, "Instagram")
    assert st["state"] == "expected_absent" and st["ok"] and not st["blocks"]
    # required + clean -> needed, blocks
    rule(session, {"default": "required"})
    st = W.version_state(session, clean, "Instagram")
    assert st["state"] == "expected_present" and not st["ok"] and st["blocks"] and st["label"] == "Watermark needed"
    # unknown -> unresolved, blocks
    other = _version(session, settings, {"watermark": {"treatment": "none"}, "trim_start_s": 0.2}, "ver_clean2")
    assert W.version_state(session, other, "Instagram")["state"] == "expected_present"


def test_G_wrong_platform_mark_blocks_only_that_destination(session, settings, env):
    rule(session, {"default": "required"})
    v = _version(session, settings, {"watermark": {"treatment": "mark", "platform": "Instagram", "asset_sha256": "a" * 64}}, "ver_ig")
    ok = W.version_state(session, v, "Instagram", chk(**{"watermark.present": "pass"}))
    bad = W.version_state(session, v, "TikTok", chk(**{"watermark.present": "pass"}))
    assert ok["state"] == "expected_present" and ok["ok"] and not ok["blocks"]
    assert bad["state"] == "wrong_platform" and bad["blocks"]


def test_prohibited_but_present_blocks_publication(session, settings, env):
    rule(session, {"default": "prohibited"})
    v = _version(session, settings, {"watermark": {"treatment": "mark", "platform": "Instagram", "asset_sha256": "a" * 64}}, "ver_marked")
    st = W.version_state(session, v, "Instagram", chk(**{"watermark.present": "pass"}))
    assert not st["ok"] and st["blocks"]


def test_incorrect_asset_is_detected(session, settings, env):
    W.associate_asset(session, "cmp_1", "Instagram", str(env["png"])); rule(session, {"default": "required"})
    v = _version(session, settings, {"watermark": {"treatment": "mark", "platform": "Instagram", "asset_sha256": "b" * 64}}, "ver_old")
    assert W.version_state(session, v, "Instagram", chk(**{"watermark.present": "pass"}))["state"] == "incorrect_asset"


def test_a_historical_version_is_read_as_a_mark_render(session, settings, env):
    v = S.current_version(session, "clp_1")
    assert W.version_treatment(v)["treatment"] == "mark" and W.version_treatment(v)["legacy"]


def test_watermark_change_is_a_new_version_identity(session, settings, env):
    base = S.current_version(session, "clp_1")
    h0 = S.spec_hash(base.spec["profile"], base.spec["preset"], base.spec)
    h1 = S.spec_hash(base.spec["profile"], base.spec["preset"], {**base.spec, "watermark": {"treatment": "none"}})
    assert h0 != h1 and h0 == S.spec_hash(base.spec["profile"], base.spec["preset"], base.spec)


# ---- scoring: the editorial score never rewards presence and never double-deducts ---------------------------------------------------------------------------
def _inp(checks):
    return SC.ScoreInputs(lines=[{"k": 0, "start": 0, "end": 5, "speaker": "S1", "text": "hello there"}], headline="Hello", duration_s=30.0, checks=checks)


def _keys(res):
    return [a["key"] for c in res["criteria"] for a in c["aspects"]]


def test_scoring_has_no_watermark_aspect_so_nothing_is_earned_or_deducted_for_it():
    ok = SC.score(_inp([{"id": "watermark.present", "status": "pass", "detail": ""}]))
    na = SC.score(_inp([{"id": "watermark.present", "status": "not_applicable", "detail": "optional"}]))
    bad = SC.score(_inp([{"id": "watermark.present", "status": "fail", "detail": ""}]))
    assert "watermark" not in _keys(ok) and ok["awarded"] == na["awarded"] == bad["awarded"]      # a missing required mark is a compliance blocker (readiness), not a score deduction
    assert sum(a["max"] for c in ok["criteria"] for a in c["aspects"]) == 100
    assert SC.readiness([{"id": "watermark.present", "severity": "mandatory", "status": "fail", "title": "wm"}])["blocked"]


def test_rubric_is_versioned():
    assert SC.RUBRIC_VERSION == "editorial-v2" and SC.HISTORICAL_RUBRICS == ("editorial-v1",)
