# Compression fast-lane A/B — design refresh 2026-12-27 (batch-11 #8)

## Status

Design only. No config changed. Human-GO-gated (config edit to the
live Hermes auxiliary lane). Supersedes the design sketch in
`compression-latency-triage-2026-12-27.md` with frozen endpoints.

## Diagnosis (banked, source-verified)

- `auxiliary.compression` sends no `reasoning_effort` / `extra_body`
  (`_get_task_extra_body()` → `{}`), so mu_d summarises at server-
  default thinking effort.
- No wire `max_tokens` on the summary call by design (hard cap
  truncates thinking-model summaries); nothing bounds reasoning burn.
- The fast lane exists and is gated on explicit opt-in:
  `resolve_compression_fast_lane()` certifies only when
  `auxiliary.compression.reasoning_effort` parses to `enabled: false`
  and provider/model match `custom`/`mu_d` exactly.

## Arms

- **Control (A):** current config — full-reasoning compression.
  Baseline = frozen v1 (`docs/research/compression-baseline-2026-12-27.json`,
  37 committed `llm_summary` attempts). v2 (50 attempts, median
  total +48%) is a monitoring snapshot only; the comparator stays
  frozen v1 so the trial is not moved by drift.
- **Treatment (B):** one config line, applied via `hermes config set`
  (never hand-editing the dot-dir settings file):
  `auxiliary.compression.reasoning_effort = none`.
  This certifies the fast lane; everything else identical.

## Endpoints (frozen before firing)

Primary (telemetry, `compression_baseline.py`, last-5 window per arm):

1. `median_total_duration_ms` — treatment must be < control.
2. `median_summary_generation_ms` — same direction.

Secondary:

3. `median_tokens_reclaimed` — treatment must not fall below
   0.8 × control (faster must not mean reclaiming nothing).
4. `aux_call_duration_ms` max — no treatment attempt may exceed
   the 300 s floor behavior seen in control without completion
   (i.e. zero `abort` outcomes in B).

Quality guard (not a latency endpoint): after each treatment
compression, the session must continue — record `compression_attempt`
outcome only; any `failed` outcome in B fails the trial regardless
of latency. No human grading of summary quality in this trial; that
is a separate, pre-registered follow-up if B passes.

## Procedure

1. Preflight (≥1 h before): :8090 health, no other fire running,
   frozen v1 file present and unmodified, current config dump
   archived (`hermes config` output to `runs/`).
2. Control window: collect 5 committed `llm_summary` attempts under
   A (natural session traffic; do not synthesize prompts).
3. Apply B via `hermes config set`; restart only what the config
   reload requires; confirm `resolve_compression_fast_lane()`
   certifies (probe, not assumption).
4. Treatment window: 5 committed attempts under B.
5. Snapshot both arms with `compression_baseline.py`; write the
   result doc with the frozen endpoints only.
6. Rollback: restore A via `hermes config set` to the archived
   value (unset if previously absent) regardless of outcome; record
   rollback in the result doc. B stays off unless the operator
   promotes it after the verdict.

## Exclusions

- Attempts with `fallback_used: true` are excluded from both arms
  (they measure the fallback lane, not the arm under test).
- No concurrent :8090 fire during either window (contention inflates
  wall-clock, per the GPU-probe contention rule).
