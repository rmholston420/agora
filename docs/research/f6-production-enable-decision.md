# F6 code-reconcile: production-enable decision (2026-12-22)

Status: **decision note only — flag stays OFF.** This records the
trade-off; flipping `AGORA_FEATURE_F6_CODE_RECONCILE` in any
production environment is an operator decision, not a code change.

## What F6 is

Code-version reconciliation for durable steps: a `code_checkpoints`
table records which prompt/response pairs were produced by which code
version, so a code change can invalidate and re-execute the pairs it
makes replay-incompatible (ADR-0015 option (c)). Hooks live in
`backend/src/agora/runtime/reconcile_code_version.py` and gate on
`AGORA_FEATURE_F6_CODE_RECONCILE` (default `False`,
`backend/src/agora/settings.py:91`) before any work.

## Evidence banked

- **H1 live burn PASS / ADVANCE** (re-fire 2026-12-15,
  `ops/research/adjudications/debate-03f6/03f6-adjudication.md`):
  n_repaired=1, worker verdict ADVANCE, repair wall 0s ≤ 900s bound.
  Honest n_5a=1 by direct SQL; the verdict rests on the single repair.
- **H2 cost PASS** (`docs/research/motion03f6-h2-cost-proportionality.md`):
  checkpoint table is 2.3% of the full evidence surface (502 MB) —
  well under the 20% criterion. (Against `posts` alone it is 62.4%;
  the criterion's denominator is the full surface, per spec.)
- **Flag-off verified a true no-op** (2026-12-22): probe + 3 durable
  unit tests in `backend/tests/unit/test_reconciliation.py`, 12/12
  green. Off = passthrough, exceptions propagate, no DB writes.

## Options

1. **Leave off everywhere (current).** Zero risk; the mechanism stays
   available for future live burns via the flag, exactly as the
   2026-12-15 re-fire used it. Cost: a future code change during a
   live debate replays stale prompt/response pairs with no
   invalidation signal.
2. **Enable in the packaged worker only.** Protects the live forum
   lane. Cost: every durable step writes a checkpoint; the burn
   demonstrated correctness at n=1 repair, not at sustained
   multi-debate scale. Compose trap: `deploy/compose.app.yaml` inline
   `environment` shadows `env_file` (ADR-0082) — the lever must be
   exported in the shell before every recreate, or use
   `${VAR:-true}` inline. Do not enable by editing `.env.deploy`
   alone.
3. **Enable in dev only.** Cheapest way to accumulate soak evidence
   before a packaged decision. Dev worker is recreated on code
   changes anyway, so checkpoint invalidation is exercised naturally.

## Recommendation (for the operator)

Option 3 now (dev soak, reversible, no packaged risk), Option 2 only
after a dev soak with ≥1 natural code-change invalidation observed
and checkpoint growth confirmed ≤ the H2 projection. Option 1 remains
acceptable if the live forum never needs mid-debate code changes.

## Reversal

Disabling is a flag flip (restart worker); the `code_checkpoints`
table is inert when off and needs no migration to roll back.
