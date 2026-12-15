"""Apply the Alembic migrations to ONE database file (default: head). usage: python e2e/migrate_db.py <db> [revision]. Refuses a path that is not an existing file."""
import sys
from pathlib import Path
from alembic import command
from alembic.config import Config
db = Path(sys.argv[1]).resolve()
if not db.is_file():
    raise SystemExit(f"no such database: {db}")
cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
cfg.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "migrations"))
cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db.as_posix()}")
command.upgrade(cfg, sys.argv[2] if len(sys.argv) > 2 else "head")
print("migrated", db)
