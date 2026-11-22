# ADR-0029 — GPU sampler and thermal guard (§19.2/§19.3/§19.5)

**Date:** 2026-11-22. **Status:** accepted. **Tasks:** T7.2.

## Context

§19.2 requires live inference to be monitored: temperature, used/total
VRAM, utilization, power, SM clocks, throttle reasons at 2s (default),
14-day retention, per-attempt start/end snapshots, and a run summary with
peaks/mean power/coverage/throttle events/thermal holds. §19.3 adds a
thermal guard with hysteresis (hold after 3 consecutive samples ≥87°C,
resume below 80°C — policy defaults, not certified limits) that is
persisted and audited, and where missing samples never count as cool.
§19.5 fixes GPU-sample retention at 14 days (configurable).

## Decision

**1. The guard is a pure value function.** `gpu_guard.ThermalGuard`
consumes sample values (or `None`) and reports hold-state transitions;
no DB, no clock, no NVML. The sampler drives it and the worker persists
the transitions it reports. This makes the hysteresis and missing-data
acceptance paths testable by injection (the §T7.2 acceptance: "injected
samples cover hysteresis/missing data").

**2. Missing data is a first-class state, never fabricated.** A failed
read or unavailable device yields `available=False` rows / `None`
snapshots. The guard treats `None` as a no-op (neither extends the
consecutive-hot run nor releases a hold). The API and run summary report
`available: false` / `coverage` as a measured ratio — a live acceptance
report must state missing coverage rather than claim monitoring passed
(§19.2's explicit requirement).

**3. The device reader is an injected seam.** `DeviceBackend` protocol
(`available()`, `read() -> GpuReading | None`, `unavailable_reason`);
`NvmlBackend` wraps `nvidia-ml-py`. NVML init failure → reported once,
sampling disabled, no crash (the §19.2 "disable without crashing"
requirement).

**4. Sampling is worker-side, before inference.** `GpuSampler` boots in
`_worker_main` before `Worker.start()` (reconcile, dispatch) and is
passed as `gpu_snapshot` through `configure()` → `AttemptRunner`, which
attaches `gpu_started`/`gpu_ended` snapshots to every physical model
attempt (§19.2 "Attach start/end snapshots to every physical model
attempt").

**5. Persist + audit in one transaction.** `persist_sample(session_factory,
settings, row, transitions)` writes the `gpu_samples` row, one
`global_audit_events` row per hold/resume edge (`gpu.thermal_hold` /
`gpu.thermal_resume`, actor `gpu-guard`), and flips
`system_state.thermal_hold` (the column the scheduler already fences on).
Operator override is NOT a REST route (§16.2 names none): it is an
explicit audited service-layer action, same class as the scheduling-hold
release.

**6. Fake mode records no sample rows.** With `AGORA_MODEL_FAKE=1` no
physical inference touches the GPU, so the sampler runs the guard but
persists nothing — telemetry stays honest (nothing to cover). Live mode
persists every tick.

**7. Retention sweep on sampler shutdown** (`prune_old_samples`), plus
the API's bounded window (default 1h, max 24h).

## Consequences

- `GET /api/telemetry/gpu?since=` (new `api/telemetry.py`) exposes the
  window + current hold states; `/api/runs/{id}/summary` now returns the
  §19.2 GPU block (peaks, mean power, coverage, throttle events,
  thermal holds) for terminal runs (503 `resource_unavailable` while
  non-terminal, 404 unknown — the T2.2 pending contract now load-bearing).
- `nvidia-ml-py` is a hard dependency. On hosts without it the sampler
  reports unavailable once (unit-tested via `UnavailableBackend`-class
  backends).
- **Production bugs caught only by live probing** (both absent from the
  injected-backend unit tests):
  1. `nvmlDeviceGetUtilizationRates`/`GetMemoryInfo` return ctypes
     structs (`c_nvmlUtilization_t.gpu`, `c_nvmlMemory_t.used/total`),
     not tuples — `util[0]` crashed the real read path.
  2. The NVML throttle-reason bit map guessed in `gpu_guard` was wrong
     (live 5090 reports bit 1024 = `reliability` at idle; the old map
     silently decoded it to empty). The label map is now verified
     against the installed `nvidia-ml-py` constants.
  Lesson (extends ADR-0028's probe-fidelity rule): injected seams prove
  logic but NOT the driver boundary — every NVML-touching path needs one
  live read through the real `NvmlBackend`.
- `ModelCall.started_at`/`ended_at` corrected from `Mapped[str]` to
  `Mapped[datetime]` (latent T1.1 typing bug surfaced by the snapshot
  attach).

## Live evidence

- Real `NvmlBackend` read on the host RTX 5090: temp/util/mem/power/
  limit/clock/throttle all present.
- Live worker (`AGORA_MODEL_FAKE=0`), 3 minutes: **91 `gpu_samples`
  rows at exactly 2s cadence** (38°C, ~54W, `throttle=reliability`),
  via the production `persist_sample` path.
- Canonical gate green: 1610 passed (unit 1085 incl. 19 new T7.2;
  integration 525 incl. 10 new T7.2), ruff/mypy clean.
