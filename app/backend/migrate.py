from __future__ import annotations
from alembic import command
from alembic.config import Config
from .settings import APP_DIR, Settings


def config_for(settings: Settings) -> Config:
    settings.ensure_dirs()
    cfg = Config(str(APP_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(APP_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{settings.db_path}")
    return cfg


def upgrade(settings: Settings, revision: str = "head") -> None:
    command.upgrade(config_for(settings), revision)
    import sqlite3
    con = sqlite3.connect(settings.db_path)
    con.execute("PRAGMA journal_mode=WAL")      # persistent: every later connection (API, worker) opens in WAL mode
    con.close()
