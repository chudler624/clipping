"""Read-only snapshot of the owner's data: approvals, versions, file hashes. Writes JSON; never modifies owner data.
usage: python e2e/owner_snapshot.py <db> <out.json>"""
import hashlib, json, sqlite3, sys, pathlib
db, out = sys.argv[1], sys.argv[2]
c = sqlite3.connect(f"file:{db}?mode=ro", uri=True); c.row_factory = sqlite3.Row
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()
snap = {"approvals": [dict(r) for r in c.execute("select * from approval order by id")],
        "versions": [], "alembic": [tuple(r) for r in c.execute("select * from alembic_version")]}
for r in c.execute("select id, clip_id, number, kind, sha256, mp4_path from clip_version order by id"):
    p = pathlib.Path(r["mp4_path"])
    snap["versions"].append({**dict(r), "file_exists": p.is_file(), "file_sha256": sha(p) if p.is_file() else None})
snap["counts"] = {t: c.execute(f"select count(*) from {t}").fetchone()[0] for t in ("clip", "clip_version", "approval", "audit_event", "check_result", "job", "revision_request")}
json.dump(snap, open(out, "w"), indent=1, default=str)
bad = [v["id"] for v in snap["versions"] if not v["file_exists"] or v["file_sha256"] != v["sha256"]]
print("versions", len(snap["versions"]), "approvals", len(snap["approvals"]), "hash mismatches/missing:", bad)
