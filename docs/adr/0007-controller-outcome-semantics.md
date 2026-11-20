# ADR-0007 — Controller outcome semantics + objection-assessment constraint

**Date:** 2026-11-20 · **Status:** Accepted · **Task:** T3.4

## Context

The controller (§8.3) is the single commit path between a model-produced
action batch and the domain. Two points were not fixed by earlier tasks and
needed an explicit decision:

1. **How rejections are reported and ordered.** A batch may mix valid,
   policy-rejected, and commit-rejected actions. The spec (§8.3/§8.4)
   requires per-action outcomes but does not pin the ordering/reporting
   semantics or how cross-run references are reported.
2. **An assessment-target constraint mismatch.** The T1.1 DDL
   (`ck_assessment_target_type`) enumerated `('claim','evidence',
   'synthesis')` but the spec's objection-assessment rule (§7.63: "objection
   `upheld`, `dismissed`") and the §14 permission matrix
   ("Assess/dispose objection → Auditor") already required assessing
   objections, and the T1.2 `Assess` action schema already admitted
   `target_type: "objection"`.

## Decision

**Outcome semantics (chosen to match the spec's commit-time framing):**

* **Parse-first, then decide, then commit.** `parse_batch` runs before
  policy. A structurally invalid batch → `BatchVerdict(structural=False)`,
  ZERO per-action decisions, ZERO effects (T-ACT-1 carried to commit time).
  No partially-applied batch is ever produced.
* **Per-action sequential commit.** Each accepted action commits as its own
  logical effect (via `MutationService.execute`), in batch order. A later
  rejection never rolls back an earlier commit — earlier effects are
  preserved. This is the "later rejection preserves earlier effects"
  acceptance row made literal.
* **Uniform `not_found`.** A referenced entity that is missing OR lives in
  another run reports the identical `not_found` reason. Distinguishing the
  two would leak cross-run existence/ownership. `ownership_denied` is
  reserved for the specific §8.4 commit-time ownership check (claim
  revise/withdraw by a non-author), and `version_conflict` for stale
  versions (INV-19).
* **Rejection reporting.** Every action — accepted or rejected — records a
  durable `action_outcomes` row keyed by `activation_action_key` (replay
  idempotency) and a catalog event; `BatchExecution.outcomes` mirrors them
  on the wire using the fixed machine-reason vocabulary (no free-text
  reasons cross the boundary).

**Objection-assessment constraint:** the check constraint is a T1.1
artifact that predates the objection rule; the spec and the action schema
already agree objections are assessable. The constraint (not the spec or
the schema) is the outlier, so it is corrected in place — a new Alembic
revision (`b7c9d2e4f6a8`) atomically drops and re-adds
`ck_assessment_target_type` as
`('claim','evidence','synthesis','objection')`. This is an additive,
backward-compatible widening (a row that was valid before is still valid);
downgrade restores the prior set. No data is migrated.

## Consequences

* Positive: no partial batch can ever commit; cross-run references cannot
  leak; replay idempotency is enforced at the key, not the caller; auditor
  objection assessment (a §14-mandated capability) now actually works
  end-to-end.
* Trade-off: widening the DB constraint means the ORM model and the
  migration must be kept in lockstep (both changed in this task). The
  `test_make_migrate_idempotent` head-revision assertion had to be updated
  to `b7c9d2e4f6a8`.
* Alternative considered: adding a separate `objection_assessments` table
  or a distinct action type. Rejected — the spec (§7.63) explicitly models
  objection verdicts within the same assessment verdict vocabulary, and the
  T1.2 schema already unified them; a separate path would diverge from both.
