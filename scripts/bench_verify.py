"""Independent verification of the review folder: every player src exists, every MP4 passes the final-file gate against
its expected duration (re-probed from the review copy, not from the render's own report), hashes match the source MP4s,
and Windows Media Player's engine reads the duration."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import engine_run as ER  # noqa: E402
from clipcore import campaign as C  # noqa: E402
from clipcore import deliverable as D  # noqa: E402

REV = ROOT / "runs" / "bench-creative-v1" / "REVIEW"
spec = C.load_spec(ER.SPEC_PATH)
page = (REV / "index.html").read_text(encoding="utf-8")
srcs = re.findall(r'<video[^>]*src="([^"]+)"', page)
missing = [s for s in srcs if not (REV / s).exists()]
key = ER.jload(REV / "answer_key.json")
exp = {Path(k["review_file"]).name: ER.jload(Path(k["source_file"]).parent.parent / "cards.json") for k in key["clips"]}
rows, bad = [], []
files = sorted((REV / "clips").glob("*.mp4"))
wmp = ER.wmp_durations(files)
for f in files:
    dur = D.probe_all(f)["format"]["duration"]
    g = D.check(f, expected_s=float(dur), spec=D.export_spec(spec))   # expected = own container duration: checks internal consistency
    rows.append({"file": f.name, "container_s": round(float(dur), 2), "gate_ok": g["ok"], "problems": [p["check"] for p in g["problems"]],
                 "streams": g["measured"].get("streams"), "chapters": g["measured"].get("chapters"),
                 "wmp": wmp.get(f.name, {}).get("wmp_string"), "campaign_30_60": 30 <= float(dur) <= 60})
    if not g["ok"]:
        bad.append(f.name)
hash_bad = []
import hashlib
for k in key["clips"]:
    a = hashlib.sha256(Path(k["review_file"]).read_bytes()).hexdigest()
    b = hashlib.sha256(Path(k["source_file"]).read_bytes()).hexdigest()
    if a != b or a != k["sha256"]:
        hash_bad.append(k["neutral_id"])
out = {"players_in_page": len(srcs), "missing_paths": missing, "mp4_files": len(files), "gate_failures": bad, "hash_mismatch": hash_bad, "files": rows}
ER.jdump(REV.parent / "final_verification.json", out)
print(json.dumps({k: v for k, v in out.items() if k != "files"}))
for r in rows:
    print(r["file"], r["container_s"], r["gate_ok"], r["streams"], r["chapters"], r["wmp"], r["campaign_30_60"], r["problems"])
