"""Control for the Story Edit comparison: re-render a clip's CLEAN spec (no story) through the same adapter, into a scratch folder outside the database, then compare it with
the original (A) and with Version B. Separates 're-rendering today differs from the original render' from 'the Story Edit layer changed something else'.
Nothing is registered; the owner's data is untouched.
    app/.venv/Scripts/python.exe app/e2e/story_control_render.py P03"""
from __future__ import annotations
import json, os, subprocess, sys, shutil
from pathlib import Path
APP = Path(__file__).resolve().parents[1]; ROOT = APP.parent
DATA = APP / "data-e2e-story"
sys.path[:0] = [str(APP), str(ROOT), str(APP / "e2e")]
os.environ.update(CLIPOPS_DATA_DIR=str(DATA), PYTHONIOENCODING="utf-8")
from backend.settings import Settings                                            # noqa: E402
from backend.db import make_engine, make_session_factory                         # noqa: E402
from backend import models as M, services as S                                   # noqa: E402
import story_verify_media as V                                                   # noqa: E402


def main(code: str):
    s = Settings(); f = make_session_factory(make_engine(s))
    proof = json.loads((APP / "e2e" / "story-render-proof.json").read_text(encoding="utf-8"))["clips"][code]
    with f() as ses:
        clip = ses.query(M.Clip).filter_by(code=code).one()
        a = ses.query(M.ClipVersion).filter_by(clip_id=clip.id, kind="import").one()
        spec = {k: a.spec[k] for k in S.RENDER_SPEC_FIELDS if k in a.spec}; prof, preset, a_mp4 = a.spec["profile"], a.spec["preset"], a.mp4_path
    out = DATA / "control" / f"{code}-clean-rerender"
    if out.exists(): shutil.rmtree(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    req = {"contract": "engine-adapter/1", "command": "render-version", "request_id": f"control-{code}", "profile": prof, "preset": preset, "out_dir": str(out), "spec": spec}
    rp = DATA / "control" / f"{code}-req.json"; rp.write_text(json.dumps(req), encoding="utf-8")
    r = subprocess.run([*s.adapter_command(), "render-version", "--request", str(rp), "--storage-root", str(DATA)], capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=APP)
    res = [json.loads(l) for l in r.stdout.splitlines() if l.startswith("{") and '"event": "result"' in l]
    assert res and res[-1].get("status") == "rendered", (r.stdout[-800:], r.stderr[-800:])
    Ap = out / "clip.mp4"; A, B = Path(a_mp4), Path(proof["visuals"]["mp4"])
    wins = sorted((e["start_s"], e["end_s"]) for e in proof["plan"]["edits"]); outside, t = [], 0.0
    for a, b in wins + [(36.0, 36.0)]:
        if a - 0.4 > t + 0.3: outside.append((round(t + 0.2, 2), round(a - 0.2, 2)))
        t = b
    rep = {"clean_rerender": str(Ap), "sha_original": V.run(["certutil", "-hashfile", str(A), "SHA256"]).stdout.split("\n")[1].strip() if False else proof["version_a"]["sha256"],
           "rerender_vs_original": {"video_ssim_psnr_whole": V.ssim_psnr(A, Ap, 0.2, 36.0), "audio_pcm_identical": V.pcm_md5(A) == V.pcm_md5(Ap), "audio_residual": V.audio_diff_db(A, Ap), "lag_ms": V.sync_lag_ms(A, Ap, 1.0, 9.0, rate=8000, max_lag_ms=100)},
           "story_B_vs_rerender": {"video_outside_edits": [V.ssim_psnr(Ap, B, a, b) for a, b in outside], "video_inside_edits": [V.ssim_psnr(Ap, B, e["start_s"] + 0.5, e["end_s"] - 0.3) for e in proof["plan"]["edits"]],
                                   "audio_pcm_identical": V.pcm_md5(Ap) == V.pcm_md5(B), "audio_residual": V.audio_diff_db(Ap, B)}}
    print(json.dumps(rep, indent=1, default=str))
    (APP / "e2e" / f"story-control-{code}.json").write_text(json.dumps(rep, indent=1, default=str), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1])
