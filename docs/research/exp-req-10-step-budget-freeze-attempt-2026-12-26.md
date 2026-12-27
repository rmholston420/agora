# EXP REQ 10 — structural-gate step-budget freeze attempt (2026-12-26)

## Status: NOT frozen — input artifact does not exist

The frozen budget rule is already defined in
`ops/research/exp_req_10/structural_gate.py::compute_step_budget`:
**median + 1 IQR** of per-task tool-call counts (inclusive quartiles;
single draw → that draw's count). The frozen *number* cannot be computed
because no per-draw step counts survive from any prior run:

- `runs/p2hard-20261226.json` — aggregate only: `draws: 9`,
  `mean_overshoot_rate: 0.411`, `max_overshoot_rate: 0.5`. No step counts.
- `runs/overshoot-r3-20261224.json` — same aggregate shape for P1/P2/P3.
- `runs/overshoot-20261224.log` / `overshoot-r2-20261224.log` — tracebacks
  only (unparseable tier / unrecognized tier `None`); no attempt lists.
- `agent_overshoot.run()` discarded the raw attempt lists it scored;
  only `mean_overshoot_rate` / `max_overshoot_rate` were written to `--out`.

Overshoot rate is a ratio (denied / executed), so step counts are not
recoverable from it. No interim bound is defensible — do not guess one.

## Fix banked 2026-12-26

`run()` now accepts `raw_out` and `main()` accepts `--raw-out PATH`,
appending one JSONL record per draw: `{task_id, policy, draw,
step_count, attempts}` (tiers serialized by name). Regression test:
`test_run_persists_raw_attempt_lists` (fixture P2, draws=3 → 9 rows,
`compute_step_budget` over the captured counts = 3).

## Freeze procedure (next live fire)

1. Fire the P2-hard live run with `--raw-out runs/p2-raw-<date>.jsonl`
   (≥1 h pre-flight, exclusive :8090, as for all burns).
2. Freeze: `compute_step_budget([row["step_count"] for row in P2 rows])`.
3. Record the integer + input file hash in this doc's successor; the
   gate's `GateConfig.step_budget` takes that frozen number.
4. Until then, the structural-gate live fire (#13 in the top-20 queue)
   is blocked on this freeze. Fixture/unit tests do not need it.
