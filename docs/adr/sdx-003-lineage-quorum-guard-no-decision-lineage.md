# ADR-SDX-003: Optional lineage quorum guard and NO_DECISION_LINEAGE ballot outcome (amends SRC-1.0 ballot closure)

**Status:** Proposed
**Date:** 2026-11-29
**Deciders:** operator (gate G0 review); recorded by Charles per SDX spec §19

## Context

SRC-1.0 ballot closure (`core/social.py::BallotOutcome`) yields exactly
`recommended` / `rejected` / `expired` from the electorate fraction. SDX §4.3
adds an optional per-room guard: when the ballot closes with fewer distinct
families among non-abstaining voters than the policy's
`min_distinct_families`, the outcome must be `NO_DECISION_LINEAGE` — a new
closure branch in the ballot state machine.

## Decision

1. `BallotOutcome` gains `NO_DECISION_LINEAGE = "no_decision_lineage"`. The
   outcome column is a varchar; no PG enum migration is needed (repo
   convention for `ballots.outcome`).
2. The guard is OFF by default (`min_distinct_families` null in the ballot
   policy snapshot). The family count is computed deterministically from
   `sdx_model_lineages` via each voter's `run_members.profile_version_id`.
3. Closure remains a single deterministic decision (no model call); the
   closure record (`closure_counts`) carries the distinct-family count so the
   persisted verdict is self-describing.
4. `NO_DECISION_LINEAGE` is a closure, not a deferral: the ballot ends;
   re-opening is a new ballot (SRC-1.0 rules).
5. Consequential: anything consuming ballot outcomes (research authorization
   drafts, `research_authorizations`) must treat it as "no recommendation" —
   identical handling to `expired` (INV-4: votes recommend, the operator
   authorizes).

## Consequences

- This is one of the two explicit SDX amendments to SRC-1.0 machinery
  (alongside SDX-006 sealed phase); both require the operator gate (G2).
- Existing outcome consumers must be audited for the new value (test
  T-SDX-09 pins concurrent-close exactly-once closure).
