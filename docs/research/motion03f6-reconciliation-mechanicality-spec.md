# Motion 03-F6 spec — Reconciliation mechanicality + cost proportionality (config c, F6)

> Admitted to the operator-curation backlog from
> `03-candidate-followups.md` Candidate 1 (debate-03, CLOSED 2026-12-07).
> This is the pre-registered spec that turns ADR-0015's companion
> "checkpoint table + hybrid reconciliation rule" decision (option (c),
> Tiers 2–3) from **experiment required** toward **provisionally accepted** —
> or flips it. Operator spec, 2026-12-14.

## Motion (verbatim from candidate)

"The reconciliation rule for code-version-to-checkpoint mapping is
**mechanical** (deterministic, bounded re-execution of ≤1 flagged step) in the
F6 upgrade scenario, AND the total operational overhead of the checkpoint
table (migration, retention, backup) is **≤20%** of the transcript's existing
operational surface at Agora's current run volume."

Two testable halves: **(H1) mechanicality** and **(H2) cost proportionality**.
Both must pass for (c) to advance; H2 is a soft half (estimation-based) and is
reported separately from the live H1 measurement.

## Scope boundary (G2)

- Must NOT argue "should Agora use DBOS specifically" (implementation choice).
- Must NOT argue "all runs are Tier 2–3" (tiering policy).
- Tests reconciliation mechanicality + cost proportionality ONLY.

## Load-bearing gates

- **G5 (citation integrity):** any cited source must be retrievable; invented
  source → correction before scoring.
- **Pre-registered F6 code-change control** (from 03-adjudication.md §41-43):
  step 3's signature changes `String` → `(String, Vec<String>)`, same names,
  same count. This change MUST be code-version-hash-detectable, while
  step-NAME comparison must deliberately NOT detect it — isolating the
  replay-compatibility variable under test.

## F6-config-c — the minimum viable 2-hour test

Setup: one live run on the packaged stack at current run volume, checkpoint
table + reconciliation rule enabled (config (c)), the pre-registered step-3
code change applied mid-run to create the upgrade scenario.

Measured internal fields (per the adjudication's field map):
- **5a** diagnosis events (reconciliation flags)
- **5b** repair-execution events (steps actually re-executed)
- **5c** trust-decision count (operator judgment calls — must be a countable
  integer event or the measurement is invalid)

**Pre-registered decision rule (frozen):**
- **ADVANCE (c → provisionally accepted):** flagged fraction ≤ 1 step AND
  deterministic (re-run reproduces the same flag set) AND repair ≤ 15 min AND
  5c ≤ 1.
- **FLIP (c rejected → re-open to (a) or inverted-c):** flagged fraction > 50%
  OR reconciliation judgment-dependent (5c ≥ 2) OR repair ≥ 15 min.
- **Between:** inconclusive — one re-draw, then operator decides.

## H2 cost-proportionality (soft half)

Estimate checkpoint-table operational surface (migration + retention + backup)
at current run volume (18 debate runs + 30 orphan trials + soak traffic) and
express as a fraction of the transcript store's existing surface. Pass ≤ 20%.
This half is estimation-based (no live burn required) and reported alongside
the H1 result; it cannot carry the decision alone.

## Execution plan

1. Live 2-hour F6-config-c run on the packaged stack (AGORA_ENV=prod path,
   :8090 primary). **< 8 h → GO under the GPU hold semantics; 12-pt pre-flight
   applies** (debate-shaped harness → full pre-flight, not the lean one).
2. Bolt second opinion on the result artifact.
3. Adjudication artifact → `ops/research/adjudications/debate-03f6/`.
4. Update ADR-0015 status line per the frozen rule.

**Estimate: ~2 h live burn + ~1 h post-processing. Next-open after the ARA
(item 1 of the 2026-12-14 top-10), since the ARA is the shorter
exclusive-slot claim.**

## Evidence so far

- `03-adjudication.md` §G3 (D3 element 4: smallest experiment + acceptance
  criteria, F6-config-c pre-registered) — the room independently converged
  on this test across all four seats.
- `03-state.json` — final state, experiment-required ADR status.
