"""Found while restarting the owner's instance on the new code: the API and the worker both run the migrations at start-up. With a pending migration they raced
(both tried `ALTER TABLE source ADD COLUMN title`), the database was left half migrated at revision 0003, and the app would not start. Migrations must tolerate being
re-run over partial work, and concurrent start-ups must serialise."""
import os, sqlite3, subprocess, sys, tempfile
from pathlib import Path

from alembic.script import ScriptDirectory
from backend.migrate import config_for, upgrade
from backend.settings import Settings

APP = Path(__file__).resolve().parents[1]


def _head(s): return ScriptDirectory.from_config(config_for(s)).get_current_head()


def _cols(path, table): 
    con = sqlite3.connect(path); rows = [r[1] for r in con.execute(f"pragma table_info({table})")]; con.close(); return rows


def test_0004_survives_a_half_applied_earlier_run(tmp_path):
    s = Settings(data_dir=tmp_path)
    upgrade(s, "0003")
    con = sqlite3.connect(s.db_path)
    con.execute("ALTER TABLE source ADD COLUMN title VARCHAR"); con.execute("ALTER TABLE source ADD COLUMN origin VARCHAR"); con.commit(); con.close()   # what a crashed run leaves behind
    upgrade(s)
    assert "authorized" in _cols(s.db_path, "source") and "production_run" in [r[0] for r in sqlite3.connect(s.db_path).execute("select name from sqlite_master")]
    con = sqlite3.connect(s.db_path); assert con.execute("select version_num from alembic_version").fetchone()[0] == _head(s); con.close()


def test_concurrent_startups_both_succeed(tmp_path):
    s = Settings(data_dir=tmp_path)
    upgrade(s, "0003")
    code = "import sys; from backend.migrate import upgrade; from backend.settings import Settings; upgrade(Settings(data_dir=sys.argv[1]))"
    env = {**{k: v for k, v in os.environ.items() if k != "PYTHONPATH"}}
    procs = [subprocess.Popen([sys.executable, "-c", code, str(tmp_path)], cwd=APP, env=env, stderr=subprocess.PIPE, text=True) for _ in range(4)]
    errs = [p.communicate()[1] for p in procs]
    assert [p.returncode for p in procs] == [0, 0, 0, 0], "\n".join(e[-300:] for e in errs)
    con = sqlite3.connect(s.db_path); assert con.execute("select version_num from alembic_version").fetchone()[0] == _head(s); con.close()
