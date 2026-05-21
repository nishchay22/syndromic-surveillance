"""
FastAPI dependency callables.

These are injected via ``Depends(...)`` into route handlers so that
cross-cutting concerns (DB sessions, auth, rate-limiting) are cleanly
separated from business logic.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session_factory


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async database session scoped to a single request.

    The session is committed on success and rolled back on unhandled
    exceptions, ensuring each request is an atomic unit of work.
    """
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
