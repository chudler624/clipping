"""Persisting and reading editorial assessments (see scoring.py for the rubric and what each status means).

An assessment belongs to one exact version and file hash and one rubric version. Rows are insert-only: reassessing or recording an owner check adds a row; earlier rows,
their evidence and their rubric versions stay as they were. A new version of a clip is assessed on its own and never inherits a score (or an approval)."""
from __future__ import annotations
import json, re, subprocess
from pathlib import Path
from sqlalchemy import select
from . import models as M, scoring as SC, services as S, story_verify as SV
from .settings import Settings


def audio_measure(mp4: str | Path) -> dict | None:
    """Peak, clipped samples and loudness of the real file (ffmpeg astats + ebur128). A measurement, not a listening test."""
    try:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(mp4), "-vn", "-af", "astats=measure_perchannel=none:measure_overall=Peak_level+Peak_count+Number_of_samples,ebur128=peak=true",
                            "-f", "null", "-"], capture_output=True, text=True, timeout=180)
    except Exception:
        return None
    t = r.stderr
    def grab(pat):
        m = re.findall(pat, t)
        return float(m[-1]) if m else None
    peak_level = grab(r"Peak level dB:\s*(-?[\d.]+|-?inf)")
    n_samples = grab(r"Number of samples:\s*(\d+)")
    peak_count = grab(r"Peak count:\s*(\d+)")
    lufs = grab(r"\bI:\s*(-?[\d.]+)\s*LUFS")
    tp = grab(r"Peak:\s*(-?[\d.]+)\s*dBFS")
    if lufs is None and peak_level is None:
        return None
    clipped = int(peak_count) if (peak_count and peak_level is not None and peak_level >= -0.05) else 0
    return {"peak_db": peak_level, "true_peak_db": tp, "lufs": lufs, "clipped_samples": clipped, "samples": int(n_samples) if n_samples else None, "tool": "ffmpeg astats+ebur128"}


def clip_lines(session, version: M.ClipVersion) -> list[dict]:
    clip = session.get(M.Clip, version.clip_id)
    spec = version.spec
    return [l for l in S.transcript(session, clip.source_id) if spec["start_k"] <= l["k"] <= spec["end_k"]]


def latest_human(session, version_id: str) -> dict | None:
    row = session.execute(select(M.Assessment).where(M.Assessment.version_id == version_id, M.Assessment.source == "owner_check").order_by(M.Assessment.created_at.desc(), M.Assessment.id.desc())).scalars().first()
    if not row:
        return None
    flags = json.loads(row.flags_json or "{}")
    return flags.get("human")


def parent_mp4(session, v: M.ClipVersion) -> Path | None:
    p = session.get(M.ClipVersion, v.parent_version_id) if v.parent_version_id else None
    return Path(p.mp4_path) if p and p.mp4_path and Path(p.mp4_path).exists() else None


def build_inputs(session, settings: Settings, v: M.ClipVersion, audio: dict | None, human: dict | None, verification: dict | None = None) -> SC.ScoreInputs:
    checks = [{"id": r.check_id, "title": r.title, "severity": r.severity, "status": r.status, "detail": r.detail, "evidence": json.loads(r.evidence_json or "{}")} for r in S.latest_checks(session, v.id)]
    meta = v.meta
    se = meta.get("story_edit") or {}
    mix = (se.get("audio_measurement") or {}).get("mix")                    # measured when the version was rendered: the music's own stem against the dialogue
    audio = {**(audio or {}), "mix": mix} if mix else audio
    return SC.ScoreInputs(lines=clip_lines(session, v), headline=v.headline, duration_s=v.duration_s, checks=checks, prefs=settings.owner_prefs, audio=audio,
                          edits=SV.annotate(se.get("applied_edits", []), verification), music_used=bool(se.get("music_used")), human=human)


def _store(session, v: M.ClipVersion, res: dict, source: str, method: str, flags: dict, supersedes: str | None) -> M.Assessment:
    a = M.Assessment(id=S.new_id("asm"), clip_id=v.clip_id, version_id=v.id, file_sha256=v.sha256, rubric_version=res["rubric_version"], source=source, method=method, awarded=res["awarded"],
                     assessed_max=res["assessed_max"], coverage=res["coverage"], status=res["status"], normalized=res["normalized_estimate"], criteria_json=S.canon(res["criteria"]),
                     missing_json=S.canon(res["missing"]), flags_json=S.canon(flags), supersedes_id=supersedes)
    session.add(a)
    S.audit(session, "assessment.recorded", "version", v.id, {"assessment_id": a.id, "rubric": a.rubric_version, "awarded": a.awarded, "coverage": a.coverage, "source": source})
    session.flush()
    return a


def assess_version(session, settings: Settings, version_id: str, judge=None, measure=audio_measure, verify=SV.verify_edits) -> M.Assessment:
    """Assess the exact file registered for ``version_id``. ``judge(inputs) -> aspect dict | None`` is the local model; without it the model aspects stay unassessed."""
    v = session.get(M.ClipVersion, version_id)
    audio = measure(v.mp4_path) if (measure and Path(v.mp4_path).exists()) else None
    human = latest_human(session, version_id)
    verification = None
    edits = ((v.meta.get("story_edit") or {}).get("applied_edits")) or []
    pm = parent_mp4(session, v)
    if verify and edits and pm and Path(v.mp4_path).exists():
        verification = verify(pm, Path(v.mp4_path), edits, v.duration_s)           # this version's own frames against its own clean parent
    inp = build_inputs(session, settings, v, audio, human, verification)
    judged, note = None, "no local model available"
    if judge:
        try:
            judged = judge(inp)
            note = "local model judgement for the hook, payoff, context and headline aspects"
        except Exception as e:                                   # the model being down must not stop the measurable parts from being assessed
            note = f"local model unavailable ({type(e).__name__}); its aspects are not assessed"
    res = SC.score(inp, judged)
    prev = session.execute(select(M.Assessment).where(M.Assessment.version_id == version_id).order_by(M.Assessment.created_at.desc(), M.Assessment.id.desc())).scalars().first()
    flags = {"audio": audio, "human": human, "edit_verification": verification, "model_note": note, "advisory_flags": [c["id"] for c in inp.checks if c["severity"] == "advisory" and c["status"] == "warn"],
             "mandatory_failed": [c["id"] for c in inp.checks if c["severity"] == "mandatory" and c["status"] == "fail"]}
    return _store(session, v, res, "auto", f"rules + {note}", flags, prev.id if prev else None)


def record_owner_check(session, settings: Settings, version_id: str, caption_accuracy: str, intelligibility: str) -> M.Assessment:
    """The owner checked what only a person can: caption wording and spoken-word clarity. Adds a new assessment row built from the newest automatic one."""
    for val in (caption_accuracy, intelligibility):
        if val not in SC.HUMAN_VALUE:
            raise ValueError("each check must be ok, minor or fail")
    v = session.get(M.ClipVersion, version_id)
    prev = latest(session, version_id)
    if not prev:
        raise ValueError("assess this version first")
    old = json.loads(prev.criteria_json)
    judged = {}
    for c in old:
        for a in c["aspects"]:
            if a["key"] in SC.MODEL_ASPECTS and a["status"] == "assessed":
                judged[a["key"]] = {"score": round(a["awarded"] / a["max"] * 4), "quote": (a["evidence"] or [""])[0], "why": a["explanation"], "confidence": a["confidence"], "model": a["method"]}
    audio = json.loads(prev.flags_json or "{}").get("audio")
    verification = json.loads(prev.flags_json or "{}").get("edit_verification")
    human = {"caption_accuracy": caption_accuracy, "intelligibility": intelligibility}
    inp = build_inputs(session, settings, v, audio, human, verification)
    res = SC.score(inp, judged or None)
    # model aspects are carried over exactly as first assessed (their quotes were verified then); they are not re-judged here
    flags = {"audio": audio, "human": human, "edit_verification": verification, "model_note": "owner check on top of the previous assessment", "advisory_flags": json.loads(prev.flags_json or "{}").get("advisory_flags", []),
             "mandatory_failed": json.loads(prev.flags_json or "{}").get("mandatory_failed", [])}
    return _store(session, v, res, "owner_check", "rules + carried-over model judgement + owner check", flags, prev.id)


def latest(session, version_id: str) -> M.Assessment | None:
    return session.execute(select(M.Assessment).where(M.Assessment.version_id == version_id).order_by(M.Assessment.created_at.desc(), M.Assessment.id.desc())).scalars().first()


def history(session, clip_id: str) -> list[M.Assessment]:
    return list(session.execute(select(M.Assessment).where(M.Assessment.clip_id == clip_id).order_by(M.Assessment.created_at, M.Assessment.id)).scalars())


def view(a: M.Assessment | None, *, detail: bool = True) -> dict | None:
    if a is None:
        return None
    d = {"id": a.id, "version_id": a.version_id, "file_sha256": a.file_sha256, "rubric_version": a.rubric_version, "source": a.source, "method": a.method, "awarded": a.awarded,
         "assessed_max": a.assessed_max, "coverage": a.coverage, "status": a.status, "normalized_estimate": a.normalized, "created_at": a.created_at.isoformat(),
         "label": ("Score" if a.status == "complete" else "Provisional score")}
    if detail:
        d.update(criteria=json.loads(a.criteria_json), missing=json.loads(a.missing_json or "[]"), flags=json.loads(a.flags_json or "{}"))
    return d


def rank_key(item: dict):
    """Default order (highest points first). Unassessed points count as 0 for ordering only, so a partly assessed clip can never outrank a fully assessed one of equal quality; reviewable
    (not blocked) clips first, then clips with no score, then blocked clips, which stay visible in their own group."""
    a = item.get("assessment")
    group = 2 if item.get("blocked") else (1 if not a else 0)
    return (group, -(a["awarded"] if a else 0), item.get("code", ""))
