"""T7.2 / §19.2: GPU sampler (NVML through ``nvidia-ml-py``).

Runs in the worker process. Two responsibilities:

* **Sampling loop** — every ``AGORA_GPU_SAMPLE_S`` (default 2s) record
  temperature, used/total VRAM, utilization, power, power limit, SM clock
  and throttle reasons to ``gpu_samples``.
* **Thermal guard** — feed each sample's temperature through
  :class:`agora.llm.gpu_guard.ThermalGuard`; persist + audit the hold/resume
  transitions (``system_state.thermal_hold`` + ``global_audit_events``).

NVML availability (§19.2): if NVML cannot be initialized, the sampler
reports unavailable ONCE, records no samples, and disables itself — it must
not crash the worker or unrelated behavior. Live acceptance reports must
state missing coverage rather than claim monitoring passed.

The device reader is an injectable backend (``NvmlBackend``/protocol), so
hysteresis and missing-data paths are unit-testable without a GPU.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

from sqlalchemy import delete, select

from agora.core.ids import new_id
from agora.db.models import GlobalAuditEvent, GpuSample, SystemState
from agora.llm.gpu_guard import ThermalGuard, decode_throttle_reasons
from agora.settings import AgoraSettings

log = logging.getLogger("agora.gpu")

SYSTEM_STATE_ID = "00000000-0000-7000-8000-000000000000"
DEVICE_KEY = "gpu:0"


@dataclass(frozen=True)
class GpuReading:
    """One device sample (``None`` fields = not measurable)."""

    timestamp: datetime
    temperature: float | None
    utilization: float | None
    used_memory: int | None
    total_memory: int | None
    power: float | None
    power_limit: float | None
    sm_clock: int | None
    throttle_bits: int | None
    available: bool = True

    def to_row(self, device_key: str) -> GpuSample:
        return GpuSample(
            id=new_id(),
            timestamp=self.timestamp,
            device_key=device_key,
            temperature=self.temperature,
            utilization=self.utilization,
            used_memory=self.used_memory,
            total_memory=self.total_memory,
            power=self.power,
            power_limit=self.power_limit,
            sm_clock=self.sm_clock,
            throttle_reasons=decode_throttle_reasons(self.throttle_bits),
            available=self.available,
        )


class DeviceBackend(Protocol):
    """NVML seam: one device's readings. ``available()`` is False when the
    backend cannot measure (uninitialized / driver gone)."""

    unavailable_reason: str | None

    def available(self) -> bool: ...

    def read(self) -> GpuReading | None:
        """One reading, or ``None`` when a measurement failed."""
        ...


class NvmlBackend:
    """Real NVML device reader (``nvidia-ml-py``).

    ``nvmlInit()`` failure → permanently unavailable (reported once by the
    sampler). Per-read NVML errors degrade to ``available=False`` for that
    sample rather than raising (the driver can drop at runtime).
    """

    def __init__(self, index: int = 0) -> None:
        self._index = index
        self._handle: Any = None
        self.unavailable_reason: str | None = None
        self._nvml: Any = None
        with contextlib.suppress(ImportError):
            import pynvml

            self._nvml = pynvml
        self._init()

    def _init(self) -> None:
        if self._nvml is None:
            self.unavailable_reason = "nvidia-ml-py not installed"
            return
        try:
            self._nvml.nvmlInit()
            self._handle = self._nvml.nvmlDeviceGetHandleByIndex(self._index)
        except Exception as exc:  # noqa: BLE001 — NVML raises a family of errors
            self._nvml = None
            self.unavailable_reason = f"nvmlInit failed: {exc}"

    def available(self) -> bool:
        return self._handle is not None

    def read(self) -> GpuReading | None:
        if self._handle is None:
            return None
        nvml = self._nvml
        h = self._handle
        now = datetime.now(UTC)

        def _get(fn: Any, *args: Any) -> Any:
            try:
                return fn(h, *args)
            except Exception:  # noqa: BLE001 — per-metric NVML errors
                return None

        temp = _get(nvml.nvmlDeviceGetTemperature, nvml.NVML_TEMPERATURE_GPU)
        util = _get(nvml.nvmlDeviceGetUtilizationRates)
        mem = _get(nvml.nvmlDeviceGetMemoryInfo)
        power = _get(nvml.nvmlDeviceGetPowerUsage)
        power_limit = _get(nvml.nvmlDeviceGetEnforcedPowerLimit)
        clock = _get(nvml.nvmlDeviceGetClockInfo, nvml.NVML_CLOCK_SM)
        throttle = _get(nvml.nvmlDeviceGetCurrentClocksThrottleReasons)
        if temp is None and util is None and mem is None:
            # Nothing measurable: the device dropped. Mark unavailable for
            # this sample (the guard treats it as missing data).
            return GpuReading(now, None, None, None, None, None, None, None, None, available=False)
        return GpuReading(
            timestamp=now,
            temperature=float(temp) if temp is not None else None,
            utilization=float(util.gpu) if util is not None else None,
            used_memory=int(mem.used) if mem is not None else None,
            total_memory=int(mem.total) if mem is not None else None,
            power=power / 1000.0 if power is not None else None,
            power_limit=power_limit / 1000.0 if power_limit is not None else None,
            sm_clock=int(clock) if clock is not None else None,
            throttle_bits=int(throttle) if throttle is not None else None,
        )


class GpuSampler:
    """Sampling loop + thermal guard + retention.

    ``persist`` is an injected coroutine ``(row: GpuSample, transitions:
    list[tuple[str, dict[str, Any]]]) -> None`` — production wires it to a session
    that also persists ``system_state.thermal_hold`` and audit rows; tests
    inject a recorder. Keeping the DB out of this class makes the hysteresis
    and missing-data acceptance paths testable without Postgres.
    """

    def __init__(
        self,
        settings: AgoraSettings,
        *,
        backend: DeviceBackend | None = None,
        persist: Callable[..., Awaitable[None]] | None = None,
    ) -> None:
        self._settings = settings
        self._guard = ThermalGuard(
            pause_temp_c=settings.AGORA_GPU_PAUSE_TEMP_C,
            resume_temp_c=settings.AGORA_GPU_RESUME_TEMP_C,
        )
        self._backend = backend if backend is not None else NvmlBackend()
        self._persist = persist
        self._task: asyncio.Task[None] | None = None
        self._unavailable_reported = False
        self.available = self._backend.available()
        self.unavailable_reason: str | None = None
        if not self.available:
            self.unavailable_reason = self._backend.unavailable_reason
            log.warning(
                "GPU telemetry UNAVAILABLE: %s — sampling disabled, "
                "live reports must state missing coverage (§19.2)",
                self.unavailable_reason,
            )

    @property
    def guard(self) -> ThermalGuard:
        return self._guard

    async def _persist_sample(self, row: GpuSample, transitions: list[tuple[str, dict[str, Any]]]) -> None:
        if self._persist is None:
            return
        await self._persist(row, transitions)

    async def sample_once(self) -> GpuSample | None:
        """One sample + guard step (also used by the retention/tests)."""
        if not self.available:
            return None
        reading = self._backend.read()
        if reading is None:
            reading = GpuReading(
                datetime.now(UTC),
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                available=False,
            )
        row = reading.to_row(DEVICE_KEY)
        decision = self._guard.step(reading.temperature)
        transitions = []
        if decision.transition is not None:
            transitions.append(
                (
                    decision.transition,
                    {
                        "temperature_c": reading.temperature,
                        "pause_temp_c": self._settings.AGORA_GPU_PAUSE_TEMP_C,
                        "resume_temp_c": self._settings.AGORA_GPU_RESUME_TEMP_C,
                    },
                )
            )
        await self._persist_sample(row, transitions)
        return row

    def snapshot(self) -> dict[str, Any] | None:
        """One read-only device snapshot (no row, no guard step) for the
        §19.2 per-attempt ``gpu_started``/``gpu_ended`` attach. ``None``
        when the backend is unavailable or the read failed — the recorder
        stores ``null`` and the summary reports missing coverage honestly.
        """
        if not self.available:
            return None
        try:
            reading = self._backend.read()
        except Exception:  # noqa: BLE001 — telemetry never raises into dispatch
            log.exception("gpu snapshot failed")
            return None
        if reading is None or not reading.available:
            return None
        return {
            "t_ms": int(reading.timestamp.timestamp() * 1000),
            "temp_c": reading.temperature,
            "util_pct": reading.utilization,
            "mem_used_mb": (
                int(reading.used_memory // (1024 * 1024)) if reading.used_memory is not None else None
            ),
            "mem_total_mb": (
                int(reading.total_memory // (1024 * 1024)) if reading.total_memory is not None else None
            ),
            "power_w": reading.power,
            "sm_clock_mhz": reading.sm_clock,
            "throttle_reasons": decode_throttle_reasons(reading.throttle_bits),
        }

    async def _loop(self, stop: asyncio.Event) -> None:
        interval = max(0.1, self._settings.AGORA_GPU_SAMPLE_S)
        while not stop.is_set():
            started = time.monotonic()
            try:
                await self.sample_once()
            except Exception:  # noqa: BLE001 — telemetry must not kill the worker
                log.exception("gpu sample failed (continuing)")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(
                    stop.wait(), timeout=max(0.05, interval - (time.monotonic() - started))
                )
        # Final retention sweep on shutdown.
        with contextlib.suppress(Exception):
            await prune_old_samples(self._settings)

    def start(self) -> None:
        if self._task is not None or not self.available:
            return
        stop = asyncio.Event()
        self._stop = stop
        self._task = asyncio.create_task(self._loop(stop), name="agora-gpu-sampler")

    async def stop(self) -> None:
        task = self._task
        self._task = None
        if task is None:
            return
        stop = getattr(self, "_stop", None)
        if stop is not None:
            stop.set()
        try:
            await asyncio.wait_for(task, timeout=5.0)
        except (TimeoutError, asyncio.CancelledError):
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


async def persist_sample(
    session_factory: Callable[[], Any],
    settings: AgoraSettings,
    row: GpuSample,
    transitions: list[tuple[str, dict[str, Any]]],
) -> None:
    """Production persist: sample row + hold/resume transition on
    ``system_state`` + ``global_audit_events`` (one transaction, §19.3
    "Persist and audit hold/resume")."""
    async with session_factory() as session:
        session.add(row)
        for name, detail in transitions:
            event_type = "gpu.thermal_hold" if name == "hold" else "gpu.thermal_resume"
            session.add(
                GlobalAuditEvent(
                    id=new_id(),
                    actor_type="system",
                    actor_id="gpu-guard",
                    event_type=event_type,
                    payload={
                        **detail,
                        "device_key": DEVICE_KEY,
                        "temperature_c": detail.get("temperature_c"),
                    },
                )
            )
        if transitions:
            held = bool(self_guard_held_after(transitions))
            system = (
                await session.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID))
            ).scalar_one()
            system.thermal_hold = held
        await session.commit()


def self_guard_held_after(transitions: list[tuple[str, dict[str, Any]]]) -> bool:
    """Last transition wins (hold raises, resume releases)."""
    if not transitions:
        return False
    return transitions[-1][0] == "hold"


async def prune_old_samples(settings: AgoraSettings) -> int:
    """§19.5: drop GPU samples older than the retention window."""
    from agora.db.session import make_engine, make_session_factory

    engine = make_engine(settings)
    factory = make_session_factory(engine)
    async with factory() as session:
        from datetime import timedelta

        cutoff = datetime.now(UTC) - timedelta(days=settings.AGORA_GPU_RETENTION_DAYS)
        doomed = (
            (await session.execute(select(GpuSample.id).where(GpuSample.timestamp < cutoff))).scalars().all()
        )
        await session.execute(delete(GpuSample).where(GpuSample.timestamp < cutoff))
        await session.commit()
        return len(doomed)


async def read_samples_since(
    session_factory: Callable[[], Any],
    since: datetime,
    *,
    device_key: str | None = None,
) -> list[GpuSample]:
    """Bounded sample window for ``GET /api/telemetry/gpu?since=``."""
    async with session_factory() as session:
        stmt = select(GpuSample).where(GpuSample.timestamp >= since).order_by(GpuSample.timestamp.asc())
        if device_key is not None:
            stmt = stmt.where(GpuSample.device_key == device_key)
        return list((await session.execute(stmt)).scalars().all())
