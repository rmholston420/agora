# Debate 20 — Adjudication (D3, draw #17)

**Motion 20** (local-AI agenda, Python sub-arc — *testing*, **capstone of
section V.1 and the 20-numbered-motion arc**): state-machine invariants +
failure-sequence tests over line-coverage maximization. **Run**
`01a25fca-4e0d-78d0-845c-bafb426b537a`, room `01a25fca-4c13-77d6-86d0-
cbc8f7ede02a`. **Wall 55.1 min / 25 posts / 41 calls / ~1.12M tokens.**
SEAT-ENFORCE on. First draw to run on the fixed driver (oversized-charter
topic guard).

## Seat telemetry (draw #17)

Driver: in_seat 21/21, crosstalk 0, drift 0 (n=21). CLI cross-check: 25 rows,
21 in_seat (4 seatless), crosstalk 0, drift 0 — **agrees 0/0**. **ADR-0083
streak → 17/17.**

## G1–G5

- **G1 (seat discipline):** 0/0 (n=21) — driver + CLI agree.
- **G2 (crux reachability + falsifiable decisive test):** REACHED. The
  experimental-reviewer produced a **FINAL, execution-ready ablation design**:
  10 seeded faults (D1 class-A, D2 class-B, 2 unauthorized-action, 2
  cross-run-leakage, 2 sequence, 1 fidelity-trap, 1 declaration-ambiguity, 4
  persistence), **40h per arm equal time**, 5 judge metrics (meaningful faults
  detected, reproducibility, minimized sequences, diagnosis time, maintenance
  cost — NOT coverage %), and pre-registered falsification conditions
  (Arm A ≥80% faults @ ≤50% diagnosis time AND Arm B ≥2 false passes →
  coverage-first; Arm B ≥90% @ comparable time AND Arm A misses ≥2 sequence
  faults → invariants-first; else layered/no-dominant).
- **G3 (claim grading):** Hypothesis stateful (RuleBasedStateMachine sequences,
  `@invariant()` against model state, minimized reproductions) = OBS, provenance
  CONFIRMED by the auditor. DBOS exactly-once-limitations table + architecture
  (checkpoint/step-replay) = OBS, CONFIRMED. The "model that mirrors the
  implementation passes green" = INTERP (correctly labeled by opp + auditor).
  Fault counts / diagnosis times = SPEC (ablation not yet run).
- **G4 (label fidelity):** the room kept the architecture honest — it did NOT
  let "invariants first" launder into "invariants only." The **fidelity check
  (invariant ← 18/19 declaration, not ← implementation) is the load-bearing
  constraint**, and the real-persistence tier is kept **co-equal** with the
  in-memory tier (in-memory invariants do not test the Postgres path). Coverage
  = a floor in all scenarios, never the objective.
- **G5 (citation gate):** **0 fabricated.** The auditor ran a final provenance
  pass: Hypothesis / DBOS durable-execution / DBOS architecture / 17–19
  declarations all **confirmed**. **One citation flagged-unverified** — the
  opposition's `dbos-transact-rust` ARCHITECTURE.md "gated chaos test restarts
  a Postgres container" passage could not be live-verified in-session; severity
  **low**, and the real-persistence claim **survives via the independent DBOS
  architecture doc**. This is the gate working as designed (an uncheckable
  citation is flagged, not laundered) — **0 fabricated, 1 flagged-unverified
  (non-load-bearing).**

## Disagreement split (from the synthesizer close)

**RESOLVED (4/4 agree):** the layered scheme (option c) is the right
**architecture** — a small set of explicit state invariants each **tied to the
18/19 contract it verifies** (no duplicate terminal state, no action without
authorization, no cross-run evidence leakage), generated transition tests as
the discovery instrument, every found fault retained as a **deterministic
regression**, scheduled crash-recovery against the **real persistence
substrate**, and **coverage demoted to a floor metric**. The opposition
**conceded its bug-class-B category error** (its "2-step idempotency test is
minimal sufficient" argument addressed the wrong bug class) — its strongest
structural argument is off the table.

**UNRESOLVED (narrowed to a label, not a shape):** for the **current 5-state
lifecycle machine**, is **generated sequence testing** the primary discovery
instrument, or are **hand-written multi-step regressions** (written by the
operator who designed the transitions) sufficient as primary, with generation
as a combinatorial-tail supplement? Same layered architecture; the ablation
adjudicates the primary label. **Scope condition carried into the ADR:** the
result is valid for the 5-state machine as designed; as transitions are added
(the opp's own protocol adds 'suspend'), the primary-discipline assignment is
revisited.

**Key refinement adopted (experimental-reviewer outcome b):** the fidelity
check is **necessary but not sufficient** for the generation mechanism to
catch all faults — a fidelity failure does not automatically degrade Arm B to
Arm A, because the stateful model's sequence enumeration can still expose
**guard-level** bugs the invariant (derived from the implementation) does not
encode. Implication: the ablation's **derivation-source record** records *which
layer* caught each fault (invariant vs generation vs regression vs coverage),
more informative than a binary caught/missed.

**Confidence spread:** 0.80–0.82 (synthesizer, up from 0.80 on the concession)
/ 0.86 (experimental-reviewer, ablation confirmed FINAL). The **fidelity-
enforceability** calibration (0.70–0.82 across seats) is the load-bearing
uncertainty; ablation faults #9/#10 convert it from a prior to a measurement.

## Verdict: PASS (full, gate)

**Label semantics (A-3/A-18/A-19 note, 4th application):** PASS (full) =
**GATE** verdict (G1–G5 met, a complete verification-scheme decision artifact
produced), not a claim the primary label is settled — it is gated by the
pre-registered ablation.

**Decision artifact (the verification-scheme ADR core, 4/4 on architecture):**
invariants ← 18/19 declared contracts (fidelity-checked, not implementation-
derived); generated transition tests as the discovery instrument for
pause/restart/retry/cancel interleavings; every found fault locked as a
deterministic regression; scheduled crash-recovery against the **real**
Postgres persistence substrate (co-equal tier); **coverage = floor metric,
never the objective**; calibration anchor = this stack's 5-state lifecycle
state machine + its DBOS persistence layer (where seeded faults are planted).

**PRIMARY correctly GATED, by the pre-registered ablation** (smallest-useful-
experiment, to be run separately if the ADR stays "experiment required"):
Arm A (example-only) vs Arm B (mixed example/property/stateful), **equal
engineering time per arm**, identical 10-fault seeded set, real persistence
tested separately in both arms, judged on the 5 metrics (not coverage %).
Falsification conditions pre-declared (see G2).

**ADR status = EXPERIMENT REQUIRED.** This is the epistemically correct
terminal state for the arc: the 20-numbered-motion set gives the operator's
Python execution core a declared **boundary (17), lifetime (18), recovery
contract (19), and verification scheme (20)** — four declarations that make
the agent's edits locally checkable for *structure, ownership, recovery, and
evidence*, with 20's scheme explicitly refusing to let in-memory invariants
stand in for real-persistence testing or line coverage stand in for verified
properties.

**Python sub-arc COMPLETE:** 17 boundary → 18 lifetime → 19 recovery → **20
testing (capstone).** **The 20 numbered motions (01–20) are now fully fired +
closed; remaining agenda = the lettered dossiers (A-series, I-series, etc.)
and the agentic-architecture/RAG/GUI group charters (01/06/07/08/09/10/11/12)
that are drafted + pre-verified + fire-ready.**

## Bolt second opinion

Bolt-E4B (:8092 CPU) — `docs/research/second-opinion/20.md-bolt.json`:

- **agrees_with_primary_verdict: TRUE**
- Claims graded: **5/5 supported.**
- Dissent (non-blocking, same label-semantics class — the adjudication
  already carries the A-3/A-18/A-19 gate-semantics note): "PASS (full, gate)"
  ≠ primary label settled; the artifact correctly gates the verdict on the
  pre-registered ablation and flags the unverified dbos-transact-rust
  citation without compromising the core claim. **No patch; Bolt corroborates
  the technical core (5/5) and re-states the already-handled caveat.**
- **Net: Bolt AGREES (first TRUE since 16). Streak unaffected. 20 closed.**
