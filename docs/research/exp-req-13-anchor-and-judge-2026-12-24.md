# EXP REQ 13 — anchor + flip-rule decision (2026-12-24)

Unblocks `docs/research/exp-req-13-scope.md` blocker 1 by the
scope note's second route, chosen explicitly: **re-anchor on a
synthetic stale-event fixture, labelled synthetic, and say so.**

## Decision

- No platform navigation/stale-event logs exist on this host
  (scope-note blocker 1 confirmed by repo-wide search). The
  adjudication's anchor (stale steps / total steps, N≥30
  identifiable) therefore cannot be measured pre-battery today.
- `ops/research/exp_req_13/navigation_log.py` implements the
  measurement contract exactly as specified: `NavEvent`
  (kind exact/semantic/fused, identifier_known, stale,
  reanchor_depth none/shallow/deep, TTFF, condition), JSONL
  append/load, `measure_anchor()` with the N<30 → ≤2% default
  fallback flagged via `default_applied`, and a seeded
  `synthetic_fixture()` for wiring tests only.
- `flip_verdict()` encodes the frozen G2 rule verbatim:
  fused success ≥95% AND TTFF ≤60% of exact in the
  unknown-identifier subset AND stale ≤ anchor ⇒ `(a)→(c)`;
  verdicts against a default anchor carry `[ANCHOR=DEFAULT]`.
- A bare semantic hit without re-anchoring is **not identifiable**
  as stale (staleness is only decidable after re-anchoring to the
  live revision) — encoded in `measure_anchor`.

## What this does NOT do

- It does not measure a platform stale rate, and no battery
  result using the synthetic fixture may be reported as testing
  the flip rule against a measured anchor. The ≥95%/≥40%
  thresholds remain ungrounded until a real log exists.
- The battery itself (3 arms × 4 confound conditions, task set,
  Metric 1–5 judge beyond the flip rule) is still unbuilt —
  coding-agent lane, ~1–2 days. This commit removes only the
  instrumentation blocker.

Tests: `ops/research/exp_req_13/test_navigation_log.py` — 6 tests,
all green in the combined harness run (23 passed).
