"""Measured verification of the revision-2 Story Edit versions as the RUNNING app serves them.

For every new version: the bytes the app's /media route returns are hashed and compared with the stored hash and the file on disk; a Range request must answer 206; the file must decode
cleanly; the app's own frame check and score are read back; before / during / after frame sheets (clean v1 above, the new version below) are written for a person to look at.
Nothing is registered, approved or posted. It cannot listen.

    app/.venv/Scripts/python.exe app/e2e/owner_r2_verify.py --port 8765 --data app/data --out app/docs/story-edit/evidence-r2
"""
from __future__ import annotations
import argparse, hashlib, json, sqlite3, subprocess, sys
from pathlib import Path
import httpx

ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, required=True); ap.add_argument("--data", required=True); ap.add_argument("--out", required=True)
a = ap.parse_args()
DATA = Path(a.data).resolve(); OUT = Path(a.out).resolve(); OUT.mkdir(parents=True, exist_ok=True)
APP = Path(__file__).resolve().parents[1]
BASE = f"http://127.0.0.1:{a.port}"
c = httpx.Client(base_url=BASE, headers={"x-clipops": "1"}, timeout=120, follow_redirects=False)
assert c.get(f"/auth/{(DATA / 'auth' / 'session-token').read_text().strip()}").status_code in (303, 302)
db = sqlite3.connect(f"file:{DATA / 'clipops.sqlite3'}?mode=ro", uri=True); db.row_factory = sqlite3.Row
made = json.loads((DATA / "story-versions-made-r2.json").read_text(encoding="utf-8"))
PY = sys.executable


def sha_bytes(b): return hashlib.sha256(b).hexdigest()
def sha_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


report = {}
clips = {x["code"]: x for x in c.get("/api/clips").json()["clips"]}
SHEETS = {"P03": {"chip": "2.4,3.2,3.8,4.4,5.0,5.6", "wide": "5.4,6.0,6.8,7.6,8.2,8.9"}, "P05": {"push": "22.8,24.2,25.6,26.5,27.2,28.0", "wide": "26.0,26.6,27.0,27.4,28.2,29.0"}}
for code, res in made.items():
    clip = clips[code]; det = c.get(f"/api/clips/{clip['id']}").json()
    clean = next(v for v in det["versions"] if v["kind"] == "import")
    clean_path = db.execute("select mp4_path from clip_version where id=?", (clean["id"],)).fetchone()[0]
    for variant in ("visuals", "audio", "visuals_audio"):
        vid = (res.get(variant) or {}).get("version_id")
        if not vid:
            report[f"{code}/{variant}"] = {"ok": False, "why": f"not rendered: {(res.get(variant) or {}).get('error')}"}; continue
        row = db.execute("select number, sha256, mp4_path, duration_s from clip_version where id=?", (vid,)).fetchone()
        v = next(x for x in det["versions"] if x["id"] == vid)
        r = c.get(v["media_url"]); rng = c.get(v["media_url"], headers={"Range": "bytes=0-99"})
        served = sha_bytes(r.content); disk = sha_file(row["mp4_path"])
        dec = subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", row["mp4_path"], "-f", "null", "-"], capture_output=True, text=True)
        pr = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", row["mp4_path"]], capture_output=True, text=True).stdout)
        vs = next(s for s in pr["streams"] if s["codec_type"] == "video"); au = next((s for s in pr["streams"] if s["codec_type"] == "audio"), None)
        asm = (c.get(f"/api/clips/{clip['id']}").json().get("assessments") or {}).get(vid)
        st = v.get("story") or {}
        entry = {"version_id": vid, "number": row["number"], "variant": variant, "served_sha": served, "stored_sha": row["sha256"], "disk_sha": disk,
                 "hash_triple_equal": served == row["sha256"] == disk, "range_status": rng.status_code, "decode_clean": dec.returncode == 0 and not dec.stderr.strip(),
                 "video": f"{vs['width']}x{vs['height']} {vs['codec_name']} {vs['r_frame_rate']}", "audio": au and au["codec_name"], "duration_s": round(float(pr["format"]["duration"]), 3),
                 "differs_from_clean": row["sha256"] != clean["sha256"], "approval": v["approval"]["state"], "score": asm and asm.get("awarded"), "of": asm and asm.get("possible"),
                 "verification": st.get("verification"), "audio_measurement": (st.get("audio_measurement") or {}).get("mix")}
        entry["ok"] = bool(entry["hash_triple_equal"] and entry["range_status"] == 206 and entry["decode_clean"] and entry["differs_from_clean"] and entry["approval"] == "undecided")
        report[f"{code}/{variant}"] = entry
        print(code, variant, vid, "OK" if entry["ok"] else "PROBLEM", entry["hash_triple_equal"], entry["range_status"], entry["decode_clean"], entry["score"], flush=True)
        if variant in ("visuals", "visuals_audio"):
            for name, times in SHEETS[code].items():
                png = OUT / f"{code}_{variant}_{name}.png"
                subprocess.run([PY, str(APP / "e2e" / "frame_sheet.py"), str(png), times, f"clean={clean_path}", f"{variant}={row['mp4_path']}"], capture_output=True)
                entry.setdefault("sheets", []).append(str(png.relative_to(APP.parent)) if png.exists() else None)
    # the clean version and its approval are untouched
    cl2 = c.get(f"/api/clips/{clip['id']}").json()
    report[f"{code}/clean"] = {"version_id": clean["id"], "sha_unchanged": next(v for v in cl2["versions"] if v["id"] == clean["id"])["sha256"] == clean["sha256"],
                               "approval_state": next(v for v in cl2["versions"] if v["id"] == clean["id"])["approval"]["state"]}
(OUT / "r2-verification.json").write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")
print("ALL OK" if all(e.get("ok", True) for e in report.values()) else "PROBLEMS", len(report))
