"""SQLAlchemy database configuration for V3.

The legacy V1/V2 SQLite engine remains available through storage.py. This module
provides the transactional SQLAlchemy foundation used by V3 services and migrations.
"""
from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

DEFAULT_DATABASE_URL = "sqlite:///answerpatch.db"


def database_url(value: str | None = None) -> str:
    """Return a validated SQLAlchemy URL without exposing credentials in errors."""
    url = value or os.getenv("ANSWERPATCH_DATABASE_URL")
    if not url:
        legacy_path = os.getenv("ANSWERPATCH_DB")
        url = f"sqlite:///{os.path.abspath(legacy_path)}" if legacy_path else DEFAULT_DATABASE_URL
    parsed = make_url(url)
    if parsed.drivername.startswith("postgres://"):
        parsed = parsed.set(drivername="postgresql+psycopg")
    elif parsed.drivername == "postgresql":
        parsed = parsed.set(drivername="postgresql+psycopg")
    if parsed.drivername.startswith("sqlite") and parsed.database not in (None, "", ":memory:"):
        # SQLAlchemy handles path quoting; reject accidental directory URLs.
        if parsed.database.endswith("/"):
            raise ValueError("SQLite database URL must identify a file, not a directory")
    if parsed.drivername.split("+")[0] not in {"sqlite", "postgresql"}:
        raise ValueError("ANSWERPATCH_DATABASE_URL must use SQLite or PostgreSQL")
    return parsed.render_as_string(hide_password=False)


def make_engine(url: str | None = None, *, echo: bool = False) -> Engine:
    resolved = database_url(url)
    options: dict = {"pool_pre_ping": True, "echo": echo}
    if resolved.startswith("sqlite"):
        options["connect_args"] = {"check_same_thread": False, "timeout": 30}
    engine = create_engine(resolved, **options)
    if resolved.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _sqlite_pragmas(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=30000")
            cursor.close()
    return engine


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@contextmanager
def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    """Commit on success and roll back the complete unit of work on any exception."""
    with factory() as session:
        try:
            with session.begin():
                yield session
        except BaseException:
            session.rollback()
            raise


def check_database(engine: Engine) -> bool:
    with engine.connect() as connection:
        return connection.execute(text("SELECT 1")).scalar_one() == 1
