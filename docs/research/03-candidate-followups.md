# Debate 03 candidate follow-up motions (operator curation backlog)

Source: Debate 03 (D3, state-ownership) synthesis, run `01a25d7a-0166`,
room `01a25d79-ff7f`, 2026-12-10. **Candidates the room produced — NOT in the
pre-registered queue.** Operator decides admission. Each recorded with trigger /
scope boundary / load-bearing gate.

> **Sequencing:** none may displace the pre-registered order
> (03 → A-5 → I-3 → 13 → 14 → …). Candidate 1 (reconciliation mechanicality)
> is the natural next state-ownership motion; Candidate 2 (Tier 1 boundary) is
> the cheapest (single failure scenario, two testable halves); Candidate 3
> (trust-decision count) is the metric-isolation motion.

## Candidate 1 — Reconciliation mechanicality + cost proportionality
> **ADMITTED 2026-12-14** → pre-registered spec at `docs/research/motion03f6-reconciliation-mechanicality-spec.md` (operator; H1 mechanicality = live 2h F6-config-c, H2 cost ≤20% soft half; frozen advance/flip rule). Next-open after the M05 ARA.


- **(i) Motion:** "The reconciliation rule for code-version-to-checkpoint
  mapping is **mechanical** (deterministic, bounded re-execution of ≤1 flagged
  step) in the F6 upgrade scenario, AND the total operational overhead of the
  checkpoint table (migration, retention, backup) is **≤20%** of the
  transcript's existing operational surface at Agora's current run volume."
- **(ii) Trigger:** the F6 measurement is the single decisive unknown gating
  the ADR's transition from "experiment required" to "provisionally accepted";
  the overhead question (opp. Dissent 2 + exp-reviewer "one additional write"
  challenge) is the second load-bearing open item. Both raised and unresolved
  in THIS debate.
- **(iii) Scope boundary:** must NOT be argued into "should Agora use DBOS
  specifically" (implementation choice) or "all runs are Tier 2–3" (tiering
  policy). Tests reconciliation mechanicality + cost proportionality only.
- **(iv) Load-bearing gate:** G5 (citation integrity) + the **pre-registered F6
  code-change spec**. Any deviation (step 3: `String` → `(String, Vec<String>)`,
  same names, same count, code-version-hash detectable) invalidates the
  measurement.
- **Operator note:** this is the 2-hour F6-config-c minimum viable test the
  four seats converged on — the cheapest first move if the ADR is to advance.

## Candidate 2 — Tier 1 boundary confirmation

- **(i) Motion:** "For Agora's current Tier 1 workload (short, single-tool, no
  external side effects), transcript-as-authority with narrow idempotency keys
  for ≤3 non-idempotent tools achieves **zero duplicate effects AND operator
  repair time ≤ 2 minutes**, confirming the checkpoint store's authority is
  functionally unnecessary for this tier."
- **(ii) Trigger:** the affirmative conceded Tier 1 to the opposition; the
  opposition's inverted-c alternative is the strongest surviving alternative
  for Tier 1. Establishes the Tier 1 boundary empirically.
- **(iii) Scope boundary:** must NOT be argued into "transcript-as-authority
  for ALL tiers" (Tier 2–3 recommendation stands) or "idempotency keys suffice
  for multi-step runs with inter-step dependencies" (Tier 3 boundary where
  option (c) wins unconditionally). Tests Tier 1 only.
- **(iv) Load-bearing gate:** G2 (falsifiable decisive test). Two testable
  halves: (1) zero duplicate effects with idempotency keys, (2) repair time
  ≤2 min. Both measurable in a single Tier 1 failure scenario. If either half
  fails, the motion is rejected.

## Candidate 3 — Trust-decision count as cognitive-burden gate

- **(i) Motion:** "The trust-decision count (metric 5c) for option (c) in
  Tiers 2–3 is **≤1** across F1–F5, AND the trust-decision count for option (a)
  is **≥2**, confirming the store's authority reduces the operator's cognitive
  burden (not just wall-clock time) in the authority question."
- **(ii) Trigger:** the exp-reviewer raised the cognitive-load concern as their
  own counterargument (Round 1) and formalized it as 5c (Round 2); the R2 flip
  condition includes the trust-decision count as a conjunct. The stuck-ENQUEUED
  incident's cost was the trust *decision*, not just the time.
- **(iii) Scope boundary:** must NOT be argued into "the operator should never
  need a trust decision" (≤1 is the bar, not 0) or "wall-clock is the only
  metric" (5c is a separate gate sub-metric). Isolates the cognitive-burden
  dimension from the wall-clock dimension.
- **(iv) Load-bearing gate:** G2 (falsifiable decisive test) + the pre-registered
  5c measurement protocol. 5c must be a **countable, observable integer event**
  ("how many times did the operator choose between two records?"), not a
  subjective rating. If the protocol cannot produce an integer, the metric is
  invalid and the motion is untestable.

## Curation options (operator)

1. **Admit none** — pre-registered queue continues; 03's reconciliation rule +
   tiering stay a fixed input for any future state-ownership motion.
2. **Admit Candidate 1** — the F6-config-c minimum viable test is the cheapest
   path to move 03's ADR from "experiment required" toward a decision.
3. **Admit Candidate 2** — the single-scenario, two-half boundary confirmation
   is the fastest empirical win.

The pre-registered queue is **unaffected** by this backlog until the operator
admits one of these.
