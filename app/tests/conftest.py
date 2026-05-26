"""Test fixtures.

Uses an in-memory SQLite database so tests don't require Postgres.
Must run BEFORE any app module imports get_engine().
"""

from __future__ import annotations

import os

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["USE_MT5_MOCK"] = "true"
os.environ["REAL_TRADING_ENABLED"] = "false"
os.environ["CONFIRM_REAL_TRADING"] = "false"
os.environ["MT5_ACCOUNT_MODE"] = "demo"

import pytest
from sqlalchemy import create_engine, StaticPool
from sqlalchemy.orm import sessionmaker

import app.db as db_module
from app.config import get_settings

# Clear cached settings so the env vars above take effect
get_settings.cache_clear()  # type: ignore[attr-defined]

# Build a SQLite engine that survives across sessions in this process
_engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
    future=True,
)
db_module.engine = _engine
db_module.SessionLocal = sessionmaker(bind=_engine, autoflush=False, expire_on_commit=False)


@pytest.fixture(autouse=True)
def _setup_db():
    from app import models  # noqa: F401
    db_module.Base.metadata.create_all(bind=_engine)
    yield
    db_module.Base.metadata.drop_all(bind=_engine)
