# EXP REQ 13 burn prep — readiness note (2026-12-25)

Prep only; the live burn is GPU-serialized (#12 in the queue) and
needs the ≥1h pre-flight before firing. Verified lane-safe state:

- Unit suite: 35 passed (`python3 -m pytest exp_req_13/test_*.py`
  from `ops/research/`; whole `ops/research` tree: 238 passed).
- Judge wired (2026-12-25): `burn()` writes `judge_report.json` via
  `build_task_records()` + `judge()`; fixture burns stay honestly
  `INCOMPLETE` (missing cells), full 3×4 grid judges live.
- Harness path built and verified 2026-12-24: `hermes -p coder -z`
  + `--usage-file` (carries `session_id`) → `hermes -p coder
  sessions export --format trace --session-id <id>` →
  `exp_req_13.trace_import.convert_trace`. `stale` is never inferred;
  success only from explicit non-zero exit markers.
- Dry run (non-live) completes: `python3 -m exp_req_13.burn_driver
  --out-dir /tmp/exp13-preflight-dry` → `navigation.jsonl` written,
  `sufficient: false, synthetic: true` (expected pre-live).
- Hermes CLI v1.0.8 present; coder profile is the session store.

## Live-fire command (GPU queue only)

```bash
cd ~/dev/agora
PYTHONPATH=ops/research python3 -m exp_req_13.burn_driver --live \
  --harness-cmd python3 ops/research/exp_req_13/hermes_harness.py \
  --out-dir ops/research/exp_req_13/runs/burn-<YYYYMMDD>
```

`PYTHONPATH=ops/research` is required twice over: for the
`exp_req_13.*` imports in `burn_driver` and inside
`hermes_harness.py` itself (running the file directly puts its own
directory on `sys.path`, not `ops/research/`). Confirm `:8090`
health and the ≥1h pre-flight checklist first, and keep the slot
exclusive for the burn (thinking-model budget: harness default
timeout is 1200s/task).
