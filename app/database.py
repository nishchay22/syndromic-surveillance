"""
Async database engine, session factory, and declarative Base.

All database I/O flows through the ``AsyncSession`` produced by
``async_session_factory``.  The ``get_db`` dependency (see
``dependencies.py``) wraps each request in a session-per-request pattern.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import (
    AsyncAttrs,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.config import settings

# ── Engine ────────────────────────────────────────────────────────────────────
# ``pool_size`` and ``max_overflow`` are intentionally generous for a
# high-throughput ingestion endpoint; tune per deployment.
engine = create_async_engine(
    settings.database_url,
    echo=settings.debug,
    pool_size=20,
    max_overflow=10,
    pool_pre_ping=True,
)

# ── Session factory ──────────────────────────────────────────────────────────
async_session_factory = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


# ── Declarative Base ─────────────────────────────────────────────────────────
class Base(AsyncAttrs, DeclarativeBase):
    """Base class for all SQLAlchemy ORM models in this project."""

    pass


async def create_tables() -> None:
    """Create all tables that do not already exist.

    This is a convenience for local development.  In production, use
    Alembic migrations instead.
    """
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def dispose_engine() -> None:
    """Gracefully close the connection pool."""
    await engine.dispose()
