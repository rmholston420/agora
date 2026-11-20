"""Async SQLAlchemy engine/session (spec §5, T1.1).

One pooled async engine per process, built from settings. The `now()` helper
lets call sites use the database clock for authoritative timestamps (§6.1).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from agora.db.models import Base
from agora.settings import AgoraSettings


def make_engine(settings: AgoraSettings, *, pool: str = "null") -> AsyncEngine:
    """Create the async engine. NullPool by default: short-lived connections,
    no pool-level state to leak across DBOS workflow re-entrancy (T3.5)."""
    kwargs: dict[str, object] = {"echo": False, "future": True}
    if pool == "null":
        kwargs["poolclass"] = NullPool
    return create_async_engine(settings.AGORA_DATABASE_URL, **kwargs)


def make_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Session factory bound to the engine. expire_on_commit=False so ORM
    objects stay usable after commit without a second round-trip."""
    return async_sessionmaker(engine, expire_on_commit=False)


@asynccontextmanager
async def session_scope(factory: async_sessionmaker[AsyncSession]) -> AsyncIterator[AsyncSession]:
    """Context manager: commit on success, rollback on error."""
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except BaseException:
            await session.rollback()
            raise


def metadata() -> type[Base]:
    """Expose the declarative base class for Alembic autogenerate / schema inspection tests."""
    return Base
