# ADR-0049 — §11.6 run wall-time: natural-completion defect + collector fallback

**Date:** 2026-11-24
**Status:** Accepted — collector fallback + production root-fix committed
and deployed (2026-11-24, image rebuilt + worker/api/searxng recreated);
GPU-coverage gap measured and closed as runtime-bound (reverted, §19.2
degrade path is correct).

## Context

While the §23.1 three-arm benchmark was running, the full
`collect_run → compute_metrics → write_reports` pipeline was dry-run against
RERUN-7 (a real completed run) to prove the report path before the benchmark's
final export. The headline numbers matched hand-counts exactly (95 calls /
74 ok / 20 invalid / 4+1 findings / 0 unsupported), but three data paths came
back empty. Root-caused:

## Defect 1 — `runs.wall_elapsed_seconds` never recorded on natural completion (PRODUCTION)

`wall_elapsed_seconds` (and the open-pause-span close) is written in exactly
one place: `api/commands.py:226-228` (`apply_stop`, operator stop). The
**natural-completion path** — `services/protocol.py:344-356` (synthesis
complete/fallback → DONE/AWAITING_OPERATOR) — sets `ended_at` but never
records `wall_elapsed_seconds` nor calls `sync_pause_state(paused=False)`.
Every run that completes via synthesis therefore persists `0.0`. RERUN-7:
53m53s wall time on the clock, `wall_elapsed_seconds=0`. All three benchmark
arms complete via synthesis, so the entire §23.2 wall/active/paused section
would have been vacuous.

**Interim fix (committed):** `eval/collect.py` derives wall from the
authoritative timestamps when the column is empty on a closed run
(`ended_at - started_at`, total clock — the collector then subtracts the
recorded paused total for `active`, its tested contract) instead of
reporting a fabricated 0. Verified: RERUN-7 → `wall_s=3233.6` (exact
duration), solo arm → `wall_s=954.0` (exact 15m54s). Regression pin:
`test_collect_run_wall_fallback_when_unrecorded`.

**Root fix (IMPLEMENTED, commit f14d630; DEPLOYED + VERIFIED LIVE 2026-11-24):**
mirror the `apply_stop` close in the protocol.py natural-completion branch
(`sync_pause_state(paused=False)` + `wall_elapsed_seconds = active_wall(run)`),
with a regression pin (`test_natural_completion_records_wall_elapsed`: a
synthesis-complete→DONE run with a backdated `started_at` records ≥40s wall
time). Gates: ruff/mypy clean, protocol suite 6/6. Deployed via the 2026-11-24
image rebuild + worker/api/searxng recreate, and confirmed on a live solo
smoke run (`01a20d8d-7faa`): natural completion → DONE recorded
`wall_elapsed_seconds = 484.61` (previously 0.0). The collector fallback is
now belt-and-suspenders (it stays — it protects any run predating the fix).

## Gap 2 — GPU telemetry disabled in the packaged worker (DEPLOYMENT)

`gpu_samples` has zero rows ever: the worker logs at boot
`GPU telemetry UNAVAILABLE: nvmlInit failed: RM has detected an NVML/RM
version mismatch — sampling disabled` (§19.2 degrade path worked as
designed). Cause: the image ships its own `libnvidia-ml.so.1` (built
2026-11-22) that predates the host driver (615.71.09); the kernel RM rejects
the version mismatch despite the device nodes being correctly mounted.
Report impact: all `gpu_*` metrics are `None` → "not observed" per §23.2
(the report states missing coverage honestly; §19.2 compliant).

**Fix (ATTEMPTED + MEASURED, 2026-11-24): does not work in this runtime —
reverted, gap stands.** The image's NVML lib is pinned by the Debian pool
(only 535.261.03 remains available — the 535-series is what the original
image shipped), while the host driver is 615.71.09. Experiment:
1. Bind-mount the host's own `libnvidia-ml.so.615.71.09` (real copy at
   `~/.local/share/agora-gpu/libnvidia-ml.so.1`) over the image's copy,
   with the same four device nodes the worker mounts: `nvmlInit_v2()`
   returns **rc=999 (NVML_ERROR_UNKNOWN)** — and the same rc=999 occurs
   with the image's 535 lib, device-only mounts, AND even with
   `--privileged`. (`/proc/driver/nvidia` cannot be bind-mounted into this
   snap-sandboxed Docker at all: runc proc-safety rejects it.)
2. The worker container itself reports a *specific* "NVML/RM version
   mismatch" — so the 535 lib DOES reach the kernel RM in the worker, but
   the 615 lib in my test containers hits an earlier, sandbox-level
   unknown error (the snap Docker seccomp/ioctl surface differs from the
   worker's mount set). Either way, no working configuration was found.
**Conclusion:** GPU telemetry is unavailable in this deployment due to the
sandboxed (snap) Docker runtime, not just a lib version mismatch. The
§19.2 degrade path is the correct behavior: reports state "not observed"
with the coverage note. Fixing it properly requires the NVIDIA container
toolkit (`nvidia-docker` runtime) or unsandboxed podman/docker with the
matching NVML lib — out of scope until the runtime changes. Compose change
reverted; stack restored healthy (worker/api healthy, sidecar co-recreated,
SearXNG 200 from worker, :8090 200 from worker).

## Finding 3 — posts carry no citations (MODEL BEHAVIOR, not a bug)

The `post_citations` writer is wired (`controller.py:926`, §13.1 verification
at attachment), but the model's `publish_post` actions carried no `citations`
(R7: 8 posts / 0 citation rows; same across arms so far). The §23.2
quote-verification rates are therefore legitimately "not observed". This is
a real finding about the 27B under json_object mode: the action contract
doesn't prompt citation attachment in posts. Candidate follow-up (spec-
neutral): state in `action_schema_text()` that posts should attach
`citations` for load-bearing quotes — measure, don't assume.

## Consequences

- The in-flight benchmark's harness process has the pre-fix collector in
  memory; its final export will show wall=0. The report is RE-EXPORTED after
  the benchmark completes using the committed collector (collect is a pure
  DB read — deterministic re-collection from the three run ids).
- Benchmark validity is unaffected: the defect affects bookkeeping, not
  dispatch, budgets, or synthesis.
- The §11.6 wall defect also silently affected every earlier live run's
  persisted `wall_elapsed_seconds` (all natural completions) — the
  started/ended timestamps remain authoritative, so no data loss.
