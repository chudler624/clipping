"""Import the existing v35 Serhant production clips as version 1 of each clip. Read-only on runs/: files are referenced, never moved or edited.
No production state, approval, comment or metric is invented: imported clips start undecided with no comments."""
from __future__ import annotations
import json, subprocess
from pathlib import Path
from sqlalchemy import select
from . import models as M, services as S
from .db import session_scope
from .settings import PROJECT_ROOT, Settings

PROFILE = "serhant-v35"
PRESET = "serhant-v4"
PROD = PROJECT_ROOT / "runs" / "v35" / "prod"
CAMPAIGN_JSON = PROJECT_ROOT / "campaigns" / "serhant-insidedeal" / "manifest" / "campaign.json"


def load_profile_json(settings: Settings) -> dict:
    out = settings.work_dir / "serhant-profile.json"
    cmd = [*settings.adapter_command(), "sentences", "--storage-root", str(settings.data_dir), "--profile", PROFILE, "--out", str(out)]
    r = subprocess.run(cmd, cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        raise RuntimeError("adapter 'sentences' failed: " + (r.stdout + r.stderr)[-500:])
    return json.loads(out.read_text(encoding="utf-8"))


def import_v35(settings: Settings, factory, only: list[str] | None = None, enqueue_verification: bool = True) -> dict:
    manifest = json.loads((PROD / "manifest.json").read_text(encoding="utf-8"))
    recal = json.loads((PROD / "recalibration_prod.json").read_text(encoding="utf-8")) if (PROD / "recalibration_prod.json").exists() else {}
    ver_file = PROJECT_ROOT / "runs" / "v35" / "REVIEW" / "verification.json"
    recorded = {f["id"]: f for f in json.loads(ver_file.read_text(encoding="utf-8"))["files"]} if ver_file.exists() else {}
    camp_raw = json.loads(CAMPAIGN_JSON.read_text(encoding="utf-8"))
    report = {"imported": [], "skipped": [], "problems": []}
    with session_scope(factory) as s:
        camp = s.execute(select(M.Campaign).where(M.Campaign.key == "serhant-insidedeal")).scalar_one_or_none()
        if not camp:
            camp = M.Campaign(id="cmp_serhant", key="serhant-insidedeal", name=camp_raw.get("title", "Serhant"), marketplace=camp_raw.get("marketplace"),
                              platforms_json=json.dumps(camp_raw.get("platforms", [])), notes=f"Brand: {camp_raw.get('brand', '')}. Source of requirements: {camp_raw.get('requirements_source', '')}")
            s.add(camp); s.flush()
        src = s.execute(select(M.Source).where(M.Source.campaign_id == camp.id, M.Source.profile == PROFILE)).scalar_one_or_none()
        if not src:
            prof = load_profile_json(settings)
            src = M.Source(id="src_serhant", campaign_id=camp.id, profile=PROFILE, path=str(PROJECT_ROOT / "campaigns" / "serhant-insidedeal" / "source" / "idp-serhant-release-4k.mp4"), duration_s=3074.33)
            s.add(src); s.flush()
            s.add_all([M.TranscriptLine(source_id=src.id, k=r["k"], start=r["start"], end=r["end"], speaker=r["speaker"], text=r["text"]) for r in prof["sentences"]])
            s.flush()
        for c in manifest["clips"]:
            code = c["prod_id"]
            if only and code not in only:
                continue
            if s.execute(select(M.Clip).where(M.Clip.campaign_id == camp.id, M.Clip.code == code)).scalar_one_or_none():
                report["skipped"].append(code); continue
            rd = PROD / "render" / code
            card = json.loads((rd / "cards.json").read_text(encoding="utf-8"))[0]
            mp4 = Path(card["path"])
            if not mp4.exists() or not (rd / "DONE").exists():
                report["problems"].append(f"{code}: render folder incomplete"); continue
            sha = S.sha256_file(mp4)
            if code in recorded and recorded[code]["sha256"] != sha:
                report["problems"].append(f"{code}: file hash differs from runs/v35/REVIEW/verification.json (imported as found)")
            p = c["plan"]
            clip = M.Clip(id=f"clp_{code.lower()}", campaign_id=camp.id, source_id=src.id, code=code, role=c.get("role", "main"), note=c.get("change", ""))
            s.add(clip); s.flush()
            spec = {"start_k": p["start_k"], "end_k": p["end_k"], "payoff_k": p.get("payoff_k"), "headline": c["headline"], "emphasis": c.get("emphasis", [])}
            rc = recal.get(code, {})
            v = S.register_version(s, clip_id=clip.id, version_id=f"ver_{code.lower()}_v35", kind="import", parent_version_id=None, spec=spec, preset=PRESET, profile=PROFILE,
                                   mp4_path=str(mp4), engine_dir=str(rd), sha256=sha, nbytes=mp4.stat().st_size, duration_s=float(card["duration_render_s"]),
                                   source_start=float(card["source_start"]), source_end=float(card["source_end"]),
                                   meta={"plan": p, "imported_from": str(rd), "production_batch": "v35", "change_note": c.get("change", ""), "from_diag": c.get("from_diag"),
                                         "review_flags": rc.get("flags", []), "review_recommendation": rc.get("recommendation"), "mandatory_flags": rc.get("mandatory", [])})
            if enqueue_verification:
                S.enqueue_job(s, kind="verify_version", resource="cpu", key=f"verify:{v.id}:{sha[:12]}", subject=("version", v.id), payload={"version_id": v.id})
            report["imported"].append(code)
    return report


if __name__ == "__main__":
    from .db import make_engine, make_session_factory
    from .migrate import upgrade
    st = Settings()
    upgrade(st)
    print(json.dumps(import_v35(st, make_session_factory(make_engine(st))), indent=1))
