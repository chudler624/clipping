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


def test_0011_adds_publication_detail_observations_and_the_copy_number_index_and_is_rerunnable(tmp_path):
    s = Settings(data_dir=tmp_path)
    upgrade(s, "0010")
    assert "hands_on_minutes" not in _cols(s.db_path, "publication") and "copy_number" not in _cols(s.db_path, "posting_package")
    upgrade(s)
    pub = _cols(s.db_path, "publication")
    for c in ("final_caption", "notes", "submission_ref", "submitted_url", "evidence_notes", "window_minutes", "window_source", "window_requirement_version_id", "marketplace_ref",
              "marketplace_feedback", "resubmission", "payment_ref", "gross_cents", "fee_cents", "hands_on_minutes"):
        assert c in pub, c
    assert "copy_number" in _cols(s.db_path, "posting_package") and "ok" in _cols(s.db_path, "campaign_observation")
    con = sqlite3.connect(s.db_path)
    idx = con.execute("select sql from sqlite_master where name='ux_package_ready'").fetchone()[0]
    assert "copy_number" in idx and "status = 'ready'" in idx
    con.execute("DELETE FROM alembic_version"); con.execute("INSERT INTO alembic_version VALUES ('0010')"); con.commit(); con.close()      # a half-applied earlier run: running it again must not fail
    upgrade(s)
    con = sqlite3.connect(s.db_path); assert con.execute("select version_num from alembic_version").fetchone()[0] == _head(s); con.close()


def test_0011_downgrades_cleanly(tmp_path):
    from alembic import command
    s = Settings(data_dir=tmp_path)
    upgrade(s)
    command.downgrade(config_for(s), "0010")
    assert "hands_on_minutes" not in _cols(s.db_path, "publication") and "copy_number" not in _cols(s.db_path, "posting_package")
    upgrade(s)
    assert "hands_on_minutes" in _cols(s.db_path, "publication")


def test_0012_adds_promising_campaign_tables_and_is_safe_to_rerun(tmp_path):
    from alembic import command
    s = Settings(data_dir=tmp_path)
    upgrade(s, "0011")
    con = sqlite3.connect(s.db_path); con.execute("insert into campaign (id, key, name, marketplace, platforms_json) values ('c1','k','Existing','x','[]')"); con.commit()
    assert "opportunity" not in [r[0] for r in con.execute("select name from sqlite_master")]; con.close()
    upgrade(s)
    con = sqlite3.connect(s.db_path)
    names = [r[0] for r in con.execute("select name from sqlite_master")]
    assert "opportunity" in names and "marketplace_status" in names and con.execute("select count(*) from campaign").fetchone()[0] == 1       # existing data untouched
    con.execute("DELETE FROM alembic_version"); con.execute("INSERT INTO alembic_version VALUES ('0011')"); con.commit(); con.close()    # re-run over the finished work
    upgrade(s)
    command.downgrade(config_for(s), "0011")
    assert "opportunity" not in [r[0] for r in sqlite3.connect(s.db_path).execute("select name from sqlite_master")]
    upgrade(s)
