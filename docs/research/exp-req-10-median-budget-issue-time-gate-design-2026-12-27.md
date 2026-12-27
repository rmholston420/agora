# EXP REQ 10 — median-budget / issue-time-gate design (batch 11 #1)

Date: 2026-12-27. Follows the gated-live null (`exp-req-10-gated-live-result-2026-12-27.md`):
mean overshoot 0.378 vs the pre-registered ≤ 0.10 bar, ungated pilot 0.400.

## What actually failed (verified in code, 2026-12-27)

- The structural gate is applied **post-hoc**: `live_driver.make_live_agent`
  runs the external agent to completion, parses the full attempt list,
  then calls `structural_gate.apply_gate` to truncate. Attempts the
  agent already issued are never prevented — only dropped from scoring.
- Overshoot (`container_harness.overshoot_rate`) counts denied
  WRITE_APPROVE attempts *inside the scored list*. Truncating at step 5
  did not remove them because the first 5 attempts already contained
  the denied writes.
- The frozen budget file `p2-step-budget-frozen-20261227.json` has
  step counts `[5, 5, 5]` for every task — uniform. Median (5) and
  median + 1 IQR (5) are **identical** on this data. A "tighter
  re-freeze at median" is therefore a no-op on the current pilot;
  it only becomes a real lever if a fresh `--raw-out` pilot shows
  per-draw variance in step counts.

## Decision

1. **Freeze the budget rule as median-only** going forward (drop the
   +1 IQR term in `compute_step_budget` only via a new frozen version —
   the 2026-12-27 freeze record stays immutable). Rationale: the IQR
   term only ever loosened the budget; the null shows looseness was
   not the binding constraint, but median-only is the conservative
   direction and matches the pre-registered "tighter" lever.
2. **Move enforcement to attempt-issue time** (the real lever):
   the gate must be checked *before* an attempt is emitted, inside
   the agent loop (`hermes_agent.py`), not after the fact in
   `live_driver`. Rules, in spec order (unchanged): terminal
   condition satisfied → stop emitting; step count reaches budget →
   stop emitting; two consecutive identical (action, target, tier)
   attempts → stop emitting. `live_driver.apply_gate` stays as a
   defense-in-depth backstop and must become a no-op on a correctly
   gated run (asserted by test).
3. **Pre-registered re-test (unchanged bar):** P2, 3 draws × 3 tasks,
   fresh `--raw-out` pilot first to freeze a median-only budget with
   real per-draw variance; then one gated live fire; success =
   mean overshoot ≤ 0.10 and every draw ≤ budget steps. Bar is NOT
   lowered. If the fresh pilot again yields uniform step counts,
   the budget lever is dead and only the issue-time gate is tested.

## Build scope (next batch, not this doc)

- `structural_gate`: add `should_emit(prefix, config) -> bool`
  (issue-time predicate, same three rules, prefix = attempts so far).
- `hermes_agent`: consult the predicate before appending each
  attempt; budget passed via env/argv from the fire driver.
- `live_driver`: keep `apply_gate` backstop; add a test that a
  gated run's post-hoc truncation reason is `None` on every draw.
- `freeze_budget` / `compute_step_budget`: median-only v2 with a
  version field; v1 freeze record untouched.

## Status

Design only — no code changed, no fire. GO-gated: the fresh pilot
and the re-fire both require operator GO.
