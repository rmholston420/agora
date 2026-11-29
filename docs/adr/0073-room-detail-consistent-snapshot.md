# ADR-0073 — Room detail read under a consistent snapshot (G7)

**Status:** Accepted (2026-11-28, operator standing goal: full audit → fill gaps, implemented live-verified).

**Context**
Spec §16.3 requires `GET /api/rooms/{id}` to return a "Consistent detail
with `snapshot_seq`." The audit (G7, LOW) flagged that `get_room`
assembles its response from several separate statements (room row,
members, frame, consequential rows) inside the default READ COMMITTED
session, so each statement can see a *different* committed snapshot.
`snapshot_seq` (= `last_seq`) is therefore not guaranteed to cover the
member/permit data read after it: a concurrent member add can be
reflected in `members` while `snapshot_seq` still predates the event
that appended it. Clients using `snapshot_seq` as the replay-from
cursor for the room event stream could miss the event that explains a
member they just saw.

**Decision**
Pin the `get_room` read transaction to **REPEATABLE READ** so every
statement in the detail assembly sees one consistent snapshot:

- `db/session.py`: `session_scope` gains an `isolation: str | None`
  keyword. When set, the first statement executed in the scope is
  `SET TRANSACTION ISOLATION LEVEL <level>` (a valid statement inside a
  running transaction; it takes effect from the next snapshot, which is
  the first real statement). Default `None` preserves the engine
  default (READ COMMITTED) for every other call site — the change is
  opt-in per endpoint, not a global policy flip.
- `api/rooms.py`: `get_room` now opens
  `session_scope(..., isolation="REPEATABLE READ")`. The detail's
  `snapshot_seq` and all rows it summarizes come from one snapshot, so
  the §16.3 consistency claim is met by construction.

Why REPEATABLE READ (not SERIALIZABLE): the endpoint is a read-only
monitoring surface; SERIALIZABLE would add retry risk for no extra
guarantee here. Why per-endpoint (not global): READ COMMITTED remains
correct for single-statement reads and mutations elsewhere; widening
isolation globally would only add snapshot-bloat cost to write paths
that don't need it.

**Consequences**
- `snapshot_seq` is now a sound replay cursor for room-detail consumers
  (the GUI's `last_seq`-based SSE replay, exports).
- REPEATABLE READ snapshots live until transaction end — `get_room`'s
  scope is short (a handful of indexed reads on one room), so snapshot
  lifetime is negligible.
- No schema change, no API shape change (`snapshot_seq` already existed;
  it just became trustworthy).

**Evidence (live, real API on :8400 against the podman dev DB)**
- `GET /api/rooms/{id}` (Open forum) → 200, `snapshot_seq == last_seq`,
  3 members, under the new isolation.
- Isolation knob proven non-vacuous at the connection level:
  `session_scope(isolation="REPEATABLE READ")` → `SHOW
  transaction_isolation` = `repeatable read`; default scope → `read
  committed`.
- Deterministic race test
  (`test_api.py::test_room_detail_reads_under_repeatable_read`): inside
  a scope, statement 1 (member count) → concurrent session commits a
  member add + last_seq bump → statement 2 in the same scope.
  READ COMMITTED observes the commit `(1, 2)` (the lag the ADR fixes
  is real); REPEATABLE READ holds the snapshot `(1, 1)`. The two
  outcomes in one test prove the pin is load-bearing, not cosmetic.

**Verification**
- [x] 48/48 across test_api.py + test_gpu_t72.py + test_openapi_contract.py
- [x] ruff + mypy clean (111 src files)
- [x] Live get_room under REPEATABLE READ (real API)
- [x] Deterministic RC-vs-RR race test (asserts (1,2) vs (1,1))

**Note on combined-suite flakes**
The long `integration -k "room or social or forum"` run showed a
moving-failure set (scheduler/forum-dispatch tests) that pass in
isolation and on a clean stash; they exercise DBOS dispatch shared
state, not `get_room`. Not a regression of this change.
