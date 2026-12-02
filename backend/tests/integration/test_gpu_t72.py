"""T7.2 acceptance (spec §16.2, §19.2/§19.3): GPU telemetry + thermal guard.

Live (TestClient + compose Postgres on 127.0.0.1:5435, integration marker):
  - GET ``/api/telemetry/gpu`` returns the bounded sample window + current
    hold states; empty window reports ``available: false`` (missing
    coverage, never fabricated); invalid ``since`` → stable validation
    error; window beyond 24h → validation error.
  - Seeded ``gpu_samples`` rows round-trip through the API (values intact).
  - GET ``/api/runs/{id}/summary``: 404 unknown run; 200 live view for any
    state (``final`` distinguishes terminal vs. still-accruing), with the
    §19.2 GPU block (peaks, mean power, coverage, thermal holds).
  - The production persist (``persist_sample``) writes the sample row, the
    audit edge, AND ``system_state.thermal_hold`` in one transaction
    (§19.3 "Persist and audit hold/resume").
  - Retention (``prune_old_samples``, §19.5) drops rows older than the
    window and keeps the rest.
"""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from agora.core.ids import new_id
from agora.db.models import (
    GlobalAuditEvent,
    GpuSample,
    Room,
    RoomStatus,
    Run,
    RunState,
    SystemState,
)
from agora.db.session import make_engine, make_session_factory
from agora.llm.gpu_sampler import persist_sample, prune_old_samples
from agora.main import create_app
from agora.settings import AgoraSettings

pytestmark = [pytest.mark.integration]

TOKEN = "op-2x8k4m9p2q7w5e3r1t6y4u8o3i9a5s2d7g1h6j4k8m3"
HOST = "127.0.0.1:8400"
DB_URL = os.environ.get("AGORA_DATABASE_URL", "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora")
SYSTEM_STATE_ID = "00000000-0000-7000-8000-000000000000"


def _settings(**over: Any) -> AgoraSettings:
    base: dict[str, Any] = dict(
        _env_file=None,
        AGORA_ENV="dev",
        AGORA_API_HOST="127.0.0.1",
        AGORA_MODEL_FAKE=True,
        AGORA_MODEL_BASE_URL="http://127.0.0.1:9/v1",
        AGORA_OPERATOR_TOKEN=TOKEN,
        AGORA_DATABASE_URL=DB_URL,
        AGORA_ALLOWED_HOSTS="127.0.0.1:8400",
        AGORA_ALLOWED_ORIGINS="http://127.0.0.1:8400",
    )
    base.update(over)
    return AgoraSettings(**base)  # type: ignore[arg-type]


@pytest.fixture(scope="module")
def client():
    app = create_app(_settings())
    with TestClient(app, headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


@pytest.fixture(scope="module")
def engine():
    return make_engine(_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


def uid() -> str:
    return str(uuid.uuid4())


async def _seed_system_state(session_factory) -> None:
    async with session_factory() as session:
        await session.execute(
            text(
                "INSERT INTO system_state (id, scheduling_hold, kill_generation, "
                "thermal_hold, config_version, created_at) VALUES "
                "(:id, false, 0, false, 1, now()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": SYSTEM_STATE_ID},
        )
        await session.commit()


async def _clear_gpu_samples(session_factory) -> None:
    async with session_factory() as session:
        await session.execute(text("DELETE FROM gpu_samples"))
        await session.execute(text("DELETE FROM global_audit_events WHERE event_type LIKE 'gpu.thermal%'"))
        await session.execute(
            text("UPDATE system_state SET thermal_hold = false WHERE id = :id"),
            {"id": SYSTEM_STATE_ID},
        )
        await session.commit()


async def _seed_sample(
    session_factory,
    ts: datetime,
    *,
    temp: float | None,
    available: bool = True,
) -> str:
    sid = new_id()
    async with session_factory() as session:
        session.add(
            GpuSample(
                id=sid,
                timestamp=ts,
                device_key="gpu:0",
                temperature=temp,
                utilization=12.0,
                used_memory=4 << 30,
                total_memory=32 << 30,
                power=380.0,
                power_limit=450.0,
                sm_clock=2410,
                throttle_reasons=None,
                available=available,
            )
        )
        await session.commit()
    return sid


# --- GET /api/telemetry/gpu -----------------------------------------------------


@pytest.mark.asyncio
async def test_gpu_telemetry_empty_window_reports_unavailable(client: TestClient, session_factory) -> None:
    await _clear_gpu_samples(session_factory)
    await _seed_system_state(session_factory)
    r = client.get("/api/telemetry/gpu")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["sample_count"] == 0
    assert body["samples"] == []
    assert body["available"] is False  # missing coverage, never a fake "ok"
    assert body["thermal_hold"] is False
    assert body["sample_interval_s"] == 2.0
    assert body["pause_temp_c"] == 87.0
    assert body["resume_temp_c"] == 80.0
    assert body["retention_days"] == 14
    assert body["since"]


def test_gpu_telemetry_invalid_since_rejected(client: TestClient) -> None:
    r = client.get("/api/telemetry/gpu", params={"since": "not-a-date"})
    assert r.status_code == 422, r.text


def test_gpu_telemetry_window_capped_at_24h(client: TestClient) -> None:
    old = (datetime.now(UTC) - timedelta(days=3)).isoformat()
    r = client.get("/api/telemetry/gpu", params={"since": old})
    assert r.status_code == 422, r.text


@pytest.mark.asyncio
async def test_gpu_telemetry_returns_seeded_rows(client: TestClient, session_factory) -> None:
    await _clear_gpu_samples(session_factory)
    await _seed_system_state(session_factory)
    base = datetime.now(UTC)
    await _seed_sample(session_factory, base - timedelta(seconds=4), temp=51.0)
    await _seed_sample(session_factory, base - timedelta(seconds=2), temp=52.5)
    await _seed_sample(session_factory, base, temp=None, available=False)

    r = client.get("/api/telemetry/gpu")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["sample_count"] == 3
    assert body["available"] is True  # at least one available sample
    assert [s["temperature"] for s in body["samples"]] == [51.0, 52.5, None]
    assert body["samples"][0]["device_key"] == "gpu:0"
    assert body["samples"][2]["available"] is False


@pytest.mark.asyncio
async def test_gpu_telemetry_reflects_thermal_hold(client: TestClient, session_factory) -> None:
    await _seed_system_state(session_factory)
    async with session_factory() as session:
        await session.execute(
            text("UPDATE system_state SET thermal_hold = true WHERE id = :id"), {"id": SYSTEM_STATE_ID}
        )
        await session.commit()
    r = client.get("/api/telemetry/gpu")
    assert r.status_code == 200
    assert r.json()["thermal_hold"] is True


# --- production persist (§19.3) ---------------------------------------------------


@pytest.mark.asyncio
async def test_persist_sample_writes_row_audit_and_hold(session_factory) -> None:
    await _clear_gpu_samples(session_factory)
    await _seed_system_state(session_factory)

    async with session_factory() as session:
        state = (
            await session.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID))
        ).scalar_one()
        assert state.thermal_hold is False

    now = datetime.now(UTC)
    row = GpuSample(
        id=new_id(),
        timestamp=now,
        device_key="gpu:0",
        temperature=91.0,
        utilization=100.0,
        used_memory=30 << 30,
        total_memory=32 << 30,
        power=440.0,
        power_limit=450.0,
        sm_clock=1800,
        throttle_reasons="hw_thermal_slowdown",
        available=True,
    )
    transitions = [("hold", {"temperature_c": 91.0, "pause_temp_c": 87.0, "resume_temp_c": 80.0})]
    await persist_sample(session_factory, _settings(), row, transitions)

    async with session_factory() as session:
        # Row landed.
        n = (await session.execute(select(GpuSample.id).where(GpuSample.id == row.id))).scalar_one()
        assert n == row.id
        # Audit edge landed.
        ev = (
            (
                await session.execute(
                    select(GlobalAuditEvent).where(GlobalAuditEvent.event_type == "gpu.thermal_hold")
                )
            )
            .scalars()
            .first()
        )
        assert ev is not None
        assert ev.actor_id == "gpu-guard"
        assert ev.payload["temperature_c"] == 91.0
        assert ev.payload["device_key"] == "gpu:0"
        # system_state flipped.
        state = (
            await session.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID))
        ).scalar_one()
        assert state.thermal_hold is True

    # Resume releases it (last transition wins).
    row2 = GpuSample(
        id=new_id(),
        timestamp=now + timedelta(seconds=2),
        device_key="gpu:0",
        temperature=75.0,
        utilization=0.0,
        used_memory=1 << 30,
        total_memory=32 << 30,
        power=60.0,
        power_limit=450.0,
        sm_clock=2410,
        throttle_reasons=None,
        available=True,
    )
    await persist_sample(
        session_factory,
        _settings(),
        row2,
        [("resume", {"temperature_c": 75.0, "pause_temp_c": 87.0, "resume_temp_c": 80.0})],
    )
    async with session_factory() as session:
        state = (
            await session.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID))
        ).scalar_one()
        assert state.thermal_hold is False


# --- run summary (§16.2/§19.2) ----------------------------------------------------


async def _seed_terminal_run(session_factory, *, terminal: bool, temp: float | None = 48.0) -> str:
    room = Room(id=uid(), title=f"t72-{uuid.uuid4().hex[:6]}", mode="research", status=RoomStatus("idle"))
    started = datetime.now(UTC) - timedelta(minutes=3)
    ended = started + timedelta(minutes=2)
    b = {"max_tokens": 1000}
    run = Run(
        id=uid(),
        room_id=room.id,
        state=RunState.completed if terminal else RunState.active,
        phase="SYNTHESIS",
        phase_generation=3,
        config_snapshot={"mode": "research", "budget": b},
        budget=b,
        spent={"tokens": 120},
        reserved={},
        uncertain={},
        started_at=started,
        ended_at=ended if terminal else None,
        stop_reason="synthesis" if terminal else None,
    )
    async with session_factory() as session:
        session.add(room)
        session.add(run)
        await session.commit()
        rid = run.id
    if temp is not None:
        await _seed_sample(session_factory, started + timedelta(seconds=30), temp=temp)
        await _seed_sample(session_factory, started + timedelta(seconds=32), temp=None, available=False)
    return rid


def test_run_summary_404_unknown_run(client: TestClient) -> None:
    r = client.get(f"/api/runs/{uid()}/summary")
    assert r.status_code == 404, r.text


@pytest.mark.asyncio
async def test_run_summary_live_while_non_terminal(client: TestClient, session_factory) -> None:
    await _seed_system_state(session_factory)
    rid = await _seed_terminal_run(session_factory, terminal=False, temp=None)
    r = client.get(f"/api/runs/{rid}/summary")
    # G6: live monitoring view — 200 with final:false, not a terminal-only 503.
    assert r.status_code == 200, r.text
    assert r.json()["final"] is False


@pytest.mark.asyncio
async def test_run_summary_terminal_gpu_block(client: TestClient, session_factory) -> None:
    await _seed_system_state(session_factory)
    rid = await _seed_terminal_run(session_factory, terminal=True, temp=48.0)
    r = client.get(f"/api/runs/{rid}/summary")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["run_id"] == rid
    assert body["final"] is True
    assert body["state"] == "completed"
    assert body["stop_reason"] == "synthesis"
    gpu = body["gpu"]
    assert gpu["available"] is True
    assert gpu["sample_count"] == 1
    assert gpu["peak_temp_c"] == 48.0
    assert gpu["peak_memory_mb"] == 4096.0
    assert gpu["mean_power_w"] == 380.0
    # 2 rows over a 2s span with 1 available → coverage < 1, never fabricated.
    assert 0.0 < gpu["coverage"] < 1.0
    assert gpu["thermal_holds"] == []


# --- retention (§19.5) -------------------------------------------------------------


@pytest.mark.asyncio
async def test_prune_old_samples_drops_only_the_old(session_factory) -> None:
    await _clear_gpu_samples(session_factory)
    now = datetime.now(UTC)
    old_ts = now - timedelta(days=30)  # beyond 14-day retention
    fresh_ts = now - timedelta(days=1)
    old_id = await _seed_sample(session_factory, old_ts, temp=40.0)
    fresh_id = await _seed_sample(session_factory, fresh_ts, temp=41.0)

    pruned = await prune_old_samples(_settings(AGORA_GPU_RETENTION_DAYS=14))
    assert pruned == 1

    async with session_factory() as session:
        ids = (await session.execute(select(GpuSample.id))).scalars().all()
        assert old_id not in ids
        assert fresh_id in ids
