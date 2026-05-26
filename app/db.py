"""Database session helpers.

The engine is built lazily on first use so importing this module does
not require a database driver to be installed. Tests can rebind
`engine` / `SessionLocal` before the first call to `session_scope()`.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator, Optional

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    """Common declarative base for ORM models."""


engine: Optional[Engine] = None
SessionLocal: Optional[sessionmaker] = None


def _build_engine() -> Engine:
    settings = get_settings()
    return create_engine(
        settings.database_url,
        pool_pre_ping=True,
        pool_recycle=1800,
        future=True,
    )


def get_engine() -> Engine:
    global engine, SessionLocal
    if engine is None:
        engine = _build_engine()
        SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    return engine


def get_sessionmaker() -> sessionmaker:
    if SessionLocal is None:
        get_engine()
    assert SessionLocal is not None
    return SessionLocal


@contextmanager
def session_scope() -> Iterator[Session]:
    """Context-managed session that commits on success and rolls back on error."""
    sm = get_sessionmaker()
    session = sm()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_db() -> None:
    """Create tables if they don't exist. Use Alembic in production."""
    from app import models  # noqa: F401 — ensure models are registered

    Base.metadata.create_all(bind=get_engine())
