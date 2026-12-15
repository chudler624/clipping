"""Test-harness helper: remove the G01 test clip (and its versions, checks, jobs, headline rows) from the ISOLATED production-proof database so the continuation can be re-run after a fix.
Refuses to touch anything outside app/data-e2e-prod."""
import pathlib, shutil, sqlite3, sys
db = pathlib.Path(__file__).resolve().parents[1] / "data-e2e-prod" / "clipops.sqlite3"
assert db.exists() and db.parent.name == "data-e2e-prod"
c = sqlite3.connect(db); c.execute("pragma foreign_keys=off")
cl = [r[0] for r in c.execute("select id from clip where code='G01'")]
if not cl:
    print("nothing to reset"); sys.exit(0)
vers = list(c.execute("select id, mp4_path from clip_version where clip_id=?", cl)); vids = [v[0] for v in vers]
jobs = sorted({r[0] for r in c.execute("select id from job where kind in ('render_revision','verify_version','headlines') and (subject_id in (%s) or idempotency_key like 'produce-render:%%')" % ",".join("?" * len(cl)), cl)})
for (t,) in list(c.execute("select name from sqlite_master where type='table'")):
    cols = [r[1] for r in c.execute(f"pragma table_info({t})")]
    if "version_id" in cols and vids: c.execute(f"delete from {t} where version_id in ({','.join('?' * len(vids))})", vids)
    if "clip_id" in cols and t != "clip": c.execute(f"delete from {t} where clip_id in ({','.join('?' * len(cl))})", cl)
    if "job_id" in cols and jobs: c.execute(f"delete from {t} where job_id in ({','.join('?' * len(jobs))})", jobs)
if jobs: c.execute(f"delete from job where id in ({','.join('?' * len(jobs))})", jobs)
c.execute("delete from clip_version where clip_id in (%s)" % ",".join("?" * len(cl)), cl); c.execute("delete from clip where id in (%s)" % ",".join("?" * len(cl)), cl); c.commit()
for v in vers:
    d = pathlib.Path(v[1]).parent
    if db.parent in d.resolve().parents and d.exists(): shutil.rmtree(d)
print("reset", cl, "jobs removed", len(jobs))
