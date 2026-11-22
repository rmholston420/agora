"""T7.2 — GPU telemetry reads (spec §16.2, §19.2).

``GET /api/telemetry/gpu?since=`` — bounded sample window from
``gpu_samples`` (default 1 hour back, max 24 hours), each row plus the
current guard state. When the sampler has never produced a sample (NVML
unavailable / fake mode) the response is ``available: false`` with a
reason — a live acceptance report must state missing coverage rather
than claim monitoring passed (§19.2).

No REST route exists for releasing the thermal hold: §19.3 requires the
operator override to be "explicit and audited" and the §15/§16.2 tables
name no such command, so it lives in the service layer
(``MutationService.release_thermal_hold``) — same class as the
scheduling-hold release.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Request
from sqlalchemy import select

from agora.api import common
from agora.db.models import GpuSample, SystemState
from agora.db.session import session_scope
from agora.services.mutations import SYSTEM_STATE_ID

router = APIRouter(tags=["telemetry"])

DEFAULT_WINDOW_S = 3600
MAX_WINDOW_S = 24 * 3600


def _ts(value: Any) -> str | None:
    return value.isoformat() if hasattr(value, "isoformat") else (str(value) if value is not None else None)


@router.get("/api/telemetry/gpu")
async def gpu_telemetry(request: Request, since: str | None = None) -> Any:
    """Bounded ``gpu_samples`` window (§16.2) + current hold state."""
    settings = request.app.state.settings
    if since is not None:
        try:
            since_dt = datetime.fromisoformat(since)
        except ValueError as exc:
            raise common.validation_http("since must be ISO-8601 (e.g. 2026-11-22T12:00:00+00:00)") from exc
        if since_dt.tzinfo is None:
            since_dt = since_dt.replace(tzinfo=UTC)
    else:
        since_dt = datetime.now(UTC) - timedelta(seconds=DEFAULT_WINDOW_S)
    window = datetime.now(UTC) - since_dt
    if window.total_seconds() > MAX_WINDOW_S:
        raise common.validation_http(f"window larger than the {MAX_WINDOW_S // 3600}h maximum")

    async with session_scope(request.app.state.session_factory) as session:
        rows = (
            (
                await session.execute(
                    select(GpuSample)
                    .where(GpuSample.timestamp >= since_dt)
                    .order_by(GpuSample.timestamp.asc())
                )
            )
            .scalars()
            .all()
        )
        system = (
            (await session.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID)))
            .scalars()
            .first()
        )
    samples = [
        {
            "timestamp": _ts(r.timestamp),
            "device_key": r.device_key,
            "temperature": r.temperature,
            "utilization": r.utilization,
            "used_memory": r.used_memory,
            "total_memory": r.total_memory,
            "power": r.power,
            "power_limit": r.power_limit,
            "sm_clock": r.sm_clock,
            "throttle_reasons": r.throttle_reasons,
            "available": r.available,
        }
        for r in rows
    ]
    return {
        "available": any(s["available"] for s in samples),
        "since": since_dt.isoformat(),
        "sample_count": len(rows),
        "samples": samples,
        "thermal_hold": bool(system.thermal_hold) if system is not None else False,
        "scheduling_hold": bool(system.scheduling_hold) if system is not None else False,
        "sample_interval_s": settings.AGORA_GPU_SAMPLE_S,
        "pause_temp_c": settings.AGORA_GPU_PAUSE_TEMP_C,
        "resume_temp_c": settings.AGORA_GPU_RESUME_TEMP_C,
        "retention_days": settings.AGORA_GPU_RETENTION_DAYS,
    }
