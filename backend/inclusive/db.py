"""SQLAlchemy engine/session. SQLite for development; set DATABASE_URL for PostgreSQL."""
from __future__ import annotations

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import settings


class Base(DeclarativeBase):
    pass


_engine = None
_Session = None


def configure(url: str | None = None):
    """(Re)bind the engine. Tests call this with a temporary database."""
    global _engine, _Session
    url = url or settings.database_url
    kwargs = {}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    _engine = create_engine(url, future=True, **kwargs)
    if url.startswith("sqlite"):
        @event.listens_for(_engine, "connect")
        def _fk(dbapi_conn, _):  # enforce foreign keys on SQLite
            dbapi_conn.execute("PRAGMA foreign_keys=ON")
    _Session = sessionmaker(bind=_engine, autoflush=False, expire_on_commit=False, future=True)
    return _engine


def engine():
    if _engine is None:
        configure()
    return _engine


def SessionLocal():
    if _Session is None:
        configure()
    return _Session()


def init_db():
    from . import models  # noqa: F401  (register tables)
    Base.metadata.create_all(engine())


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
