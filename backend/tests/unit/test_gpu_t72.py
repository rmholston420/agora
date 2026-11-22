"""T7.2 unit tests: thermal guard, sampler loop, snapshots, summary,
settings validation — all with injected backends/recorders (no GPU, no
DB). Acceptance: "injected samples cover hysteresis/missing data"."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from agora.llm import gpu_sampler
from agora.llm.gpu_guard import (
    GuardDecision,
    ThermalGuard,
    decode_throttle_reasons,
    gpu_summary,
)
from agora.llm.gpu_sampler import GpuReading, GpuSampler
from agora.settings import AgoraSettings, UnsafeSettingsError


def _settings(**kw: object) -> AgoraSettings:
    return AgoraSettings(_env_file=None, **kw)  # type: ignore[arg-type]


# --- ThermalGuard: hysteresis -------------------------------------------------


def test_hold_after_three_consecutive_hot_samples() -> None:
    g = ThermalGuard()  # pause=87, resume=80, 3 consecutive
    assert g.step(86.9).transition is None
    assert g.step(87.0).transition is None  # 1
    assert g.step(88.0).transition is None  # 2
    d = g.step(87.0)  # 3 → hold edge
    assert d.transition == "hold"
    assert d.held and g.held


def test_cold_sample_resets_consecutive_counter() -> None:
    g = ThermalGuard()
    g.step(90.0)
    g.step(91.0)
    g.step(60.0)  # resets
    g.step(90.0)
    g.step(91.0)
    d = g.step(92.0)  # only 3rd of a NEW run
    assert d.transition == "hold"


def test_hysteresis_band_holds_between_resume_and_pause() -> None:
    g = ThermalGuard()
    for _ in range(3):
        g.step(95.0)
    assert g.held
    # 81° is in the band (>= resume 80, < pause 87): hold continues.
    d = g.step(81.0)
    assert d.held and d.transition is None
    # strictly below 80 → resume edge.
    d = g.step(79.9)
    assert d.transition == "resume" and not d.held


def test_missing_samples_never_count_as_cool() -> None:
    g = ThermalGuard()
    g.step(90.0)
    g.step(91.0)
    # Missing data must not clear the consecutive-hot run…
    d = g.step(None)
    assert d.held is False and d.transition is None
    d = g.step(92.0)  # …the 3rd consecutive real hot sample still holds.
    assert d.transition == "hold" and d.held
    # …and must not release a hold either.
    d = g.step(None)
    assert d.held and d.transition is None


def test_guard_rejects_inverted_hysteresis() -> None:
    with pytest.raises(ValueError, match="hysteresis"):
        ThermalGuard(pause_temp_c=80.0, resume_temp_c=87.0)
    with pytest.raises(ValueError, match="consecutive"):
        ThermalGuard(consecutive_pause_samples=0)


def test_guard_decision_shape() -> None:
    d = GuardDecision(held=True, transition="hold")
    assert (d.held, d.transition) == (True, "hold")
    d2 = GuardDecision(held=False)
    assert d2.transition is None


def test_invalid_settings_hysteresis_rejected() -> None:
    s = _settings(AGORA_GPU_PAUSE_TEMP_C=80.0, AGORA_GPU_RESUME_TEMP_C=87.0)
    with pytest.raises(UnsafeSettingsError, match="hysteresis"):
        s.validate_safety()
    ok = _settings(AGORA_GPU_PAUSE_TEMP_C=90.0, AGORA_GPU_RESUME_TEMP_C=85.0)
    ok.validate_safety()  # positive band passes


# --- throttle decoding ---------------------------------------------------------


def test_decode_throttle_reasons_distinguishes_none_and_zero() -> None:
    assert decode_throttle_reasons(None) is None
    assert decode_throttle_reasons(0) == ""
    # 1 (gpu_idle) + 2 (user_defined_clocks), sorted by bit order.
    assert decode_throttle_reasons(1 + 2) == "gpu_idle,user_defined_clocks"
    assert decode_throttle_reasons(128) == "hw_power_brake_slowdown"
    # 1024 = reliability (the flag the live 5090 reports at idle).
    assert decode_throttle_reasons(1024) == "reliability"


# --- sampler with injected backend --------------------------------------------


class ScriptedBackend:
    """Injectable device backend: scripted readings (None = read failure)."""

    unavailable_reason: str | None = None

    def __init__(self, readings: list[GpuReading | None]) -> None:
        self.readings = list(readings)

    def available(self) -> bool:
        return bool(self.readings)

    def read(self) -> GpuReading | None:
        if not self.readings:
            return None
        return self.readings.pop(0)


def _reading(temp: float | None, *, t: datetime | None = None, available: bool = True) -> GpuReading:
    return GpuReading(
        timestamp=t or datetime.now(UTC),
        temperature=temp,
        utilization=10.0,
        used_memory=2 << 30,
        total_memory=32 << 30,
        power=400.0,
        power_limit=450.0,
        sm_clock=2410,
        throttle_bits=None,
        available=available,
    )


@pytest.mark.asyncio
async def test_sampler_persists_rows_and_holds() -> None:
    persisted: list[tuple[Any, list[tuple[str, dict[str, Any]]]]] = []

    async def persist(row: Any, transitions: list[tuple[str, dict[str, Any]]]) -> None:
        persisted.append((row, transitions))

    # 85 < 87 (no run), then three consecutive ≥87 → hold on the 3rd (90);
    # the final 80 sits in the hysteresis band (not strictly < 80) → held.
    readings = [_reading(85.0), _reading(88.0), _reading(89.0), _reading(90.0), _reading(80.0)]
    backend = ScriptedBackend(readings)
    sam = GpuSampler(_settings(AGORA_GPU_SAMPLE_S=0.05), backend=backend, persist=persist)
    assert sam.available
    for _ in range(len(readings)):
        assert await sam.sample_once() is not None
    assert len(persisted) == 5
    hold_events = [t for _, ts in persisted for t in ts if t[0] == "hold"]
    assert len(hold_events) == 1
    assert hold_events[0][1]["temperature_c"] == 90.0
    assert sam.guard.held


@pytest.mark.asyncio
async def test_sampler_missing_data_row_is_available_false_and_noop_guard() -> None:
    persisted: list[tuple[Any, list[tuple[str, dict[str, Any]]]]] = []

    async def persist(row: Any, transitions: list[tuple[str, dict[str, Any]]]) -> None:
        persisted.append((row, transitions))

    readings = [_reading(90.0), None, _reading(91.0), _reading(92.0)]
    sam = GpuSampler(_settings(AGORA_GPU_SAMPLE_S=0.05), backend=ScriptedBackend(readings), persist=persist)
    for _ in range(4):
        assert await sam.sample_once() is not None
    rows = [r for r, _ in persisted]
    # The failed read produced an available=False row (missing data recorded,
    # not fabricated).
    assert rows[1].available is False
    assert rows[1].temperature is None
    # Missing sample did not count against the hold: the three real hot
    # samples → exactly one hold edge (the None neither extended nor cleared).
    assert sum(1 for _, ts in persisted for t in ts if t[0] == "hold") == 1
    assert sam.guard.held


@pytest.mark.asyncio
async def test_sampler_unavailable_reports_once_and_no_samples() -> None:
    persisted: list[Any] = []

    class Dead:
        unavailable_reason: str | None = "nvmlInit failed: no driver"

        def available(self) -> bool:
            return False

        def read(self) -> GpuReading | None:
            return None

    async def persist(row: Any, transitions: list) -> None:
        persisted.append(row)

    sam = GpuSampler(_settings(), backend=Dead(), persist=persist)
    assert not sam.available
    assert sam.unavailable_reason == "nvmlInit failed: no driver"
    assert await sam.sample_once() is None  # no rows, no guard steps
    assert persisted == []
    await sam.stop()  # no task was started → no-op


@pytest.mark.asyncio
async def test_sampler_loop_runs_and_stops_cleanly() -> None:
    persisted: list[Any] = []

    async def persist(row: Any, transitions: list) -> None:
        persisted.append(row)

    sam = GpuSampler(
        _settings(AGORA_GPU_SAMPLE_S=0.02),
        backend=ScriptedBackend([_reading(50.0)] * 30),
        persist=persist,
    )
    sam.start()
    await asyncio.sleep(0.15)
    await sam.stop()
    assert len(persisted) >= 2
    # A read failure mid-stream must not crash the loop.
    sam2 = GpuSampler(
        _settings(AGORA_GPU_SAMPLE_S=0.02),
        backend=ScriptedBackend([_reading(50.0), None, _reading(51.0)]),
        persist=persist,
    )
    sam2.start()
    await asyncio.sleep(0.1)
    await sam2.stop()


def test_start_is_noop_when_unavailable() -> None:
    class Dead:
        unavailable_reason: str | None = "no driver"

        def available(self) -> bool:
            return False

        def read(self) -> GpuReading | None:
            return None

    sam = GpuSampler(_settings(), backend=Dead())
    sam.start()
    assert sam._task is None  # noqa: SLF001 — internal: loop must not run


def test_snapshot_returns_dict_or_none() -> None:
    sam = GpuSampler(_settings(), backend=ScriptedBackend([_reading(61.5)]))
    snap = sam.snapshot()
    assert snap is not None
    assert snap["temp_c"] == 61.5
    assert snap["mem_total_mb"] == 32 * 1024
    assert set(snap) == {
        "t_ms",
        "temp_c",
        "util_pct",
        "mem_used_mb",
        "mem_total_mb",
        "power_w",
        "sm_clock_mhz",
        "throttle_reasons",
    }
    # No readings left → snapshot is None (missing coverage, not fake data).
    assert sam.snapshot() is None

    class Dead:
        unavailable_reason: str | None = "no driver"

        def available(self) -> bool:
            return False

        def read(self) -> GpuReading | None:
            return None

    assert GpuSampler(_settings(), backend=Dead()).snapshot() is None


def test_snapshot_survives_backend_exception() -> None:
    class Exploding:
        unavailable_reason: str | None = None

        def available(self) -> bool:
            return True

        def read(self) -> GpuReading | None:
            raise RuntimeError("driver wedged")

    # Telemetry must never raise into the dispatch path.
    assert GpuSampler(_settings(), backend=Exploding()).snapshot() is None


# --- gpu_summary (run-summary GPU block) ----------------------------------------


def _row(
    t: float | None, ts: datetime, available: bool = True, throttle: str | None = None
) -> dict[str, Any]:
    return {
        "timestamp": ts,
        "available": available,
        "temperature": t,
        "used_memory": 1 << 30,
        "power": 300.0,
        "throttle_reasons": throttle,
    }


def test_summary_empty_window_reports_unavailable_not_zero() -> None:
    s = gpu_summary([])
    assert s["available"] is False
    assert s["coverage"] is None
    assert s["peak_temp_c"] is None
    assert s["sample_count"] == 0


def test_summary_peaks_mean_power_and_coverage() -> None:
    base = datetime(2026, 11, 22, 12, 0, tzinfo=UTC)
    rows = [
        _row(50.0, base + timedelta(seconds=2 * i), throttle="sw_thermal_slowdown" if i == 2 else None)
        for i in range(6)
    ]
    s = gpu_summary(rows, expected_interval_s=2.0)
    assert s["available"] is True
    assert s["sample_count"] == 6
    assert s["peak_temp_c"] == 50.0
    assert s["peak_memory_mb"] == 1024.0
    assert s["mean_power_w"] == 300.0
    assert s["coverage"] == 1.0
    assert [e["reasons"] for e in s["throttle_events"]] == ["sw_thermal_slowdown"]


def test_summary_coverage_degrades_when_samples_missing() -> None:
    base = datetime(2026, 11, 22, 12, 0, tzinfo=UTC)
    rows = [
        _row(50.0, base),
        _row(None, base + timedelta(seconds=2), available=False),  # gap
        _row(51.0, base + timedelta(seconds=4)),
    ]
    s = gpu_summary(rows, expected_interval_s=2.0)
    assert s["sample_count"] == 2
    # 3 expected samples over a 4s span, 2 available → 2/3 coverage.
    assert s["coverage"] == pytest.approx(2 / 3, abs=0.01)


# --- production persist helper (pure shape check, no DB) -------------------------


def test_persist_helper_shape() -> None:
    # self_guard_held_after: last transition wins.
    assert gpu_sampler.self_guard_held_after([]) is False
    assert gpu_sampler.self_guard_held_after([("resume", {})]) is False
    assert gpu_sampler.self_guard_held_after([("resume", {}), ("hold", {})]) is True
