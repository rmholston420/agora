"""Durable capability test jobs (spec §21.5, T7.1).

The operator's ``POST /api/model-profiles/{id}/capability-test`` is accepted
with 202 and a durable job reference; the fingerprinted §21.5 suite runs
HERE, on the worker, against the profile's LIVE endpoint — the operator's
HTTP response never waits on ~70 model calls.

Durable semantics (mirrors §15.6 evidence-injection leasing):

- The job row is created in the SAME transaction as the command receipt —
  a job exists iff the command was accepted.
- ``run_pass`` (one worker tick) leases due jobs with
  ``FOR UPDATE SKIP LOCKED`` + a state predicate, so two workers can never
  process the same job twice.
- A crash between lease and completion leaves the job ``processing``;
  ``reclaim_expired`` returns expired leases to ``pending`` (CAS on
  ``lease_expires_at`` — a live lease is never stolen).
- TERMINAL outcomes are the stable machine error, not a retry:
  ``live_not_authorized`` (operator did not set AGORA_LIVE=1 +
  AGORA_LIVE_AUTH on the worker — §21.5 "operator-authorized live execution
  only"), ``suite_unusable`` (no output mode reached threshold → the report
  is stored with usable=false and live runs stay blocked — §21.5 "If none
  pass, block live runs"). Only unexpected exceptions (transient DB errors)
  back off and retry, with a bounded attempt cap.
- On success the fingerprinted ``capability_reports`` row is stored and the
  command receipt advances to ``completed``; the report's ``usable`` flag is
  what the live dispatch gate (the worker's LiveGateway capability check)
  reads — a passing report is REQUIRED before any live inference.

Live calls are operator-authorized: the probe is constructed with
``live_preflight.require_live`` as its authorize callable, so the FIRST
physical call (the /models fingerprint fetch) is the authorization point.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from agora.db.models import (
    CapabilityReport,
    CapabilityTestJob,
    CommandReceipt,
    CommandState,
    ModelProfileVersion,
)
from agora.live_preflight import LiveNotAuthorized, live_authorized, require_live
from agora.llm import capability_tests as ct
from agora.llm.capability_live import LiveCapabilityProbe
from agora.settings import AgoraSettings

log = logging.getLogger("agora.capability_test")

#: Bounded work: the suite is deterministic and idempotent per profile
#: version, so a retry after a transient DB failure re-runs the whole suite
#: (a second report row is honest — each row is one real test run).
MAX_ATTEMPTS = 2
_BASE_BACKOFF = timedelta(seconds=5)


@dataclass(frozen=True)
class CapabilityReportOut:
    """One worker-tick pass summary."""

    processed: int
    completed: int
    failed: int


def _utcnow() -> datetime:
    return datetime.now(UTC)


class CapabilityTestProcessor:
    """Worker-side processor for operator capability-test jobs."""

    def __init__(
        self,
        session_factory: Callable[[], AsyncSession],
        *,
        settings: AgoraSettings,
        api_key: str,
        lease_ttl: timedelta = timedelta(minutes=10),
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings
        self._api_key = api_key
        self._lease_ttl = lease_ttl

    # --- leasing ---------------------------------------------------------------

    async def _claim_due(self, *, limit: int = 1) -> list[CapabilityTestJob]:
        """Lease up to ``limit`` due pending jobs (duplicate-safe).

        ``limit=1`` by design: the suite saturates the single :8090 slot —
        concurrent capability runs would only steal model capacity from
        each other (and from live research) for ~25 minutes each."""
        now = _utcnow()
        expires = now + self._lease_ttl
        jobs: list[CapabilityTestJob] = []
        async with self._session_factory() as session:
            try:
                rows = (
                    (
                        await session.execute(
                            select(CapabilityTestJob)
                            .where(
                                and_(
                                    CapabilityTestJob.state == "pending",
                                    or_(
                                        CapabilityTestJob.next_attempt_at.is_(None),
                                        CapabilityTestJob.next_attempt_at <= now,
                                    ),
                                )
                            )
                            .order_by(CapabilityTestJob.created_at, CapabilityTestJob.id)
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
                for row in jobs:
                    session.expunge(row)
                return jobs
            except BaseException:
                await session.rollback()
                raise

    async def reclaim_expired(self, *, limit: int = 20) -> int:
        """Return expired ``processing`` leases to ``pending`` (CAS on lease)."""
        now = _utcnow()
        async with self._session_factory() as session:
            try:
                result = await session.execute(
                    update(CapabilityTestJob)
                    .where(
                        and_(
                            CapabilityTestJob.state == "processing",
                            CapabilityTestJob.lease_expires_at.is_not(None),
                            CapabilityTestJob.lease_expires_at <= now,
                        )
                    )
                    .values(state="pending", lease_expires_at=None)
                )
                await session.commit()
                return result.rowcount  # type: ignore[attr-defined, no-any-return]
            except BaseException:
                await session.rollback()
                raise

    # --- pass ------------------------------------------------------------------

    async def run_pass(self) -> CapabilityReportOut:
        """One worker tick: reclaim expired leases, lease + process due jobs."""
        await self.reclaim_expired()
        jobs = await self._claim_due()
        completed = 0
        failed = 0
        for job in jobs:
            if await self._process_one(job):
                completed += 1
            else:
                failed += 1
        return CapabilityReportOut(processed=len(jobs), completed=completed, failed=failed)

    # --- processing ------------------------------------------------------------

    async def _process_one(self, job: CapabilityTestJob) -> bool:
        """Run the fingerprinted §21.5 suite for one job.

        True on a stored report (usable or not — an unusable report is the
        HONEST outcome that keeps live runs blocked), False on a terminal
        denial. Unexpected exceptions are bounded (backoff / terminal)."""
        if self._settings.model_is_fake:
            # Hermetic mode: live capability testing is impossible by
            # definition (the suite probes the LIVE endpoint). Stable typed
            # denial, mirroring the §15.6 evidence-injection path.
            await self._finish(
                job,
                state="failed",
                outcome="live_not_authorized",
                detail="capability testing requires a live model endpoint (AGORA_MODEL_FAKE=0)",
                receipt_state=CommandState.failed,
            )
            return False
        if not live_authorized("model"):
            # §21.5: operator-authorized live execution ONLY. The operator
            # runs the worker with AGORA_LIVE=1 + AGORA_LIVE_AUTH matching
            # AGORA_OPERATOR_TOKEN; otherwise the job terminal-denies.
            await self._finish(
                job,
                state="failed",
                outcome="live_not_authorized",
                detail=(
                    "live capability execution requires the worker to run with "
                    "AGORA_LIVE=1 and AGORA_LIVE_AUTH matching AGORA_OPERATOR_TOKEN"
                ),
                receipt_state=CommandState.failed,
            )
            return False

        try:
            profile = await self._load_profile(job)
            probe = LiveCapabilityProbe(
                profile.endpoint,
                self._api_key,
                model=profile.model_id,
                temperature=profile.temperature,
                top_p=profile.top_p,
                authorize=lambda: require_live("model"),
            )
            # T-SDX-47: the probe must measure the SAME grammar production
            # dispatch serves — workflow.py dispatches the forum family with
            # ``forum_action_schema_text(sdx=settings.AGORA_FEATURE_SOCIAL_
            # DYNAMICS)``; thread the flag so the forum suite validates the v4
            # SDX wire model when the flag is on (flag off = frozen v2).
            report = await ct.run_capability_suite(
                probe,
                input_limit=int(profile.input_limit),
                max_output_tokens=int(profile.output_limit),
                profile_fingerprint=profile.fingerprint,
                family=job.family,
                sdx=bool(self._settings.AGORA_FEATURE_SOCIAL_DYNAMICS) and job.family == "forum",
                # ADR-SDX-038: the long_context probe is prefill-dominated; a
                # CPU fallback lane needs a bigger per-call budget than the
                # GPU-prefill 300 s default (P9-1 (b), report 01a241b8).
                long_context_timeout_s=float(self._settings.AGORA_CAPABILITY_LONG_CONTEXT_TIMEOUT_S),
            )
            report_row = await self._store_report(job, report)
            await self._finish(
                job,
                state="completed",
                outcome="usable" if report.usable else "suite_unusable",
                detail=report.block_reason or "capability suite passed",
                receipt_state=CommandState.completed,
                report_id=report_row,
            )
            log.info(
                "capability test %s: usable=%s mode=%s",
                job.id,
                report.usable,
                report.selected_mode,
            )
            return True
        except LiveNotAuthorized as exc:
            # Race between the pre-check above and the probe's first call —
            # terminal, stable machine detail.
            await self._finish(
                job,
                state="failed",
                outcome="live_not_authorized",
                detail=str(exc),
                receipt_state=CommandState.failed,
            )
            return False
        except Exception as exc:  # noqa: BLE001 — bounded by MAX_ATTEMPTS
            log.warning("capability test %s transient failure: %s", job.id, exc)
            await self._backoff(job, error=str(exc)[:10_000])
            return False

    # --- persistence -----------------------------------------------------------

    async def _load_profile(self, job: CapabilityTestJob) -> ModelProfileVersion:
        async with self._session_factory() as session:
            return (
                await session.execute(
                    select(ModelProfileVersion).where(ModelProfileVersion.id == job.profile_version_id)
                )
            ).scalar_one()

    async def _store_report(self, job: CapabilityTestJob, report: ct.SuiteReport) -> str:
        """Store the fingerprinted report row. Returns the report id."""
        fingerprint = report.fingerprint
        runtime_settings = fingerprint.get("runtime_settings") or {}
        # §21.5: endpoint/model + profile version + known parser/chat
        # template/runtime settings + output mode + suite version. Unknowns
        # stay "unknown" — never fabricated.
        runtime_fp = (
            f"settings={sorted(str(v) for v in runtime_settings.items())};"
            f"schema={fingerprint.get('schema_version', 'unknown')}"
        )[:128]
        row = CapabilityReport(
            profile_version_id=job.profile_version_id,
            server_fingerprint=str(fingerprint.get("server_fingerprint", "unknown"))[:128],
            runtime_fingerprint=runtime_fp,
            suite_version=ct.SUITE_VERSION,
            test_results=report.to_json(),
            selected_mode=report.selected_mode,
            family=report.family,
            usable=report.usable,
        )
        async with self._session_factory() as session:
            try:
                session.add(row)
                await session.flush()
                await session.commit()
                return row.id
            except BaseException:
                await session.rollback()
                raise

    async def _finish(
        self,
        job: CapabilityTestJob,
        *,
        state: str,
        outcome: str,
        detail: str,
        receipt_state: CommandState,
        report_id: str | None = None,
    ) -> None:
        async with self._session_factory() as session:
            try:
                job_row = (
                    await session.execute(
                        select(CapabilityTestJob).where(CapabilityTestJob.id == job.id).with_for_update()
                    )
                ).scalar_one()
                job_row.state = state
                job_row.outcome = outcome
                job_row.detail = detail
                job_row.report_id = report_id
                job_row.completed_at = _utcnow()
                job_row.lease_expires_at = None
                await self._advance_receipt(session, job, receipt_state)
                await session.commit()
            except BaseException:
                await session.rollback()
                raise

    async def _backoff(self, job: CapabilityTestJob, *, error: str) -> None:
        """Transient failure: bounded retry or terminal after the cap."""
        async with self._session_factory() as session:
            try:
                job_row = (
                    await session.execute(
                        select(CapabilityTestJob).where(CapabilityTestJob.id == job.id).with_for_update()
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
                    job_row.next_attempt_at = _utcnow() + _BASE_BACKOFF * (2 ** (job_row.attempts - 1))
                await session.commit()
            except BaseException:
                await session.rollback()
                raise

    async def _advance_receipt(
        self, session: AsyncSession, job: CapabilityTestJob, state: CommandState
    ) -> None:
        """Advance the durable command receipt (accepted -> completed/failed)."""
        receipt = (
            (
                await session.execute(
                    select(CommandReceipt).where(
                        CommandReceipt.idempotency_key == job.idempotency_key,
                        CommandReceipt.command_kind == "model_profile.capability-test",
                    )
                )
            )
            .scalars()
            .first()
        )
        if receipt is not None:
            receipt.state = state
