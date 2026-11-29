"""Async SQLAlchemy engine/session (spec §5, T1.1).

One pooled async engine per process, built from settings. The `now()` helper
lets call sites use the database clock for authoritative timestamps (§6.1).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from urllib.parse import urlparse

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from agora.db.models import Base
from agora.settings import AgoraSettings


def asyncpg_dsn(settings: AgoraSettings) -> str:
    """A raw ``postgresql://`` DSN for a direct asyncpg connection (T3.6).

    The inference gate (§11.3) holds advisory locks on a dedicated
    connection that must NOT come from the pooled engine, so it connects
    straight to Postgres. ``postgresql+asyncpg://`` is rewritten to the
    plain scheme asyncpg expects.
    """
    return _to_asyncpg_dsn(settings.AGORA_DATABASE_URL)


def asyncpg_system_dsn(settings: AgoraSettings) -> str:
    """A raw ``postgresql://`` DSN for the DBOS system database (T4.6 §9.5).

    The runtime activation reconciliation reads ``dbos.workflow_status``
    rows on a dedicated connection (same no-pool discipline as the gate).
    """
    return _to_asyncpg_dsn(settings.DBOS_SYSTEM_DATABASE_URL)


def _to_asyncpg_dsn(url: str) -> str:
    if url.startswith("postgresql+asyncpg://"):
        return url.replace("postgresql+asyncpg://", "postgresql://", 1)
    if url.startswith("postgres://") or url.startswith("postgresql://"):
        return url
    raise ValueError(f"cannot derive asyncpg DSN from {url!r}")


def dsn_host(dsn: str) -> str:
    """Host component of a Postgres DSN (diagnostics only)."""
    return urlparse(dsn).hostname or "?"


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
async def session_scope(
    factory: async_sessionmaker[AsyncSession], *, isolation: str | None = None
) -> AsyncIterator[AsyncSession]:
    """Context manager: commit on success, rollback on error.

    ``isolation`` pins the transaction to a specific isolation level from
    the first statement onward (e.g. ``"REPEATABLE READ"`` so a multi-
    statement read sees one consistent snapshot — spec §16.3). Default
    leaves the engine default (READ COMMITTED).
    """
    async with factory() as session:
        try:
            if isolation is not None:
                await session.execute(text(f"SET TRANSACTION ISOLATION LEVEL {isolation}"))
            yield session
            await session.commit()
        except BaseException:
            await session.rollback()
            raise


def metadata() -> type[Base]:
    """Expose the declarative base class for Alembic autogenerate / schema inspection tests."""
    return Base
