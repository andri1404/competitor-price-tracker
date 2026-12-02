"""Koneksi database dan utilitas session."""

from __future__ import annotations

import logging
import os
from contextlib import contextmanager

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from price_tracker.config import settings
from price_tracker.models import Base

log = logging.getLogger(__name__)

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        from sqlalchemy.pool import NullPool

        url = settings.database_url
        kwargs: dict = {"pool_pre_ping": True}

        if url.startswith("sqlite"):
            # SQLite (mode demo): koneksi antar-thread aman untuk API.
            kwargs["connect_args"] = {"check_same_thread": False}
        elif os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"):
            # Serverless (Vercel/Lambda): tiap invokasi membangun koneksi baru;
            # pool koneksi justru menyebabkan koneksi basi di Lambda.
            kwargs["poolclass"] = NullPool
        else:
            kwargs["pool_size"] = 5
            kwargs["max_overflow"] = 5

        _engine = create_engine(url, **kwargs)
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(bind=get_engine(), expire_on_commit=False)
    return _session_factory


@contextmanager
def session_scope() -> Session:
    """Session dengan commit/rollback/ close otomatis."""
    session = get_session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_db() -> None:
    """Buat semua tabel jika belum ada."""
    engine = get_engine()
    Base.metadata.create_all(engine)
    log.info("Skema database siap (tabel dibuat bila belum ada).")


def wait_for_db(timeout_seconds: int = 30) -> bool:
    """Tunggu koneksi database siap (berguna setelah start DB)."""
    import time

    engine = get_engine()
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return True
        except Exception:
            time.sleep(1.0)
    return False
