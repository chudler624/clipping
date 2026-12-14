from __future__ import annotations
from contextlib import contextmanager
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, Session
from .settings import Settings


def make_engine(settings: Settings):
    settings.ensure_dirs()
    eng = create_engine(f"sqlite:///{settings.db_path}", future=True, connect_args={"check_same_thread": False, "timeout": 30})

    @event.listens_for(eng, "connect")
    def _pragmas(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA synchronous=NORMAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA busy_timeout=30000")
        cur.close()
    return eng


def make_session_factory(engine) -> sessionmaker:
    return sessionmaker(engine, expire_on_commit=False, future=True)


@contextmanager
def session_scope(factory) -> Session:
    s = factory()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()
