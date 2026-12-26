# EXP REQ 04 — Phase 1.5 freeze (2026-12-26)

Frozen scope for the fixed-parser follow-up to the Phase 0
re-fire (`docs/research/exp-req-04-phase0-refire-verdict-2026-12-26.md`).
No fire until this doc is committed and a pre-flight passes.

## What Phase 0 established

- Fixed-parser re-fire (n=12/arm) moved correctness sums to
  20/20/22/20 (P0/S0, P0/S1, P1/S0, P1/S1) — the original 14/16
  split was a parse artifact.
- Persona claim unresolved: P1/S1 over-abstention does not
  replicate uniquely.
- New pattern: fidelity failures only in S0 arms, only on
  debate-factuality (2/0/3/0), mean fidelity 0.900/1.000/0.850/
  1.000. surface-code and asteroid-mining-etf are flat 2.00 in
  every arm.

## Phase 1.5 question

Does the S0-only fidelity failure on debate-factuality replicate
at larger n, and is it driven by the S (scaffold) axis alone?

## Design (frozen)

- Arms: P0/S0, P0/S1, P1/S0, P1/S1 (same 2×2 as Phase 0).
- Tasks: debate-factuality only (the discriminating task).
  surface-code and asteroid-mining-etf are dropped — flat across
  all four arms in both runs.
- n = 24 draws/arm (48 total), fixed-parser scoring, same
  fidelity/correctness definitions as the re-fire.
- Primary endpoint: fidelity-failure rate by S axis (S0 vs S1),
  pooled over P. Persona (P axis) is secondary and reported
  only descriptively.
- Pre-registered decision rule: S0 fidelity-failure rate
  exceeding S1 by ≥ 2 failures at n=24/arm replicates the
  pattern; anything smaller is inconclusive. No post-hoc
  arm redefinition.
- Fire: sequential arms, one `:8090` slot, pre-flight per the
  ≥1h-burn rule; usage-file capture on.

## Explicitly out of scope

- New tasks or new personas.
- Tuning the parser mid-fire (parser is the fixed one).
- Any change to the Phase 0 verdict; Phase 1.5 is a replication
  on one task, not a re-litigation.
