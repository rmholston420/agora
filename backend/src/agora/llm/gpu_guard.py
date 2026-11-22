"""T7.2 / §19.3: pure thermal guard + GPU summary helpers.

No DB, no clock, no NVML — the guard consumes sample *values* (or ``None``
for missing/unavailable data) and reports hold-state transitions. The
sampler (``gpu_sampler.py``) drives it; the worker persists the transitions
it reports (§19.3: "Persist and audit hold/resume").

Policy defaults (settings, NOT certified device limits):
* hold new inference after ``consecutive_pause_samples`` (3) samples at or
  above ``pause_temp_c`` (87);
* resume only on a REAL sample strictly below ``resume_temp_c`` (80).
Missing samples never count as cool: they neither extend the consecutive
run nor release a hold.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

#: §19.3 default: three consecutive hot samples trigger the hold.
DEFAULT_CONSECUTIVE_PAUSE = 3

#: Throttle-reason bit → human label. VERIFIED against the installed
#: nvidia-ml-py constants (2026-11-22): 1=GPU_IDLE, 2=USER_DEFINED_CLOCKS
#: (== APPLICATIONS_CLOCKS_SETTING), 4=SW_POWER_CAP, 8=HW_SLOWDOWN,
#: 16=SYNC_BOOST, 32=SW_THERMAL_SLOWDOWN, 64=HW_THERMAL_SLOWDOWN,
#: 128=HW_POWER_BRAKE_SLOWDOWN, 256=DISPLAY_CLOCK_SETTING,
#: 512=BOARD_LIMIT, 1024=RELIABILITY.
THROTTLE_REASON_LABELS: dict[int, str] = {
    1: "gpu_idle",
    2: "user_defined_clocks",
    4: "sw_power_cap",
    8: "hw_slowdown",
    16: "sync_boost",
    32: "sw_thermal_slowdown",
    64: "hw_thermal_slowdown",
    128: "hw_power_brake_slowdown",
    256: "display_clock_setting",
    512: "board_limit",
    1024: "reliability",
}


def decode_throttle_reasons(bits: int | None) -> str | None:
    """NVML throttle-reason bitmask → sorted comma-joined labels.

    ``None`` (no data) stays ``None``; zero bits → empty string (measured,
    nothing active) — the two states must not be conflated.
    """
    if bits is None:
        return None
    names = [label for bit, label in sorted(THROTTLE_REASON_LABELS.items()) if bits & bit]
    return ",".join(names)


@dataclass(frozen=True)
class GuardDecision:
    """One guard step's outcome.

    ``held`` is the hold state AFTER this sample. ``transition`` is set only
    on an edge (``"hold"`` when a new hold was raised by this sample,
    ``"resume"`` when this sample released an existing hold) — the worker
    persists + audits exactly these edges.
    """

    held: bool
    transition: str | None = None


class ThermalGuard:
    """§19.3 hysteresis guard over a stream of temperature samples.

    ``temperature_c`` is ``None`` for missing/unavailable data (device
    dropped, sampler error, ``available=False`` row). A ``None`` sample is
    a no-op: it does not advance the consecutive-hot counter, does not
    clear it, and never releases a hold ("Missing samples never count as
    cool samples").
    """

    def __init__(
        self,
        *,
        pause_temp_c: float = 87.0,
        resume_temp_c: float = 80.0,
        consecutive_pause_samples: int = DEFAULT_CONSECUTIVE_PAUSE,
    ) -> None:
        if pause_temp_c <= resume_temp_c:
            raise ValueError("pause_temp_c must be above resume_temp_c (hysteresis)")
        if consecutive_pause_samples < 1:
            raise ValueError("consecutive_pause_samples must be >= 1")
        self._pause = float(pause_temp_c)
        self._resume = float(resume_temp_c)
        self._need = int(consecutive_pause_samples)
        self._consecutive_hot = 0
        self._held = False

    @property
    def held(self) -> bool:
        return self._held

    def step(self, temperature_c: float | None) -> GuardDecision:
        """Consume one sample; return the post-step hold state + edge."""
        transition: str | None = None
        if temperature_c is not None:
            if self._held:
                if temperature_c < self._resume:
                    self._held = False
                    self._consecutive_hot = 0
                    transition = "resume"
                # at/above resume but below pause: hold continues (hysteresis
                # band) — the consecutive counter is irrelevant while held.
            else:
                if temperature_c >= self._pause:
                    self._consecutive_hot += 1
                    if self._consecutive_hot >= self._need:
                        self._held = True
                        transition = "hold"
                else:
                    self._consecutive_hot = 0
        # None: hold state and counter are untouched.
        return GuardDecision(held=self._held, transition=transition)


def gpu_summary(
    samples: Sequence[Mapping[str, Any]],
    *,
    expected_interval_s: float = 2.0,
    window_s: float | None = None,
) -> dict[str, Any]:
    """§19.2 run-summary GPU block from sample rows (dict-shaped).

    Samples are assumed newest-oldest or oldest-newest (order-insensitive);
    ``window_s`` limits the window to the latest samples (by timestamp, when
    present). Coverage = available samples / expected sample count over the
    window — a *measured* ratio, never fabricated. ``None`` for an empty
    window (the caller must report unavailable, not 0%).
    """
    rows = [s for s in samples if s is not None]
    if window_s is not None and rows:
        ts = [s["timestamp"] for s in rows if s.get("timestamp") is not None]
        if ts:
            newest = max(ts)
            cutoff = newest - window_s
            rows = [s for s in rows if s.get("timestamp") is None or s["timestamp"] >= cutoff]
    if not rows:
        return {
            "available": False,
            "sample_count": 0,
            "coverage": None,
            "peak_temp_c": None,
            "peak_memory_mb": None,
            "mean_power_w": None,
            "throttle_events": [],
            "thermal_holds": [],
        }
    available = [s for s in rows if s.get("available")]
    temps = [s["temperature"] for s in available if s.get("temperature") is not None]
    mems = [s["used_memory"] for s in available if s.get("used_memory") is not None]
    powers = [s["power"] for s in available if s.get("power") is not None]
    ts = [s["timestamp"] for s in rows if s.get("timestamp") is not None]
    span_s = (max(ts) - min(ts)).total_seconds() if len(ts) >= 2 else 0.0
    expected = max(1, int(span_s / expected_interval_s) + 1) if span_s > 0 else len(rows)
    coverage = round(len(available) / expected, 3)
    throttled = sorted(
        (
            {"timestamp": s.get("timestamp"), "reasons": s.get("throttle_reasons")}
            for s in available
            if s.get("throttle_reasons")
        ),
        key=lambda e: str(e.get("timestamp")),
    )
    return {
        "available": True,
        "sample_count": len(available),
        "coverage": coverage,
        "peak_temp_c": max(temps) if temps else None,
        "peak_memory_mb": round(max(mems) / (1024 * 1024), 1) if mems else None,
        "mean_power_w": round(sum(powers) / len(powers), 1) if powers else None,
        "throttle_events": throttled,
        # Thermal holds are persisted transitions (worker audit), merged in
        # by the caller (run summary) — the pure helper never invents them.
        "thermal_holds": [],
    }
