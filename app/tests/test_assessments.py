"""Assessments are version-specific, insert-only, keep history, never carry approval, and rank transparently."""
import json, subprocess
import pytest
from sqlalchemy import select
from backend import assessments as A, models as M, scoring as SC, services as S
from conftest import make_mp4, good_checks


def judge_top(inp):
    q = inp.lines[0]["text"].rstrip(".")
    return {k: {"score": 4, "quote": q, "why": "clear", "confidence": "high", "model": "fake:1b"} for k in SC.MODEL_ASPECTS}


def no_audio(_):
    return None


def test_assess_persists_a_version_specific_row(session, seeded, settings):
    a = A.assess_version(session, settings, "ver_v1", judge=judge_top, measure=no_audio); session.commit()
    assert a.version_id == "ver_v1" and a.file_sha256 == seeded["v1"].sha256 and a.rubric_version == "editorial-v1" and a.status == "provisional"
    v = A.view(A.latest(session, "ver_v1"))
    assert v["label"] == "Provisional score" and v["coverage"] == pytest.approx(v["assessed_max"] / 100) and {c["key"] for c in v["criteria"]} == set(SC.RUBRIC)


def test_reassessment_adds_a_row_and_preserves_history(session, seeded, settings):
    a1 = A.assess_version(session, settings, "ver_v1", judge=None, measure=no_audio); session.commit()
    first = (a1.id, a1.awarded, a1.criteria_json)
    a2 = A.assess_version(session, settings, "ver_v1", judge=judge_top, measure=no_audio); session.commit()
    rows = A.history(session, "clp_1")
    assert [r.id for r in rows] == [a1.id, a2.id] and rows[1].supersedes_id == a1.id
    assert (rows[0].id, rows[0].awarded, rows[0].criteria_json) == first and rows[1].awarded > rows[0].awarded


def test_assessments_are_insert_only(session, seeded, settings):
    a = A.assess_version(session, settings, "ver_v1", judge=None, measure=no_audio); session.commit()
    a.awarded = 99
    with pytest.raises(ValueError):
        session.commit()
    session.rollback()


def test_a_new_version_is_scored_on_its_own_and_has_no_inherited_approval(session, seeded, settings):
    S.record_checks(session, "ver_v1", good_checks(), sha256=seeded["v1"].sha256)
    S.decide(session, settings, "ver_v1", "approve"); session.commit()
    A.assess_version(session, settings, "ver_v1", judge=judge_top, measure=no_audio)
    p = settings.versions_dir / "ver_v2" / "clip.mp4"
    sha = make_mp4(p, b"second")
    S.register_version(session, clip_id="clp_1", version_id="ver_v2", kind="revision", parent_version_id="ver_v1", spec={**seeded["spec"], "headline": "Regret what you did"}, preset="serhant-v4", profile="serhant-v35",
                       mp4_path=str(p), engine_dir=None, sha256=sha, nbytes=6, duration_s=32.0, source_start=0.0, source_end=33.0, meta={}); session.commit()
    assert A.latest(session, "ver_v2") is None
    a2 = A.assess_version(session, settings, "ver_v2", judge=None, measure=no_audio); session.commit()
    assert a2.version_id == "ver_v2" and A.latest(session, "ver_v1").version_id == "ver_v1"
    assert S.approval_state(session, "ver_v2")["state"] != "approved"


def test_unavailable_model_still_assesses_the_measurable_parts(session, seeded, settings):
    def boom(inp): raise ConnectionError("down")
    a = A.assess_version(session, settings, "ver_v1", judge=boom, measure=no_audio)
    assert a.assessed_max > 0 and "unavailable" in a.method and a.status == "provisional"


def test_owner_check_adds_a_complete_assessment_without_touching_the_automatic_one(session, seeded, settings):
    auto = A.assess_version(session, settings, "ver_v1", judge=judge_top, measure=no_audio); session.commit()
    # make every measurable aspect assessed: good checks + audio measurement
    S.record_checks(session, "ver_v1", good_checks(**{"audio.loudness": "pass"}), sha256=seeded["v1"].sha256); session.commit()
    meas = lambda _: {"peak_db": -3.0, "true_peak_db": -1.5, "lufs": -14.0, "clipped_samples": 0}
    auto2 = A.assess_version(session, settings, "ver_v1", judge=judge_top, measure=meas); session.commit()
    chk = A.record_owner_check(session, settings, "ver_v1", "ok", "minor"); session.commit()
    assert chk.source == "owner_check" and chk.supersedes_id == auto2.id and auto2.status == "provisional"
    rows = A.history(session, "clp_1")
    assert len(rows) == 3 and rows[0].id == auto.id and A.latest(session, "ver_v1").id == chk.id
    asp = {a["key"]: a for c in json.loads(chk.criteria_json) for a in c["aspects"]}
    assert asp["caption_accuracy"]["awarded"] == 3 and asp["intelligibility"]["awarded"] == 1
    with pytest.raises(ValueError):
        A.record_owner_check(session, settings, "ver_v1", "great", "ok")


def test_rank_policy_unassessed_points_never_help_and_blocked_and_unscored_stay_visible():
    items = [{"code": "A", "assessment": {"awarded": 80.0}, "blocked": False}, {"code": "B", "assessment": {"awarded": 70.0}, "blocked": False}, {"code": "C", "assessment": None, "blocked": False},
             {"code": "D", "assessment": {"awarded": 99.0}, "blocked": True}, {"code": "E", "assessment": {"awarded": 85.0}, "blocked": False}]
    assert [i["code"] for i in sorted(items, key=A.rank_key)] == ["E", "A", "B", "C", "D"]


def test_audio_measure_reads_a_real_file(tmp_path):
    f = tmp_path / "t.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=3:sample_rate=48000", "-af", "volume=6dB", "-c:a", "aac", str(f)], check=True)
    m = A.audio_measure(f)
    assert m and m["clipped_samples"] == 0 and -20 < m["lufs"] < -12 and m["true_peak_db"] < -1
    loud = tmp_path / "l.wav"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=3:sample_rate=48000", "-af", "volume=30dB", "-c:a", "pcm_s16le", str(loud)], check=True)
    assert A.audio_measure(loud)["clipped_samples"] > 0


def test_a_story_version_is_verified_against_its_own_parent_frames_and_the_result_is_stored_with_that_assessment(session, seeded, settings):
    child = settings.versions_dir / "ver_s2" / "clip.mp4"
    sha = make_mp4(child)
    meta = {"story_edit": {"applied_edits": [{"edit_id": "e1", "technique_id": "stat_chip", "start_s": 2, "end_s": 4, "rationale": "r", "evidence": "q", "clearance": "ok", "verified": None}],
                           "audio_measurement": {"mix": {"ducking_db": 9.8, "music_below_dialogue_db": 17.9}}, "music_used": [{"asset_id": "a"}]}}
    S.register_version(session, clip_id="clp_1", version_id="ver_s2", kind="story_edit", parent_version_id="ver_v1", spec={**seeded["spec"], "story": {"x": 1}}, preset="serhant-v4",
                       profile="serhant-v35", mp4_path=str(child), engine_dir=None, sha256=sha, nbytes=9, duration_s=33.0, source_start=0.0, source_end=33.35, meta=meta)
    session.commit()
    seen = {}
    def verify(pm, cm, edits, dur):
        seen["args"] = (pm.name, cm.name)
        return {"method": "m", "edits": [{"edit_id": "e1", "technique_id": "stat_chip", "verified": True, "reason": "ok"}], "all_verified": True}
    a = A.assess_version(session, settings, "ver_s2", judge=None, measure=no_audio, verify=verify); session.commit()
    assert seen["args"] == ("clip.mp4", "clip.mp4")
    assert json.loads(a.flags_json)["edit_verification"]["all_verified"] is True
    crit = {x["key"]: x for c in json.loads(a.criteria_json) for x in c["aspects"]}
    assert crit["motivated_visuals"]["status"] == "assessed" and crit["mix"]["status"] == "assessed"
