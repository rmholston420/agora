"""ADR-0091 exhaustive-gathering driver.

Mechanical frontier expansion: seed queries -> search -> batch caps
(core ``plan_batch``) -> hardened fetch -> hash-dedup (core
``CoverageLedger``) -> ingest into the existing evidence store
(``record_fetch_result``). The model, when supplied, judges *batches*
(relevance + follow-up queries), never individual sources.

Stopping is a measured claim: saturation (new-unique rate below
threshold for k consecutive batches), source cap, wall-clock deadline,
or an empty frontier — recorded explicitly in the ``GatherReport``.
Nothing here infers completeness from absence of evidence.

Production adapters (``build_production_adapters``) bind the settings
seams: ``build_search_provider`` + ``HardenedFetcher.from_settings``.
Tests inject fakes.
"""

from __future__ import annotations

import hashlib
import time
from collections.abc import Callable, Sequence
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from agora.core.evidence_gathering import (
    BatchStats,
    CoverageLedger,
    Frontier,
    GatherPlan,
    GatherReport,
    SearchHit,
    is_saturated,
    plan_batch,
)
from agora.db.models import EvidenceGatherJob
from agora.services import evidence as evidence_svc
from agora.tools.transport import FetchResult

SearchFn = Callable[[str], Any]  # async: query -> Sequence[SearchHit]
FetchFn = Callable[[str], Any]  # async: url -> FetchResult
JudgeFn = Callable[[Sequence[SearchHit], CoverageLedger], Sequence[str]]


def plan_from_payload(payload: dict[str, Any]) -> GatherPlan:
    return GatherPlan(
        claim_id=payload["claim_id"],
        seed_queries=tuple(payload.get("seed_queries") or ()),
        max_sources=int(payload.get("max_sources", 5_000)),
        batch_size=int(payload.get("batch_size", 25)),
        per_domain_cap=int(payload.get("per_domain_cap", 20)),
        saturation_threshold=float(payload.get("saturation_threshold", 0.05)),
        saturation_k=int(payload.get("saturation_k", 3)),
        max_wall_seconds=int(payload.get("max_wall_seconds", 3600)),
    )


def plan_to_payload(plan: GatherPlan) -> dict[str, Any]:
    return {
        "claim_id": plan.claim_id,
        "seed_queries": list(plan.seed_queries),
        "max_sources": plan.max_sources,
        "batch_size": plan.batch_size,
        "per_domain_cap": plan.per_domain_cap,
        "saturation_threshold": plan.saturation_threshold,
        "saturation_k": plan.saturation_k,
        "max_wall_seconds": plan.max_wall_seconds,
    }


async def create_job(
    session: AsyncSession, *, room_id: str, run_id: str, plan: GatherPlan
) -> EvidenceGatherJob:
    row = EvidenceGatherJob(
        room_id=room_id, run_id=run_id, claim_id=plan.claim_id, plan=plan_to_payload(plan)
    )
    session.add(row)
    await session.flush()
    return row


def _domain(url: str) -> str:
    return urlparse(url).netloc.lower() or url


async def gather(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    job_id: str,
    search_fn: SearchFn,
    fetch_fn: FetchFn,
    judge_fn: JudgeFn | None = None,
    room_id: str,
    run_id: str,
    granted_by: str,
    now: Callable[[], float] = time.monotonic,
) -> GatherReport:
    """Run one gather job to completion (saturation / cap / deadline /
    frontier empty) and persist the report on the job row."""
    async with session_factory() as session:
        row = (
            await session.execute(select(EvidenceGatherJob).where(EvidenceGatherJob.id == job_id))
        ).scalar_one_or_none()
        if row is None:
            raise LookupError(f"evidence gather job {job_id} not found")
        plan = plan_from_payload(row.plan)
        row.state = "running"
        await session.flush()

    frontier = Frontier(plan.seed_queries)
    ledger = CoverageLedger()
    history: list[BatchStats] = []
    deadline = now() + plan.max_wall_seconds
    stopped_reason = "frontier_empty"

    while len(frontier) > 0 and ledger.unique_count < plan.max_sources:
        if now() >= deadline:
            stopped_reason = "wall_time"
            break
        query = frontier.pop_batch(1)[0]
        hits = await search_fn(query)
        batch = plan_batch(hits, plan, ledger)
        fetched = 0
        for hit in batch:
            if ledger.unique_count >= plan.max_sources:
                break
            fetch = await fetch_fn(hit.url)
            fetched += 1
            if not fetch.ok:
                ledger.record_fetch(hit, None, rejection=fetch.outcome.value)
                continue
            digest = hashlib.sha256(fetch.body).hexdigest()
            verdict = ledger.record_fetch(hit, digest)
            if verdict == "unique":
                async with session_factory() as session:
                    await evidence_svc.record_fetch_result(
                        session,
                        fetch=fetch,
                        canonical_url=fetch.final_url or hit.url,
                        room_id=room_id,
                        run_id=run_id,
                        granted_by=granted_by,
                    )
        history.append(
            BatchStats(fetched=fetched, unique=ledger.unique_count - sum(h.unique for h in history))
        )
        if judge_fn is not None:
            frontier.expand(judge_fn(batch, ledger))
        if is_saturated(history, plan):
            stopped_reason = "saturated"
            break
        if ledger.unique_count >= plan.max_sources:
            stopped_reason = "max_sources"
            break

    report = GatherReport(
        claim_id=plan.claim_id,
        fetched=ledger.fetched,
        unique=ledger.unique_count,
        duplicates=ledger.duplicates,
        rejected=ledger.rejected,
        saturated=stopped_reason == "saturated",
        stopped_reason=stopped_reason,
    )
    async with session_factory() as session:
        row = (
            await session.execute(select(EvidenceGatherJob).where(EvidenceGatherJob.id == job_id))
        ).scalar_one()
        row.state = "completed"
        row.report = {
            "claim_id": report.claim_id,
            "fetched": report.fetched,
            "unique": report.unique,
            "duplicates": report.duplicates,
            "rejected": dict(report.rejected),
            "saturated": report.saturated,
            "stopped_reason": report.stopped_reason,
        }
        await session.flush()
    return report


def build_production_adapters(settings: Any) -> tuple[SearchFn, FetchFn]:
    """Bind the settings seams: search provider + hardened fetcher.

    Search hits are adapted from the tools shape (title/url/snippet)
    to the core shape (url/domain); fetch is the sync hardened
    transport (never raises on policy denial — returns typed
    FetchResult).
    """
    from agora.tools.search import build_search_provider
    from agora.tools.transport import HardenedFetcher

    provider = build_search_provider(settings)
    fetcher = HardenedFetcher.from_settings(settings)

    async def search_fn(query: str) -> list[SearchHit]:
        result = await provider.search(query, limit=25)
        return [SearchHit(hit.url, _domain(hit.url)) for hit in result.hits]

    async def fetch_fn(url: str) -> FetchResult:
        return fetcher.fetch(url)

    return search_fn, fetch_fn
