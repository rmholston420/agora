"""ADR-0092 evidence watch: periodic re-gather for existing debates.

A scan re-runs the ADR-0091 gather driver with the room's already-
ingested content hashes pre-seeded, so only genuinely NEW content is
ingested. The outcome is persisted as an alert; the watch never
reopens a room or revises a verdict. The worker's periodic pass calls
`scan_due_watches` (one due watch per tick, oldest scan first).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from agora.core.evidence_gathering import GatherPlan
from agora.db.models import (
    Claim,
    EvidenceWatch,
    EvidenceWatchAlert,
    Run,
    SourceAccessGrant,
    SourceVersion,
)
from agora.db.session import session_scope
from agora.services import evidence_gathering as gather_svc


async def create_watch(
    session: AsyncSession,
    *,
    room_id: str,
    seed_queries: list[str],
    interval_days: int = 7,
    created_by: str = "operator",
) -> EvidenceWatch:
    if not seed_queries or len(seed_queries) > 32:
        raise ValueError("seed_queries must be 1..32 entries")
    if not 1 <= interval_days <= 90:
        raise ValueError("interval_days must be 1..90")
    row = EvidenceWatch(
        room_id=room_id,
        seed_queries=list(seed_queries),
        interval_days=interval_days,
        created_by=created_by,
    )
    session.add(row)
    await session.flush()
    return row


async def due_watches(session: AsyncSession, now: datetime) -> list[EvidenceWatch]:
    """Enabled watches whose last scan is NULL or older than interval."""
    rows = (
        (
            await session.execute(
                select(EvidenceWatch)
                .where(EvidenceWatch.enabled.is_(True))
                .order_by(EvidenceWatch.last_scan_at.asc().nulls_first())
            )
        )
        .scalars()
        .all()
    )
    return [
        w for w in rows if w.last_scan_at is None or w.last_scan_at < now - timedelta(days=w.interval_days)
    ]


async def _seen_hashes(session: AsyncSession, room_id: str) -> set[str]:
    # Sources are global; room scoping lives in source_access_grants.
    rows = (
        (
            await session.execute(
                select(SourceVersion.normalized_hash)
                .join(SourceAccessGrant, SourceAccessGrant.source_version_id == SourceVersion.id)
                .where(SourceAccessGrant.room_id == room_id)
            )
        )
        .scalars()
        .all()
    )
    return {h for h in rows if h}


async def _latest_run_id(session: AsyncSession, room_id: str) -> str | None:
    row = (
        (
            await session.execute(
                select(Run.id).where(Run.room_id == room_id).order_by(Run.created_at.desc()).limit(1)
            )
        )
        .scalars()
        .first()
    )
    return row


async def _latest_claim_id(session: AsyncSession, run_id: str) -> str | None:
    return (
        (
            await session.execute(
                select(Claim.id).where(Claim.run_id == run_id).order_by(Claim.created_at.desc()).limit(1)
            )
        )
        .scalars()
        .first()
    )


async def scan_watch(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    watch_id: str,
    search_fn: Any,
    fetch_fn: Any,
    claim_id: str | None = None,
    now: datetime | None = None,
) -> EvidenceWatchAlert:
    """Run one watch scan and persist its alert. `claim_id` defaults
    to the watch's first claim-bearing run: the gather is scoped to the
    room's latest run; callers that know a specific claim pass it."""
    now = now or datetime.now(UTC)
    async with session_scope(session_factory) as session:
        watch = (
            await session.execute(select(EvidenceWatch).where(EvidenceWatch.id == watch_id))
        ).scalar_one_or_none()
        if watch is None:
            raise LookupError(f"evidence watch {watch_id} not found")
        run_id = await _latest_run_id(session, watch.room_id)
        if run_id is None:
            raise LookupError(f"room {watch.room_id} has no runs to gather against")
        seen = await _seen_hashes(session, watch.room_id)
        effective_claim = claim_id or await _latest_claim_id(session, run_id)
        if effective_claim is None:
            raise LookupError(f"run {run_id} has no claims to gather against")
        plan = GatherPlan(
            claim_id=effective_claim,
            seed_queries=tuple(watch.seed_queries),
            max_sources=5_000,
            batch_size=25,
            max_wall_seconds=3600,
        )
        job = await gather_svc.create_job(session, room_id=watch.room_id, run_id=run_id, plan=plan)
        job_id = job.id

    report = await gather_svc.gather(
        session_factory,
        job_id=job_id,
        search_fn=search_fn,
        fetch_fn=fetch_fn,
        room_id=watch.room_id,
        run_id=run_id,
        granted_by="watch",
        seen_hashes=seen,
    )
    new_unique = max(0, report.unique - len(seen))
    async with session_scope(session_factory) as session:
        watch = (
            await session.execute(select(EvidenceWatch).where(EvidenceWatch.id == watch_id))
        ).scalar_one()
        watch.last_scan_at = now
        alert = EvidenceWatchAlert(
            watch_id=watch_id,
            job_id=job_id,
            new_unique=new_unique,
            total_unique=report.unique,
            stopped_reason=report.stopped_reason,
        )
        session.add(alert)
        await session.flush()
        return alert


async def scan_due_watches(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    search_fn: Any,
    fetch_fn: Any,
    now: datetime | None = None,
) -> list[EvidenceWatchAlert]:
    """One due watch per call (oldest first) — bounded per worker tick."""
    now = now or datetime.now(UTC)
    async with session_factory() as session:
        due = await due_watches(session, now)
    if not due:
        return []
    return [
        await scan_watch(session_factory, watch_id=due[0].id, search_fn=search_fn, fetch_fn=fetch_fn, now=now)
    ]
