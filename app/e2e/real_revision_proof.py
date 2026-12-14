"""REAL render proof on an isolated database (app/data-e2e-rev): the owner's own words, the real engine, the real file.
Runs several multi-operation revisions on P05 and reports the actual durations and hashes. Nothing under runs/ is modified.
    app/.venv/Scripts/python.exe app/e2e/real_revision_proof.py
"""
from __future__ import annotations
import hashlib, json, os, shutil, subprocess, sys
from pathlib import Path
APP = Path(__file__).resolve().parents[1]; ROOT = APP.parent
DATA = APP / "data-e2e-rev"
sys.path[:0] = [str(APP), str(ROOT)]
os.environ.update(CLIPOPS_DATA_DIR=str(DATA), PYTHONIOENCODING="utf-8")
from backend.settings import Settings                                           # noqa: E402
from backend.db import make_engine, make_session_factory                         # noqa: E402
from backend.migrate import upgrade                                              # noqa: E402
from backend.importer import import_v35                                          # noqa: E402
from backend import models as M, services as S                                  # noqa: E402
from backend.worker import Worker                                                # noqa: E402

REQUESTS = sys.argv[1:] or ["trim .25 seconds at the end"]


def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def probe(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,nb_frames,r_frame_rate", "-of", "json", str(p)], capture_output=True, text=True)
    return json.loads(r.stdout)


def main():
    assert DATA.resolve() == (APP / "data-e2e-rev").resolve()
    if DATA.exists(): shutil.rmtree(DATA)
    s = Settings(); upgrade(s)
    f = make_session_factory(make_engine(s))
    print("import:", import_v35(s, f, only=["P05"]), flush=True)
    orig = ROOT / "runs/v35/REVIEW/clips/P05.mp4"; h0 = sha(orig)
    w = Worker(s, f, ask=None)
    results = []
    with f() as ses:
        clip = ses.query(M.Clip).filter_by(code="P05").one()
        for text in REQUESTS:
            cur = S.current_version(ses, clip.id)
            r = S.create_revision(ses, s, clip_id=clip.id, base_version_id=cur.id, instruction=text); ses.commit()
            ip = json.loads(r.interpretation_json)
            print(f"\n> {text!r}\n  status={r.status} ops={[ (o['op'], o.get('seconds') or o.get('value')) for o in ip.get('operations', [])]} issues={[i['kind'] for i in ip.get('issues', [])]}", flush=True)
            if r.status != "awaiting_confirmation":
                results.append({"request": text, "status": r.status}); continue
            S.confirm_revision(ses, s, r.id); ses.commit()
            while w.tick(): ses.expire_all()
            ses.expire_all()
            new = S.current_version(ses, clip.id)
            checks = [(c.check_id, c.status) for c in S.latest_checks(ses, new.id)]
            pr = probe(new.mp4_path)
            results.append({"request": text, "from": cur.number, "to": new.number, "base_duration": cur.duration_s, "new_duration": new.duration_s, "probe_duration": float(pr["format"]["duration"]),
                            "headline": new.headline, "spec_changed": {k: v for k, v in new.spec.items() if cur.spec.get(k) != v}, "plan": new.meta.get("plan"),
                            "fails": [c for c in checks if c[1] == "fail"], "warns": [c for c in checks if c[1] == "warn"]})
            print(json.dumps(results[-1], indent=1), flush=True)
    print("\noriginal P05 unchanged:", sha(orig) == h0)
    (APP / "e2e" / "real-revision-proof.json").write_text(json.dumps(results, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
