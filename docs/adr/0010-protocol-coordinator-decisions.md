# ADR-0010 — Protocol coordinator: service-not-REST transitions, commit-time fence, FOLLOWUP reviewer wake set

**Date:** 2026-11-20 · **Status:** Accepted · **Task:** T3.7

## Context

T3.7 implements the §14 protocol layer (pure transition table, generations,
assignments, run-start dispatch, §18.1 gap report). Three behaviors are not
fixed by the spec text and had to be decided:

1. **Transport for transitions and the gap report.** §16.2's API table
   contains no transition or gap-report routes, and §15 lists operator
   controls as pause/resume/step/stop/kill/content only. The OpenAPI
   contract test enforces the §16.2 table (off-table routes fail the gate).
2. **Fence reach.** §14.5 says a transition must fence the prior phase. It
   does not specify whether a `running` prior-phase activation is cancelled
   mid-flight or allowed to finish.
3. **FOLLOWUP entry wake set.** §14.3's phase-contract text names the
   FOLLOWUP entry actors tersely; §14.4's permission matrix lists who may ACT
   in FOLLOWUP (investigator + critic + auditor) — the same reviewer set as
   CROSS_EXAM.

## Decision

1. **No operator REST endpoints.** Transitions are runtime-driven: a
   step-produced snapshot is applied by the `ProtocolCoordinator` service in
   one `MutationService` effect (§7.2 key
   `run:<id>:phase:<gen>:transition`). The gap report is read from the
   `run_closures` row written at closure. An initial `api/protocol.py`
   router (POST `/transitions`, GET `/gap-report`) was deleted when the
   contract test's off-table check exposed the conflict — spec-faithful
   reading wins over convenience.
2. **Commit-time fence for running activations; explicit cancel for queued
   ones.** Only `queued` prior-phase `PhaseAssignment`s are cancelled inside
   the transition effect. A `running` prior-phase activation is fenced at
   COMMIT by the pre-existing `_validate_defaults` phase-generation check:
   its late research write lands as `phase_mismatch` and nothing commits
   (T-PHASE-1). Its §7.6 finalization path intentionally bypasses
   `_validate_defaults`, so the activation can still finalize cleanly. This
   reuses the T1.3 fence instead of inventing a new cancel path.
3. **FOLLOWUP entry wakes the full reviewer set** (investigator + critic +
   auditor), i.e. the same set as CROSS_EXAM. Rationale: the §14.4 matrix is
   the normative permission source, and a phase entry that wakes only the
   subset able to *propose* followups would starve the reviewer wake that
   §14.4's FOLLOWUP row grants.

## Consequences

* The coordinator's public surface is service calls (used by the worker /
  step path), not HTTP — no new §16.2 rows, no new OpenAPI surface.
* Fence correctness depends on the §7.6 generation check staying in
   `_validate_defaults`; any future bypass there (new restricted-finalizer
   variants) must re-check `phase_generation` or the T-PHASE-1 guarantee
   weakens. Covered by `test_protocol_t37.py::test_t_phase_1`.
* FOLLOWUP entry produces 3 entry wakes per eligible member instead of 1 —
   the scheduler (T3.6) dedups per (room, agent, reason) so this is cheap;
   the wake set is asserted in the unit tests.
