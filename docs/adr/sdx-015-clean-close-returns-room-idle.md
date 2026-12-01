# ADR-SDX-015 — A clean forum-session close returns the room to `idle`

**Status:** Accepted (D5 fix, 2026-12-01)
**Supersedes:** nothing (closes the D5 observation in `T-SDX-50-soak-report.md`)

## Context

The T-SDX-50 live soak closed via the canonical `close_session` and left the
room `rooms.status = running` with **no active run** (`active_run_id = NULL`)
— the status-lag documented as D5 in the soak report.

`close_session.apply` delegates to `ForumSessionService._commit_close`, which
finalizes the run (`state=completed`, `phase=DONE`) and clears
`room.active_run_id` / sets `room.last_session_run_id` — but never touches
`room.status`. The sibling paths all handle it explicitly:

- `commit_failure` (SOC 3.3): `running/stepping → paused` + a persistent
  `failure` renewal hold (no restart loop).
- `apply_forum_stop` (SOC 3.3): `paused` + `operator_stop` hold.
- `apply_archive` (SOC 3.3): `paused` + `archived` hold.

Only the clean-close path had the gap.

## Decision

In `close_session.apply`, after `_commit_close`, if the room status is
`running` or `stepping` set it to **`idle`** (the column default, `RoomStatus.idle`).

Rationale:

1. **`idle` is the room's default state** (`models.py:399`) and the state a
   room has before any session. A clean close ends the session and holds
   *nothing* — unlike stop/archive/failure, it sets no `renewal_hold_reason`,
   no `archived_at`, and no pause — so the room returns exactly to where a
   fresh `create_session` expects to find it.
2. **Behavioral, not cosmetic.** `open_forum.py:run_pass` selects rooms by
   `Room.status == RoomStatus.running` (it then guards on
   `active_run_id is not None`, which bounds the damage to wasted scans and a
   misleading `OpenForumReport.rooms` count), and `forum_room_summary`
   surfaces the raw `base_status` to the operator UI — a closed room
   reporting `running` is a wrong state to a non-technical user.
3. **Renewal and resume are unaffected.** `create_session` gates on a
   nonterminal session, not on room status; `apply_forum_resume` sets
   `running` explicitly; `can_renew` reads the hold + last-session terminality.
   `sync_pause_state` was already called with `paused=False` before
   `active_run_id` is cleared (it must stay that way — after the clear it is
   a no-op).

## Alternatives considered

- **`paused`** — rejected: `paused` is semantically "held" and is the state
  the stop/archive/failure paths choose *because they set a persistent hold*.
  A clean close sets no hold; `paused` would imply the operator must resume.
- **`completed`** — rejected: `RoomStatus.completed` is used for terminal
  non-reusable room states (the base research lifecycle), not for a
  reopenable forum room between sessions.

## Verification

- Regression: `test_forum_soc3.py::test_bounded_session_create_and_close_deterministic`
  now asserts `room_row.status.value == "idle"` after a deterministic close
  (was previously unasserted — the test passed with `running`).
- Adjacent suites re-run green: forum soc3 (16) + soc66 (D4 regression) +
  controls/kills/faults/soc5 (13).
