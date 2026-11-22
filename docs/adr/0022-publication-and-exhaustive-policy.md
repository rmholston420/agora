# ADR-0022: Publication and exhaustive policy — private drafts, leave-INDEPENDENT publish effect, §14.4 matrix enforced live

Date: 2026-11-21
Status: accepted
Task: T6.1 (spec §14.4, §14.5, §6.6, §16.3, T6.1 row 1726)

## Context

T3.x built the pure policy matrix (`core/policy.py`, §14.4) and the controller
enforces it per action, but two §14.5 obligations were never implemented, and
the matrix had only pure-level unit coverage (T-ACT-2 in T3.1) — no proof that
the LIVE controller commits exactly what the matrix allows.

1. **Independent drafts were world-visible.** §14.4: posts and claims made in
   the INDEPENDENT phase are **private** until publication. The controller's
   write path stamped `visibility=Visibility.room` unconditionally in
   `_apply_post`, `_apply_propose_claim` (v1), and `_apply_revise_claim` (vN),
   so two independent investigators could read each other's drafts during the
   independent window — a direct peer-work leak (§6.6).
2. **PUBLISH was a no-op.** The transition table's PUBLISH phase and the
   graceful path that skips it (INDEPENDENT → SYNTHESIS on graceful stop)
   both leave INDEPENDENT, but nothing flipped drafts to peer visibility,
   shared discovery grants, or emitted the §16.3 `post.published` /
   `source.access_granted` events.
3. **The matrix was never verified against the live controller.** The
   exhaustive suite existed at the pure `check_action` level only.

## Decision

### Draft visibility is phase-derived at the write path

`services/controller.py` gains a one-line helper:

```python
def _draft_visibility(phase: str) -> Visibility:
    return Visibility.private if phase == "INDEPENDENT" else Visibility.room
```

All three draft write sites use `visibility=_draft_visibility(c.phase)`.
`ActionController.phase` is the run's LIVE phase (set at activation by
`workflow.py`), so a draft written during INDEPENDENT is private and the same
action in CROSS_EXAM is room-visible. The read path needed no change:
`context_loader._visible_posts` already filters `visibility != private OR
author == self`, and the controller's reference checks already scope grants.

### Publication fires when LEAVING INDEPENDENT, inside the transition transaction

`ProtocolCoordinator._publish(session, room, run)` runs in
`_apply_transition` when `current == Phase.INDEPENDENT` — i.e. it fires for
both the explicit `… → PUBLISH` step and the graceful `INDEPENDENT →
SYNTHESIS` skip, so publication is phase-leave semantics, not a PUBLISH-phase
side effect. Within the transition's single transaction it:

1. **Flips drafts**: `UPDATE posts SET visibility='room' WHERE
   run_id=… AND visibility='private'`, and the same for `claim_versions`.
2. **Shares discoveries**: for every `EvidenceLink` on now-public claim
   versions, join `Passage → SourceVersion` and, where an owner-scoped grant
   (`owner_agent_id IS NOT NULL`) exists, upsert a run-scoped peer grant
   (`owner_agent_id IS NULL, scope='run'`) via the existing
   `make_grant`-shaped dedupe (same keys → no duplicates on replay).
3. **Emits events**: one `post.published` (with the published post ids) and,
   per newly shared version, one `source.access_granted`, each with the
   standard `Room.last_seq += 1` → `Event` → `flush` → `pg_notify` secondary
   pattern from T5.6.

Idempotency: the transition carries a §7.2 logical key, so a replayed
transition re-runs `_publish`, but both the UPDATEs (already-room rows stay
room) and the grant upserts (same dedupe keys) are naturally idempotent, and
event rows are keyed by the transition's logical key like every other effect.

### The §14.4 matrix is verified LIVE, exhaustively

`tests/integration/test_publication_t61.py` (298 tests):

- **`test_t61_independent_drafts_stay_private`** — two investigators, same run,
  same phase: A posts + proposes; B's loaded context contains none of A's
  drafts (e2e independent leak, the §6.6 acceptance case).
- **`test_t61_graceful_stop_publishes`** — graceful stop from INDEPENDENT to
  SYNTHESIS: drafts flip to `room`, the discovery grant becomes run-scoped
  peer-visible, `post.published` + `source.access_granted` land in the event
  log with contiguous `room_seq`, and B now sees A's published post.
- **`test_t61_exhaustive_matrix_live`** — 10 families × 4 roles × 8 phases
  (320 cells, 298 run after oracle pruning) against the LIVE
  `ActionController.execute_batch`: each cell is seeded minimally (claim /
  version / objection / granted passage exactly when the family's reference
  check needs one) and the outcome is asserted against an independent
  `FAMILY_ORACLE` transcribed from §14.4. Denied cells must commit **zero**
  domain rows and carry the exact fixed policy message (the
  `test_controller.py` machine-reason convention — the stable human string,
  e.g. `"no agent actions are valid in this phase"`, not a reason enum);
  allowed cells must accept.

## Consequences

- INDEPENDENT isolation now holds end to end (write path + read path +
  publication), closing the §6.6 leak.
- `post.published` / `source.access_granted` appear on the SSE stream at
  leave-INDEPENDENT; the frontend needs no new handler (it already renders
  room-visible posts and treats unknown event types as data-only).
- The live matrix test is the standing guard: any future drift between
  `policy.py` and the controller's commit behavior fails a cell.
- One-line ADR note on an ambiguity: §14.5 names the PUBLISH phase but the
  graceful stop skips it; we bind publication to **leaving INDEPENDENT**
  (both paths), so no draft ever reaches SYNTHESIS unpublished.
