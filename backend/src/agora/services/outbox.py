"""Durable outbox (spec §11.4, T1.4).

Outbox rows are written inside the enclosing effect's transaction (mutation
service step 8): an outbox intent exists iff the effect commits. Dispatch is
at-least-once; consumers deduplicate on the outbox row's stable
``deduplication_key`` (T-REC-3: duplicate delivery creates one logical
activation).

Operations:
- ``claim_eligible``: lease pending rows due for delivery using
  ``FOR UPDATE SKIP LOCKED`` + a state predicate (duplicate-safe under
  concurrency).
- ``ack``: mark a leased row dispatched (terminal success).
- ``fail``: increment attempts, apply exponential backoff; terminal
  ``failed`` after ``max_attempts``.
- ``reclaim_expired``: atomically return expired leases to pending
  (compare-and-swap on ``lease_expires_at`` so a live lease is never
  stolen).
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import and_, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from agora.db.models import Outbox, OutboxState


@dataclass(frozen=True)
class OutboxItem:
    """A leased outbox row handed to a dispatcher."""

    id: str
    kind: str
    payload: dict[str, Any]
    deduplication_key: str
    attempts: int


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _test_barrier(item_ids: list[str]) -> None:
    """EXP REQ 20 F1/F4 test-only kill barrier (design: dd233dd).

    Inert no-op unless ``AGORA_TEST_BARRIER_DIR`` is set. When set, writes
    ``claim-entered`` (with the leased item ids) into the barrier dir and
    blocks until a ``go`` file appears, then returns and the enclosing
    transaction commits. A SIGKILL while blocked leaves the lease UPDATE
    uncommitted, so Postgres rolls it back — exactly the F1 boundary
    (claim decided, no durable lease yet). Timeout raises ``TimeoutError``
    (the caller's ``except BaseException`` rolls back). Production never
    sets the env var, so this function returns immediately on every
    real claim. Blocking is synchronous by design: the harness drives
    the process, not the event loop.
    """
    barrier_dir = os.environ.get("AGORA_TEST_BARRIER_DIR")
    if not barrier_dir:
        return
    directory = Path(barrier_dir)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "claim-entered").write_text("\n".join(item_ids) + "\n", encoding="utf-8")
    timeout = float(os.environ.get("AGORA_TEST_BARRIER_TIMEOUT", "60"))
    deadline = time.monotonic() + timeout
    while not (directory / "go").exists():
        if time.monotonic() > deadline:
            raise TimeoutError(f"test barrier in {directory} not released within {timeout}s")
        time.sleep(0.05)


class OutboxService:
    """Durable outbox operations. DB-bound; short transactions only."""

    def __init__(
        self,
        session_factory: Callable[[], AsyncSession],
        *,
        lease_ttl: timedelta = timedelta(seconds=60),
        max_attempts: int = 5,
        base_backoff: timedelta = timedelta(seconds=1),
    ) -> None:
        self._session_factory = session_factory
        self._lease_ttl = lease_ttl
        self._max_attempts = max_attempts
        self._base_backoff = base_backoff

    # --- leasing ---------------------------------------------------------------

    async def claim_eligible(
        self, owner: str, *, limit: int = 10, kind: str | None = None
    ) -> list[OutboxItem]:
        """Lease up to ``limit`` due pending rows for ``owner``.

        Duplicate-safe: the SELECT is ``FOR UPDATE SKIP LOCKED`` and the
        UPDATE requires ``state = 'pending'`` in the same transaction, so two
        concurrent claimers can never lease the same row (T1.4 acceptance).
        Rows in ``leased`` with an expired lease are NOT eligible here; they
        must first be reclaimed via :meth:`reclaim_expired`.

        ``kind`` (P9.7 / ADR-0042): when set, only rows of that outbox kind
        are claimed. Each dispatcher claims ONLY its own kind (the activation
        dispatcher and the consequential dispatcher share one outbox table and
        one ``reclaim_expired`` pass but must not steal each other's rows).
        """
        now = _utcnow()
        expires = now + self._lease_ttl
        items: list[OutboxItem] = []
        async with self._session_factory() as session:
            try:
                predicate = and_(
                    Outbox.state == OutboxState.pending,
                    or_(
                        Outbox.next_attempt_at.is_(None),
                        Outbox.next_attempt_at <= now,
                    ),
                )
                if kind is not None:
                    predicate = and_(predicate, Outbox.kind == kind)
                rows = (
                    (
                        await session.execute(
                            select(Outbox)
                            .where(predicate)
                            .order_by(Outbox.created_at, Outbox.id)
                            .limit(limit)
                            .with_for_update(skip_locked=True)
                        )
                    )
                    .scalars()
                    .all()
                )
                for row in rows:
                    if row.state != OutboxState.pending:
                        continue
                    row.state = OutboxState.leased
                    row.lease_owner = owner
                    row.lease_expires_at = expires
                    row.attempts += 1
                    items.append(
                        OutboxItem(
                            id=row.id,
                            kind=row.kind,
                            payload=row.payload,
                            deduplication_key=row.deduplication_key,
                            attempts=row.attempts,
                        )
                    )
                # EXP REQ 20 F1/F4 barrier: lease decided, not yet committed.
                # No-op unless AGORA_TEST_BARRIER_DIR is set (tests only).
                _test_barrier([item.id for item in items])
                await session.commit()
                return items
            except BaseException:
                await session.rollback()
                raise

    # --- acknowledgment / failure ----------------------------------------------

    async def ack(self, item_id: str, owner: str) -> bool:
        """Terminal success: leased -> dispatched. True iff this owner held
        the (unexpired) lease."""
        return await self._lease_transition(item_id, owner, to=OutboxState.dispatched, clear_owner=True)

    async def fail(self, item_id: str, owner: str, *, error: str) -> bool:
        """Record a dispatch failure: back off (pending) or terminal failed.
        True iff this owner held the (unexpired) lease."""
        now = _utcnow()
        async with self._session_factory() as session:
            try:
                row = await self._leased_row(session, item_id, owner, now)
                if row is None:
                    await session.rollback()
                    return False
                row.last_error = error[:10_000]
                if row.attempts >= self._max_attempts:
                    row.state = OutboxState.failed
                    row.lease_owner = None
                    row.lease_expires_at = None
                else:
                    row.state = OutboxState.pending
                    row.lease_owner = None
                    row.lease_expires_at = None
                    backoff = self._base_backoff * (2 ** (row.attempts - 1))
                    row.next_attempt_at = now + backoff
                await session.commit()
                return True
            except BaseException:
                await session.rollback()
                raise

    # --- expired lease reclamation -----------------------------------------------

    async def reclaim_expired(self, owner: str, *, limit: int = 50) -> int:
        """Return expired leases to pending (safe to run from any owner).

        Compare-and-swap: the UPDATE only applies if ``lease_expires_at`` is
        still in the past, so a lease that was renewed in the meantime is
        never stolen. Returns the number of reclaimed rows."""
        now = _utcnow()
        async with self._session_factory() as session:
            try:
                result = await session.execute(
                    update(Outbox)
                    .where(
                        and_(
                            Outbox.state == OutboxState.leased,
                            Outbox.lease_expires_at.is_not(None),
                            Outbox.lease_expires_at <= now,
                        )
                    )
                    .values(
                        state=OutboxState.pending,
                        lease_owner=None,
                        lease_expires_at=None,
                        last_error=text("COALESCE(last_error, 'lease expired')"),
                    )
                )
                await session.commit()
                # ``rowcount`` is a runtime attribute of SQLAlchemy's Result that
                # the mypy plugin does not resolve on the narrowed ORM result.
                return result.rowcount  # type: ignore[attr-defined, no-any-return]
            except BaseException:
                await session.rollback()
                raise

    # --- shared helpers ------------------------------------------------------------

    async def _leased_row(
        self, session: AsyncSession, item_id: str, owner: str, now: datetime
    ) -> Outbox | None:
        row = (
            await session.execute(select(Outbox).where(Outbox.id == item_id).with_for_update())
        ).scalar_one_or_none()
        if row is None:
            return None
        if row.state != OutboxState.leased or row.lease_owner != owner:
            return None
        if row.lease_expires_at is not None and row.lease_expires_at > now:
            return row
        return None

    async def _lease_transition(
        self, item_id: str, owner: str, *, to: OutboxState, clear_owner: bool
    ) -> bool:
        now = _utcnow()
        async with self._session_factory() as session:
            try:
                row = await self._leased_row(session, item_id, owner, now)
                if row is None:
                    await session.rollback()
                    return False
                row.state = to
                if clear_owner:
                    row.lease_owner = None
                    row.lease_expires_at = None
                await session.commit()
                return True
            except BaseException:
                await session.rollback()
                raise
