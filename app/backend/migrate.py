from __future__ import annotations
import os, time
from contextlib import contextmanager
from alembic import command
from alembic.config import Config
from .settings import APP_DIR, Settings


def config_for(settings: Settings) -> Config:
    settings.ensure_dirs()
    cfg = Config(str(APP_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(APP_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{settings.db_path}")
    return cfg


@contextmanager
def _exclusive(settings: Settings):
    """The API and the worker both migrate at start-up: serialise them with an OS file lock (released automatically if the holder dies)."""
    settings.ensure_dirs()
    with open(settings.data_dir / ".migrate.lock", "a+b") as f:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            while True:
                try: msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1); break
                except OSError: time.sleep(0.2)
            try: yield
            finally:
                f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX)
            try: yield
            finally: fcntl.flock(f, fcntl.LOCK_UN)


def upgrade(settings: Settings, revision: str = "head") -> None:
    with _exclusive(settings):
        command.upgrade(config_for(settings), revision)
    import sqlite3
    con = sqlite3.connect(settings.db_path)
    con.execute("PRAGMA journal_mode=WAL")      # persistent: every later connection (API, worker) opens in WAL mode
    con.close()
