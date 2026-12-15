"""Hash every version's file as the app would serve it, plus every approval, so before/after a deployment can be compared. Read-only.
    python deploy/media_manifest.py <data_dir> <out.json>"""
import hashlib, json, sqlite3, sys
from pathlib import Path


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


data = Path(sys.argv[1]); con = sqlite3.connect(f"file:{(data / 'clipops.sqlite3').as_posix()}?mode=ro", uri=True)
out = {"versions": {}, "approvals": {}}
for vid, path, dbsha, cid in con.execute("select id, mp4_path, sha256, clip_id from clip_version order by id"):
    p = Path(path) if path else None
    if p and not p.is_absolute():
        p = data / p
    ok = bool(p and p.is_file())
    out["versions"][vid] = {"clip": cid, "path": str(p) if p else None, "exists": ok, "db_sha256": dbsha, "file_sha256": sha(p) if ok else None, "bytes": p.stat().st_size if ok else None, "match": ok and sha(p) == dbsha}
for r in con.execute("select id, version_id, decision, sha256, is_test from approval order by id"):
    out["approvals"][r[0]] = {"version": r[1], "decision": r[2], "sha256": r[3], "is_test": r[4]}
Path(sys.argv[2]).write_text(json.dumps(out, indent=1), encoding="utf-8")
print(len(out["versions"]), "versions;", sum(1 for v in out["versions"].values() if v["match"]), "files match their recorded hash;", sum(1 for v in out["versions"].values() if not v["exists"]), "files missing;", len(out["approvals"]), "approvals")
