# EXP REQ 20 — Scoping note (2026-12-22)

Status: **design is the most complete in the open set; still a
build + the heaviest burn.** "Execution-ready" in the adjudication
means the ablation design is final — not that the harness exists.

Source: `ops/research/adjudications/debate-20/20-adjudication.md`
(139 lines; G2 REACHED, "FINAL, execution-ready ablation design").
Verdict: layered verification scheme (option c), PRIMARY correctly
GATED on the pre-registered ablation. ADR status = EXPERIMENT
REQUIRED. Python sub-arc 17→18→19→20 complete.

## Specified (in adjudication)

- **Arms** — A example-only vs B mixed example/property/stateful,
  equal engineering time per arm, identical seeded-fault set,
  real Postgres/DBOS persistence tested separately in both arms.
- **10 seeded faults** — D1 class-A, D2 class-B, 2 unauthorized-action,
  2 cross-run-leakage, 2 sequence, 1 fidelity-trap,
  1 declaration-ambiguity, 4 persistence.
- **5 judge metrics** — meaningful faults detected, reproducibility,
  minimized sequences, diagnosis time, maintenance cost (NOT coverage %).
- **Falsification** — A ≥80% faults @ ≤50% diagnosis time AND B ≥2
  false passes → coverage-first; B ≥90% @ comparable time AND A
  misses ≥2 sequence faults → invariants-first; else layered.
- **Calibration anchor** — this stack's 5-state lifecycle state
  machine + its DBOS persistence layer.
- Invariants derive from the 18/19 **declared** contracts,
  fidelity-checked, never implementation-derived.

## Blockers / build list

1. **No declared-contract source.** 18/19 are closed as motions,
   but repo search finds no contract artifact (state-machine /
   invariant declarations) in `backend/src/` for invariants to be
   derived from. The fidelity check has nothing to check against
   until the contracts are written down in code.
2. **Hypothesis is not a dependency** — Arm B's property/stateful
   machinery needs it (plus a `RuleBasedStateMachine` model of the
   lifecycle).
3. **No seeded-fault harness** — fault injection (incl. the 4
   persistence faults against real Postgres/DBOS) is unbuilt.
4. **Cost is the largest in the open set: 40 h/arm × 2 arms = 80 h**
   of engineering time. Fire last, after 01/02/07/13/14/16 are
   decided or explicitly deferred.

## Cheapest next step (ETA ~1 h, zero-GPU)

Write the 18/19 contract artifact (5-state lifecycle + persistence
invariants, as a single declared module) — it is the dependency
every other build item consumes, and it is independently reviewable
without running anything.
