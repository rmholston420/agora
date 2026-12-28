# EXP REQ 13 round-4 — fire readiness (2026-12-27, supersedes gate audit)

Supersedes `exp-req-13-round4-mechanism-gate-audit-2026-12-27.md`
("NOT FIRE-READY — mechanism (1) unbuilt"). Current state:

- **Mechanism (1) proven unworkable** on the stock Hermes surface
  (toolset-granular only; `docs/research/exp-req-13-round4-mechanism1-build-2026-12-27.md`).
  Enforcement is therefore audit-only, exactly as the design's
  fallback permits — no silent weakening: `discovery_guard` verdicts
  are recorded per cell, never discarded.
- **Guard audit wired into the grid driver**: `burn_variants`
  (`exp_req_13/variants.py`) now writes `guard_report.json`
  (per-cell verdict + stale reads, `guard_failures` count).
  75 exp_req_13 tests pass (incl. a fake-harness guard assertion).
- **Smoke gate PASS** (Batch 12 #2): `smoke-20261227` guard
  `pass`, 2 stale reads.
- **Preflight GREEN** (2026-12-27): slot exclusive, harness/trace
  present, judge wired, tree clean, no leaked live flags.
- Grid: 40 cells (4 conditions × 2 tasks × 5 arms), resume-safe
  (existing transcripts skipped). Estimate: 40 × ~3–5 min ≈
  **2–3.5 h GPU** — operator GO required (≥1 h burn rule);
  mechanism (c) decoy-first remains un-frozen and is NOT the plan.

Fire command (GO-gated):

```sh
cd ~/dev/agora && PYTHONPATH=ops/research python3 -m exp_req_13.variants \
  --live --harness-cmd python3 -m exp_req_13.hermes_harness \
  --out-dir ops/research/exp_req_13/runs/round4-20261227
```

(Confirm the `__main__` flags at fire time; `burn_variants` itself
is the tested entry point.)
