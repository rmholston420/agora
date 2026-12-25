# EXP REQ 16 tuning-run — readiness re-check (2026-12-24)

`ops/research/exp_req_16_tuning_run.py` — plumbing complete, live
fire not ready:

- Dry-run works: 30 instances, fixture runner, seal `verify()`
  passes before any run (verified this session).
- `--live` requires `--runner <command>`; the live factory appends
  `instance_id` and parses the runner's stdout/exit as
  `(outcome, passed)`. No runner command exists in-tree — the
  runner is the external container-arm machinery (mcl-lab), which
  needs the two module-global patches (NETWORK_MODE, IMAGE_NAME)
  documented in memory before any container build will work.
- Bucket taxonomy (infra / valid / task-failure) and first-attempt
  vs multi-attempt rates are implemented; no live result exists.

**Next step:** write an mcl-lab-backed runner command (one shell
wrapper, patched globals) and smoke it on a single instance before
any 30-instance fire. Fire-gated: exclusive :8090, seal verify
GREEN, runner smoke recorded.

## Runner reality check (2026-12-24 evening)

Tuning instances are SWE-bench entries (`repo`, `base_commit`,
`version`, e.g. `pydata__xarray-7233`) — not tournament build
tasks. The mcl-lab engines (`OpenHandsEngine`/`MiniSweEngine`) run
build tasks; no in-tree SWE-bench eval harness (test patch, FAIL_TO_PASS
selection, Docker eval script) exists in either repo. A live runner
therefore needs the SWE-bench harness acquired/integrated (or an
equivalent eval driver), then: clone repo at base_commit → agent
container (patched globals) → apply model patch → run harness eval
→ exit 0/1 by FAIL_TO_PASS. Until that integration exists, `--live`
stays blocked by construction; the dry-run plumbing is the complete
CPU-safe deliverable. Estimated runner build: 1–2 days, not a
wrapper. Do not substitute a fixture-style "pass" runner.
