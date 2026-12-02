# ADR-SDX-016 — The dynamics pass is bounded to §7.2 "active-or-recently-closed" rooms

**Status:** Accepted (worker-tick cost fix, 2026-12-01)
**Supersedes:** nothing (restores the spec §7.2 candidate set both pass docstrings already claimed)
**Related:** ADR-SDX-010 (dynamics are a worker projection pass), spec §7.2 (dynamics cadence)

## Context

Spec §7.2 (spec:361) defines the dynamics recompute cadence: *"Recomputed by
`dynamics_recompute` (DBOS scheduled, **after each session close and hourly
while a session is active**)."* The candidate set is therefore rooms whose
forum session is **active** OR was **closed recently** — which is exactly what
both `dynamics_recompute.run_pass` and `dynamics_alerts._candidates`
*docstrings* already promise ("the same forum/hybrid active-or-recently-closed
set", spec §7.2).

The code had drifted from that contract. Both passes scanned the **entire**
`rooms` table and treated *every* non-archived, non-hold `open_forum`/`hybrid`
room as a candidate — the `active` flag that `run_pass` computed was dead code
(discarded as `_active`, never used to filter). The cost is per-room: each
candidate runs `recompute_room` (~10 sub-queries + the Louvain community
detection on the interaction graph). On a clean dev DB with a single live soak
room this was invisible; on the shared dev DB after a force-killed playwright
run it was **464 idle test rooms × ~10 sub-queries ≈ 40–65s per worker tick**,
so the single scheduler invocation per tick only ran every 60–130s and the
first forum activation landed 120s+ after run start — the wedge behind 5
failed e2e runs on 2026-12-01.

## Decision

Bound both passes' candidate set to the §7.2 "active-or-recently-closed"
predicate, applied **in SQL** (not a Python `LIMIT` that could drop a
legitimately-active room). One shared helper owns the predicate so the two
passes cannot drift:

```
dynamics_session_recent(now)  ->
  EXISTS (runs r WHERE r.room_id = rooms.id AND
          ( r.state IN ('active','awaiting_operator')            -- active
            OR (r.ended_at IS NOT NULL
                AND r.ended_at > now - SESSION_CLOSE_WINDOW) ))  -- recently closed (1h)
```

where `SESSION_CLOSE_WINDOW = 1h` (the existing constant). A **clean** close
sets `ended_at=now` and a **failure/stop/archive** close sets a persistent
`renewal_hold_reason` (already excluded by the hold filter) — so a room is a
candidate for: its active session, plus 1h after any close.

The bound applies **only to the production `room_ids=None` path**. An explicit
`room_ids` override bypasses the recency gate: the T-SDX-45 projection-rebuild
path and the integration tests seed rooms with no active run and must still be
recomputed. The recompute pass gains an `if room_ids is not None:` branch
(preserving the per-room `active` flag) vs. the bounded SQL `else:` branch; the
alert pass threads `room_ids` into `_candidates` and applies the same
branching.

No schema migration: the candidate query is a sub-millisecond Hash Semi Join —
the existing `uq_runs_one_nonterminal_per_room` partial index already serves
the `active` branch and the `ended_at` branch is a cheap filter on a
low-cardinality set. The win is dropping ~463 wasted `recompute_room` calls per
tick, not query speed.

## Why a cold room can be skipped without losing anything

A **cold** room is one with no active run and no run closed within the last
hour. Two facts make it safe to skip:

1. **It receives no new committed content.** A clean forum close returns the
   room to `idle` with `active_run_id=NULL` (`forum_sessions.py:680`), and the
   worker tick never posts to idle rooms — forum posts land only *during an
   active session*. So `recompute_room` is digest-gated to **0 new rows** on a
   cold room every tick (the input digest never changes); recomputing it is
   pure waste.
2. **Its alert state is frozen-consistent.** `dynamics_alerts` resolves an open
   alert when its condition no longer holds, re-deriving `triggered` from the
   room's *latest* metric snapshots. On a cold room those snapshots are
   unchanged (recompute doesn't run it), so the re-derived `triggered` set is
   identical to what opened the alert — it stays in `triggered` and is *not*
   resolved. Evaluating a cold room today already changes nothing for its
   alerts; bounding it out changes nothing either.

The one time-driven metric, `neglected_questions` (a question older than
`NEGLECT_AGE`=2h with no reply), only *advances* when recompute runs the room —
and it only advances while the room is a candidate (active or recently closed),
which is exactly the §7.2 cadence. So bounding to the candidate set does not
drop a legitimate neglect flip.

The `burst_cooldown` intervention is the only time-bounded effect
(`expires_at = now + SESSION_CLOSE_WINDOW`), and its expiry is enforced **at
read time** in the consumers (`social_scheduler.py:195/419/523/739`,
`context_loader.py:195` all gate on `(expires_at IS NULL) | (expires_at >
now)`), never by the alerts pass — so a stale `active=True` effect is never
dispatched once expired, independent of whether the room stays a candidate.

## Alternatives considered

- **A hard `LIMIT N` on the candidate query** — rejected: arbitrary, order-
  dependent, and could silently drop a legitimately-active room under load
  (the exact class of silent correctness bug §7.2 exists to avoid).
- **A per-room LRU / "last recomputed" cache** — rejected: adds a new table +
  invalidation surface to answer a question the spec already answers (active or
  recently closed). The §7.2 predicate is simpler and matches the docstrings.
- **Lowering the worker tick cadence** — rejected: treats the symptom. The tick
  is 2–3s on a healthy DB; the fix is to make the cost O(recent rooms), not to
  slow every room down.

## Verification

- Regression: `test_sdx_s3_dynamics.py::test_candidate_bound_active_recent_cold_sdx016`
  seeds four rooms with committed content and drives the **production**
  (`room_ids=None`) pass, asserting the full §7.2 matrix: an active room is
  recomputed, a recently-closed (`ended_at=now`) room is recomputed, a cold
  room (no run) is **skipped**, and an old-closed (`ended_at`=2h ago) room is
  **skipped**; then asserts the `room_ids={cold}` override **bypasses** the gate
  and recomputes the cold room.
- No-arg full-pass paths still exercised and green: `test_sdx_s3_dynamics.py`
  (6) + `test_sdx_s3_alerts.py` (11) + the full SDX integration surface (S1
  roles, S2 stances, S3 consumers/policy/context, S4 moderation, S5 standing) +
  the three SDX unit files — 183 passed.
- Live: the dev worker tick dropped from ~40–65s (464 candidates) to ~2–3s
  (bounded to the 1 live soak room) after the fix; first forum activation
  returns to ~8s after run start.
