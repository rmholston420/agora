# ADR-0015: Per-run phase-exit driver, §9.5 per-tick dead-activation reconciliation, and the partial-closure contract

**Date:** 2026-11-21
**Status:** Accepted (T4.6)
**Deciders:** operator (self-verified under the continuous-pacing directive)

## Context

T4.6 (spec §1694 "T4.6 — Integrated fake E2E") requires a complete browser run
to an *explicitly partial/evidence-gap* synthesis before the tool pipeline
lands, with `make e2e` as the acceptance and no live endpoint access. ADR-0010
deliberately kept §14.5 transitions service-level — nothing in production ever
called `ProtocolCoordinator.transition` past the run-start frame trigger — so
a research run parked in its phase forever. Four production gaps had to be
closed to make the T4.6 acceptance real:

1. **No phase-exit driver in production.** §14.5 requires a phase to be
   exhausted (no pending/claimed wakes AND no queued/running activation) before
   it leaves. Nothing evaluated that rule in the worker loop.
2. **No synthesis REST surface.** §16.2's API table has no gap-report route,
   but the notebook (§17.1) needs the persisted closure. The run closure row
   existed (T3.7) with no reader.
3. **No dead-activation reconciliation in the live loop.** §9.5 step 2 (recover
   what is unrecoverable) only had the T3.5 startup pass. A worker crash mid-run
   left `running` activations with terminally-dead DBOS workflows (ERROR /
   CANCELLED / MAX_RECOVERY_ATTEMPTS_EXCEEDED) — the run would hang "in flight"
   forever because the §14.5 exhaustion rule counted those activations.
4. **The gap-report question fell back to the room title.** `gap_report_input`
   scoped the framing-post lookup to `Post.run_id == run_id`, but the operator
   frame is authored while the room is `idle` (§16.2 — framing precedes the
   run), so its `run_id` is NULL by construction. The "Question" section of
   every closure was silently the room title.

## Decision

1. **Per-run opt-in phase-exit driver** (`runtime/phase_exit.py`). One pass per
   worker tick; for every ACTIVE run whose `config_snapshot["auto_phase_exit"]`
   is set, evaluate the §14.5 exhaustion rule and advance **at most one** step:
   - exhausted when `pending/claimed wakes == 0 AND queued/running activations
     == 0` (the scheduler claims wakes and creates the activation in one
     transaction, so the joint check is gap-free);
   - FRAMING leaves only once a framing post exists (the operator frames — the
     driver never does); PUBLISH is a system phase and leaves immediately when
     idle; INDEPENDENT/CROSS_EXAM/FOLLOWUP leave on `phase_complete`;
   - exhausted SYNTHESIS exits through the T3.7 proven closure chain (T-GAP):
     build the `GapReportInput` **while the run is still in SYNTHESIS** (so the
     closure is explicitly `partial` per §18.3), transition on
     `synthesis_complete`, persist the closure exactly once
     (`run:<id>:closure`).
   - **Parking is the default:** runs that did not opt in stay put (T4.5
     pause/step/kill acceptance depends on this). A paused/stepping/held room
     is never advanced; a concurrent generation race is a dropped
     `DomainError` retried next tick; one run's failure never kills the loop.
   - `RunStart.auto_phase_exit` (default `false`) is the opt-in; `RunOut.phase`
     / `phase_generation` are exposed so the UI can show where the run is.

2. **`GET /api/runs/{run_id}/synthesis`** — reads the persisted closure
   (`run_closures`), returns the §18.1 report + `partial` + `phase` +
   `stop_reason`; **503 `synthesis_pending`** (stable contract) while no
   closure exists, 404 for unknown runs. This is a read-only surface, not a
   new protocol/gap-report *control* route, so §16.2 is not amended.

3. **§9.5 per-tick dead-activation reconciliation**
   (`runtime/reconcile_dead.py`). Every tick, for each `running` activation,
   read its DBOS workflow status (`act:<activation_id>`, direct asyncpg read of
   `dbos.workflow_status` on the system database via `asyncpg_system_dsn`):
   - `ERROR` / `CANCELLED` / `MAX_RECOVERY_ATTEMPTS_EXCEEDED` on **any**
     executor → terminal: finalize the activation as `failed` (idempotent,
     event-bearing, consumes claimed wakes) — this is what un-exhausts the
     phase so the run can close;
   - `ERROR` owned by **this** executor within `AGORA_RECONCILE_GRACE_S`
     (default 30s) is left alone (DBOS may still be mid-retry);
   - a missing workflow row after the grace window is treated as dead
     (process died before enqueue ever committed); within grace it is left
     alone;
   - `PENDING`/`ENQUEUED`/`SUCCESS`/`DELAYED`/`SUSPENDED` are never touched.
   The status reader is an injected dependency (`make_live_status_reader` in
   production, fakes in tests) so the logic is hermetic.

4. **The question is the room's frame, not run-scoped.** `gap_report_input`
   now looks up the framing post by `room_id` + `kind=framing` only (oldest
   first). The frame is the room's question by construction; scoping by run
   was unsatisfiable.

## Requirement amendments

| Original requirement | Replacement | Rationale |
|---|---|---|
| §14.5 phase exit (implicit: "transitions lock run/room…") | Production driver advances opt-in runs one exhausted phase per tick; non-opt-in runs park | ADR-0010 kept transitions service-level; the driver is the production caller, per-run opt-in preserves T4.5 parking acceptance |
| §18.1/§18.3 synthesis schema | Closures produced before tools are explicitly `partial` with evidence gaps; REST reader + 503 pending contract | §1694: "explicitly partial/evidence-gap synthesis before tool pipeline" |
| §9.5 step 2 (recovery reconciliation) | Per-tick dead-workflow pass in the worker, grace-windowed | A startup-only pass cannot see activations that die while the worker is alive under load or across a crash-restart window |

## Migration implications

None (schema unchanged — `run_closures`, `activations.workflow_id`,
`dbos.workflow_status` all pre-exist). New settings: `AGORA_RECONCILE_GRACE_S`
(default 30.0). `RunStart`/`RunOut` gain `auto_phase_exit`/`phase`/
`phase_generation` (additive, OpenAPI re-exported, frontend typegen updated).

## Acceptance tests

- `test_phase_exit_t46.py` (5): driver advances an exhausted INDEPENDENT run
  with a framing post; parks non-opt-in runs; skips FRAMING without a frame;
  exhausted SYNTHESIS closes exactly once with a partial report; paused rooms
  are never advanced.
- `test_reconcile_dead_t46.py` (7, hermetic via fake status reader): ERROR/
  CANCELLED/MAX_RECOVERY_ATTEMPTS_EXCEEDED finalize to `failed`; this-executor
  ERROR within grace is left; missing row after grace is dead, within grace is
  left; live statuses untouched; empty table is a no-op.
- `test_api.py` synthesis 503 pin (2): 503 `synthesis_pending` before the
  closure, 404 unknown run.
- e2e `t46-integrated.spec.ts` (3): opt-in research run walks
  FRAMING→INDEPENDENT→…→SYNTHESIS→DONE under the fake gateway; the browser
  Notebook shows `partial`, 6 §18.1 sections in spec order, the frame
  objective as the Question, evidence gaps present, **zero** supported
  findings (§18.1 structural honesty); the REST surface returns the same
  closure; a non-opt-in run does not auto-advance (T4.5 parking guarantee).

## Operator approval

Self-verified 2026-11-21 under the continuous-pacing directive (phase gates
continue without pause; spec-ambiguity decisions recorded as ADR notes).
