# ADR-SDX-012 — The standing population is the room's real members; a per-room recompute failure is skipped, never fatal

**Status:** Accepted (live soak T-SDX-50, operator-approved)
**Date:** 2026-11-30
**Phase:** S5 (Standing & Evaluation) — regression fix found by T-SDX-50
**Related:** ADR-SDX-011 (standing & evaluation), spec §5 (per-agent axis
snapshots), §5.1 (7 axes over the ledger)

## Context

The T-SDX-50 live soak (2026-11-30, operator-approved) caught a fatal
defect on the worker's very first tick: the dev DB carried a room
(`9051bea6…`, test residue) whose `posts` table held a row with
`author = 'member'` — a literal string, not an agent UUID (the `author`
column is `String(64)` and carries **no FK**; it is ledger data and
therefore untrusted).

`StandingRecompute.recompute_room` built its per-agent candidate
population from the *raw* keys of the axis inputs (`str(p.author)`,
`str(st.agent_id)`, …) and then bound every candidate as
`SdxStandingSnapshot.agent_id` — which **is** an FK to `agents.id`.
asyncpg rejected the binding (`invalid UUID 'member'`), the exception
propagated through `run_pass`, and — because the worker tick loop does
not bound deterministic-pass failures — the **worker process died**.
The worker owns all live dispatch, capability processing, and
reconciliation; its death halts the entire deployment.

## Decision

Two changes, both in `services/standing_recompute.py`:

1. **The candidate population is the room's real members.** After
   collecting the union of every axis's author/agent keys, the set is
   intersected with the keys of `_member_lineage_families` (exactly the
   `RoomMember` agent-ids). This is spec-faithful: standing is a
   *per-member* record (spec §5: "for every agent **in the room**"),
   and `family_of` is already computed for the same population.
   Non-member authors (ledger residue, system rows) have no standing by
   design. In every room whose post authors are all members — the
   normal case, including all S5 test rooms and the t61 seed room —
   the intersection is a no-op; digest and written-row counts are
   unchanged.
2. **A per-room recompute failure is logged and skipped, never
   re-raised.** `run_pass` now catches the per-room exception, rolls
   back that room's transaction, logs with `exc_info`, and `continue`s
   to the next candidate room. The pass is per-tick (spec: after each
   session closure + nightly), so a transiently-bad room retries on
   the next tick. One room's bad ledger state can no longer take down
   the worker.

## Consequences

- FK-safety by construction: the only values ever bound to
  `SdxStandingSnapshot.agent_id` are `RoomMember.agent_id` values.
- The worker is now resilient to arbitrary per-room standing-state
  corruption (defense in depth beyond fix 1).
- Rooms whose post authors are NOT members will have fewer (or zero)
  standing rows than a naive per-author count — correct per spec, and
  the difference is visible in the snapshot event's
  `snapshots_written` count.
- Regression tests: `test_non_member_author_no_snapshot_t55` (the
  exact live residue shape: a member post + an `author='member'`
  finding → member snapshot lands, no row for the non-member,
  idempotent second pass) and `test_run_pass_survives_bad_room_t55`
  (simulated per-room failure → `run_pass` returns normally).
- No event-catalog, migration, API, or formula-version change
  (`FORMULA_VERSION` stays `sdx-stand-v1`); the digest is computed over
  the room's ledger inputs, which are unchanged.
