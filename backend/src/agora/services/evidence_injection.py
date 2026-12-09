"""Asynchronous evidence injection (§15.6, T5.6).

The operator's ``inject-evidence`` command is accepted with 202 and a
durable job reference; the fetch + persistence happens HERE, on the
worker, so the operator's HTTP response never waits on a network fetch.

Durable semantics (mirrors the §11.4 outbox claim/ack pattern):

- The command's effect transaction creates the job row (``pending``) in
  the SAME transaction as the command receipt — a job exists iff the
  command was accepted (T-ROOM-1 class invariant).
- ``run_pass`` (one worker tick) leases due jobs with
  ``FOR UPDATE SKIP LOCKED`` + a state predicate, so two workers can
  never process the same job twice (duplicate-safe under concurrency).
- A crash between lease and completion leaves the job in
  ``processing``; ``reclaim_expired`` returns expired leases to
  ``pending`` (compare-and-swap on ``lease_expires_at`` so a live lease
  is never stolen). The fetch is at-least-once; ``record_fetch_result``
  dedupes on the (source, hash, normalization version) triple, so a
  re-fetch cannot create a second version.
- Typed fetch outcomes (fetch_failed / unsupported / oversize / empty)
  are TERMINAL: they are the operator's stable machine error, not a
  transient fault to retry. Only unexpected exceptions (transient DB
  errors) back off and retry, with a bounded attempt cap.

Completion emits the ``operator.evidence_injected`` room event (the
event the §7.5 catalog reserves for exactly this — its payload
requires the source_version_id + grant_id that only exist after the
fetch) and advances the command receipt from ``accepted`` to
``completed``/``failed``.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from agora.db.models import (
    CommandReceipt,
    CommandState,
    Event,
    EvidenceInjectionJob,
    Room,
)
from agora.services.evidence import record_fetch_result
from agora.tools.transport import Fetcher, FetchResult

log = logging.getLogger("agora.evidence_injection")

#: Bounded work (§15.6 "asynchronous bounded work").
MAX_ATTEMPTS = 3
_BASE_BACKOFF = timedelta(seconds=2)


@dataclass(frozen=True)
class InjectionReport:
    """One worker-tick pass summary."""

    processed: int
    completed: int
    failed: int


def _utcnow() -> datetime:
    return datetime.now(UTC)


class EvidenceInjectionProcessor:
    """Worker-side processor for operator evidence-injection jobs."""

    def __init__(
        self,
        session_factory: Callable[[], AsyncSession],
        *,
        fetcher: Fetcher | None,
        lease_ttl: timedelta = timedelta(seconds=120),
        pdf_max_pages: int = 200,
        doc_max_chapters: int = 200,
    ) -> None:
        self._session_factory = session_factory
        self._fetcher = fetcher
        self._lease_ttl = lease_ttl
        # P9.3 / ADR-0038: §12.3(14) PDF page budget (operator-configured).
        self._pdf_max_pages = pdf_max_pages
        # ADR-0082: §12.3(14) EPUB chapter budget (operator-configured).
        self._doc_max_chapters = doc_max_chapters

    # --- leasing ---------------------------------------------------------------

    async def _claim_due(self, *, limit: int = 5) -> list[EvidenceInjectionJob]:
        """Lease up to ``limit`` due pending jobs.

        Duplicate-safe: the SELECT is ``FOR UPDATE SKIP LOCKED`` and the
        state change happens in the same transaction, so two concurrent
        claimers can never lease the same job."""
        now = _utcnow()
        expires = now + self._lease_ttl
        jobs: list[EvidenceInjectionJob] = []
        async with self._session_factory() as session:
            try:
                rows = (
                    (
                        await session.execute(
                            select(EvidenceInjectionJob)
                            .where(
                                and_(
                                    EvidenceInjectionJob.state == "pending",
                                    or_(
                                        EvidenceInjectionJob.next_attempt_at.is_(None),
                                        EvidenceInjectionJob.next_attempt_at <= now,
                                    ),
                                )
                            )
                            .order_by(EvidenceInjectionJob.created_at, EvidenceInjectionJob.id)
                            .limit(limit)
                            .with_for_update(skip_locked=True)
                        )
                    )
                    .scalars()
                    .all()
                )
                for row in rows:
                    row.state = "processing"
                    row.attempts += 1
                    row.lease_expires_at = expires
                    jobs.append(row)
                await session.commit()
                # Detach so callers can use the rows after the session closes.
                for row in jobs:
                    session.expunge(row)
                return jobs
            except BaseException:
                await session.rollback()
                raise

    async def reclaim_expired(self, *, limit: int = 50) -> int:
        """Return expired ``processing`` leases to ``pending`` (any owner).

        Compare-and-swap: the UPDATE only applies if ``lease_expires_at``
        is still in the past, so a lease that was renewed in the meantime
        is never stolen. Returns the number of reclaimed rows."""
        now = _utcnow()
        async with self._session_factory() as session:
            try:
                result = await session.execute(
                    update(EvidenceInjectionJob)
                    .where(
                        and_(
                            EvidenceInjectionJob.state == "processing",
                            EvidenceInjectionJob.lease_expires_at.is_not(None),
                            EvidenceInjectionJob.lease_expires_at <= now,
                        )
                    )
                    .values(
                        state="pending",
                        lease_expires_at=None,
                    )
                )
                await session.commit()
                # ``rowcount`` is a runtime attribute of SQLAlchemy's Result.
                return result.rowcount  # type: ignore[attr-defined, no-any-return]
            except BaseException:
                await session.rollback()
                raise

    # --- pass ------------------------------------------------------------------

    async def run_pass(self, *, limit: int = 5) -> InjectionReport:
        """One worker tick: reclaim expired leases, lease + process due jobs.

        Idempotent + no-op when nothing is due (safe to run every tick
        alongside the scheduler/dispatch passes)."""
        await self.reclaim_expired()
        jobs = await self._claim_due(limit=limit)
        completed = 0
        failed = 0
        for job in jobs:
            if await self._process_one(job):
                completed += 1
            else:
                failed += 1
        return InjectionReport(processed=len(jobs), completed=completed, failed=failed)

    # --- processing --------------------------------------------------------------

    async def _process_one(self, job: EvidenceInjectionJob) -> bool:
        """Fetch + persist one job. True on terminal success (ok/duplicate),
        False on terminal failure. Unexpected exceptions are bounded: they
        back off (or terminal-fail after MAX_ATTEMPTS) and the tick goes on."""
        if self._fetcher is None:
            # Hermetic mode (AGORA_MODEL_FAKE): the operator's fetch is a
            # typed denial, mirroring the §9.1 tool path ("network
            # disabled") — a stable machine detail, not a retry.
            await self._finish(
                job,
                state="failed",
                outcome="network_disabled",
                detail="network disabled (fake model mode)",
                receipt_state=CommandState.failed,
            )
            return False
        try:
            fetch: FetchResult = await asyncio.to_thread(self._fetcher.fetch, job.url)
        except Exception as exc:  # noqa: BLE001 — bounded by MAX_ATTEMPTS
            log.warning("evidence injection %s transient fetch failure: %s", job.id, exc)
            await self._backoff(job, error=str(exc)[:10_000])
            return False

        try:
            async with self._session_factory() as session:
                try:
                    # Room lock first: the completion event appends a room_seq,
                    # which must serialize with every other room write (§7.3).
                    room = (
                        await session.execute(select(Room).where(Room.id == job.room_id).with_for_update())
                    ).scalar_one()
                    ev = await record_fetch_result(
                        session,
                        fetch=fetch,
                        canonical_url=job.url,
                        room_id=job.room_id,
                        granted_by="operator",
                        run_id=job.run_id,
                        pdf_max_pages=self._pdf_max_pages,
                        doc_max_chapters=self._doc_max_chapters,
                    )
                    job_row = (
                        await session.execute(
                            select(EvidenceInjectionJob)
                            .where(EvidenceInjectionJob.id == job.id)
                            .with_for_update()
                        )
                    ).scalar_one()
                    if ev.outcome in ("ok", "duplicate") and ev.source_version_id and ev.grant_id:
                        # §7.5: the injected-evidence event carries the version
                        # + grant that only exist after the fetch.
                        room.last_seq += 1
                        event = Event(
                            room_id=job.room_id,
                            room_seq=room.last_seq,
                            run_id=job.run_id,
                            actor_type="operator",
                            actor_id="operator",
                            event_type="operator.evidence_injected",
                            schema_version=1,
                            payload={
                                "source_version_id": ev.source_version_id,
                                "grant_id": ev.grant_id,
                            },
                        )
                        session.add(event)
                        await session.flush()
                        await session.execute(
                            text("SELECT pg_notify(:channel, :message)"),
                            {
                                "channel": "agora.room",
                                "message": json.dumps(
                                    {"room_id": job.room_id, "room_seq": room.last_seq},
                                    separators=(",", ":"),
                                ),
                            },
                        )
                        job_row.state = "completed"
                        job_row.outcome = ev.outcome
                        job_row.source_id = ev.source_id
                        job_row.source_version_id = ev.source_version_id
                        job_row.grant_id = ev.grant_id
                        job_row.passage_count = ev.passage_count
                        job_row.event_id = event.id
                        job_row.detail = None
                        job_row.completed_at = _utcnow()
                        job_row.lease_expires_at = None
                        await self._advance_receipt(session, job, CommandState.completed)
                        await session.commit()
                        return True
                    # Typed terminal failure (fetch_failed / unsupported /
                    # oversize / empty): the operator's stable machine error.
                    job_row.state = "failed"
                    job_row.outcome = ev.outcome
                    job_row.source_id = ev.source_id
                    job_row.detail = ev.detail or ev.code or ev.outcome
                    job_row.completed_at = _utcnow()
                    job_row.lease_expires_at = None
                    await self._advance_receipt(session, job, CommandState.failed)
                    await session.commit()
                    return False
                except BaseException:
                    await session.rollback()
                    raise
        except Exception as exc:  # noqa: BLE001 — bounded by MAX_ATTEMPTS
            log.warning("evidence injection %s persist failure: %s", job.id, exc)
            await self._backoff(job, error=str(exc)[:10_000])
            return False

    # --- terminal / backoff helpers ------------------------------------------------

    async def _finish(
        self,
        job: EvidenceInjectionJob,
        *,
        state: str,
        outcome: str,
        detail: str,
        receipt_state: CommandState,
    ) -> None:
        async with self._session_factory() as session:
            try:
                job_row = (
                    await session.execute(
                        select(EvidenceInjectionJob)
                        .where(EvidenceInjectionJob.id == job.id)
                        .with_for_update()
                    )
                ).scalar_one()
                job_row.state = state
                job_row.outcome = outcome
                job_row.detail = detail
                job_row.completed_at = _utcnow()
                job_row.lease_expires_at = None
                await self._advance_receipt(session, job, receipt_state)
                await session.commit()
            except BaseException:
                await session.rollback()
                raise

    async def _backoff(self, job: EvidenceInjectionJob, *, error: str) -> None:
        """Transient failure: bounded retry (backoff) or terminal after cap."""
        async with self._session_factory() as session:
            try:
                job_row = (
                    await session.execute(
                        select(EvidenceInjectionJob)
                        .where(EvidenceInjectionJob.id == job.id)
                        .with_for_update()
                    )
                ).scalar_one()
                if job_row.attempts >= MAX_ATTEMPTS:
                    job_row.state = "failed"
                    job_row.outcome = "error"
                    job_row.detail = error
                    job_row.completed_at = _utcnow()
                    job_row.lease_expires_at = None
                    await self._advance_receipt(session, job, CommandState.failed)
                else:
                    job_row.state = "pending"
                    job_row.detail = error
                    job_row.lease_expires_at = None
                    backoff = _BASE_BACKOFF * (2 ** (job_row.attempts - 1))
                    job_row.next_attempt_at = _utcnow() + backoff
                await session.commit()
            except BaseException:
                await session.rollback()
                raise

    async def _advance_receipt(
        self, session: AsyncSession, job: EvidenceInjectionJob, state: CommandState
    ) -> None:
        """Advance the durable command receipt (accepted -> completed/failed)."""
        receipt = (
            (
                await session.execute(
                    select(CommandReceipt).where(
                        CommandReceipt.idempotency_key == job.idempotency_key,
                        CommandReceipt.command_kind == "room.inject-evidence",
                    )
                )
            )
            .scalars()
            .first()
        )
        if receipt is not None:
            receipt.state = state
