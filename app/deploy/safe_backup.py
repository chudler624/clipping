"""WAL-aware backup, verification and migration rehearsal for the clip-operations database. Never writes to the source; never overwrites an existing backup.
    python deploy/safe_backup.py backup  <live.sqlite3> <dest_dir>      # consistent snapshot via SQLite's online backup API + manifest
    python deploy/safe_backup.py rehearse <backup.sqlite3> <work_dir>   # copy to an isolated dir, run the app's migrations there, compare counts, open with the app's models
"""
from __future__ import annotations
import hashlib, json, shutil, sqlite3, sys, time
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))
SAMPLES = {"campaign": "id, name, marketplace, url", "clip": "id, code, campaign_id", "clip_version": "id, clip_id, number, sha256", "approval": "id, version_id, decision, sha256",
           "source": "id, title, path, sha256, authorized", "requirement_version": "id, campaign_id, number", "publication": "id, state"}


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def tables(con) -> dict[str, int]:
    names = [r[0] for r in con.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%' order by name")]
    return {n: con.execute(f'select count(*) from "{n}"').fetchone()[0] for n in names}


def samples(con) -> dict:
    out = {}
    for t, cols in SAMPLES.items():
        try:
            out[t] = [list(r) for r in con.execute(f'select {cols} from "{t}" order by 1 limit 3')]
        except sqlite3.Error as e:
            out[t] = f"unavailable: {e}"
    return out


def inspect(path: Path) -> dict:
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    try:
        rev = con.execute("select version_num from alembic_version").fetchone()
        return {"integrity_check": con.execute("pragma integrity_check").fetchone()[0], "foreign_key_violations": len(con.execute("pragma foreign_key_check").fetchall()), "alembic_revision": rev[0] if rev else None,
                "tables": tables(con), "samples": samples(con)}
    finally:
        con.close()


def backup(src: Path, dest_dir: Path) -> dict:
    dest_dir.mkdir(parents=True, exist_ok=False)                        # an existing folder (an earlier backup) is never reused or overwritten
    dest = dest_dir / "clipops.sqlite3"
    ro = sqlite3.connect(f"file:{src.as_posix()}?mode=ro", uri=True, timeout=30)
    out = sqlite3.connect(dest)
    try:
        ro.backup(out)                                                   # consistent even with an active WAL and a running app
    finally:
        out.close(); ro.close()
    info = inspect(dest)
    src_con = sqlite3.connect(f"file:{src.as_posix()}?mode=ro", uri=True)
    src_counts = tables(src_con); src_con.close()
    man = {"taken_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "source": str(src), "file": str(dest), "bytes": dest.stat().st_size, "sha256": sha256(dest), **info,
           "source_counts_at_snapshot_time": src_counts, "counts_match_source_now": src_counts == info["tables"],
           "note": "Counts can differ from the live source if the owner worked between the snapshot and this comparison; the snapshot itself is internally consistent."}
    (dest_dir / "manifest.json").write_text(json.dumps(man, indent=1), encoding="utf-8")
    (dest_dir / "SHA256.txt").write_text(f"{man['sha256']}  clipops.sqlite3\n", encoding="utf-8")
    return man


def rehearse(bk: Path, work: Path) -> dict:
    """Restore the backup into an ISOLATED directory, migrate it with the real migration code, and check that nothing was lost and the app's models read it."""
    work.mkdir(parents=True, exist_ok=False)
    shutil.copy2(bk, work / "clipops.sqlite3")
    before = inspect(work / "clipops.sqlite3")
    from backend.migrate import upgrade
    from backend.settings import Settings
    s = Settings(data_dir=work)
    upgrade(s)
    after = inspect(work / "clipops.sqlite3")
    lost = {t: (n, after["tables"].get(t)) for t, n in before["tables"].items() if after["tables"].get(t) != n}
    from backend.db import make_engine, make_session_factory
    from backend import models as M
    from sqlalchemy import select
    f = make_session_factory(make_engine(s))
    with f() as ses:
        opened = {"campaigns": len(ses.execute(select(M.Campaign)).scalars().all()), "clip_versions": len(ses.execute(select(M.ClipVersion)).scalars().all()), "approvals": len(ses.execute(select(M.Approval)).scalars().all())}
    return {"work_dir": str(work), "before": {k: before[k] for k in ("integrity_check", "alembic_revision")}, "after": {k: after[k] for k in ("integrity_check", "alembic_revision")},
            "new_tables": sorted(set(after["tables"]) - set(before["tables"])), "changed_counts_on_existing_tables": lost, "opened_with_app_models": opened,
            "migration_ok": after["integrity_check"] == "ok" and not lost}


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "backup":
        print(json.dumps(backup(Path(sys.argv[2]), Path(sys.argv[3])), indent=1))
    elif cmd == "rehearse":
        print(json.dumps(rehearse(Path(sys.argv[2]), Path(sys.argv[3])), indent=1))
    else:
        raise SystemExit(__doc__)
