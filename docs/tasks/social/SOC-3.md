# SOC-3 — bounded FORUM sessions + controls (ADR-0039 retirement, Option A)

**Status:** COMPLETE (gate recorded below; merged to main)
**Branch:** `task/SOC-3-sessions-controls`
**Depends on:** SOC-1 (pure policies, `a907712`), SOC-2 (migration `soc1`, `20d3853`)
**Gate:** self-verify (no :8090 — the session lifecycle is entirely system-side)
**Spec:** SOC 1.0 §3.1–3.3; ADR-0061 D8 (Option A) + amendment map rows §6.2–6.5, §14, §15, §18

## Context

ADR-0039 (P9.4) shipped `RoomMode.open_forum` + an **unbounded** `OPEN_FORUM`
run phase (no phase chain, no deadline, 60s cadence wake-producer,
operator-stop only). ADR-0061 D8 (operator-approved at SOC-G0, 2026-11-25)
chose **Option A**: retire the `OPEN_FORUM` phase + cadence-producer; forum
runs execute as SOC 3.1–3.3 **bounded** sessions
(`FORUM → FORUM_CLOSING → DONE`, `runs.kind=forum_session`). Data-safe: no
*active* `OPEN_FORUM` run exists (dev DB: 15 **failed** rows only — terminal,
left in place for history).

The base spec row 142 (set at G0) requires `open_forum` to return
`mode_not_enabled` **until SOC-G2**. So this slice retires the ADR-0039 path
(gate the mode) AND implements the bounded-session machinery + §3.3 controls,
which are ready to enable at SOC-G2 but stay mode-gated now.

A "session" is a `Run(kind=forum_session)` row (no separate session table).
Closure summary = `ForumSessionSummary` (unique per run). `FORUM_CLOSING` is
system-only: it MUST NOT dispatch models, so the whole lifecycle is verifiable
on the dev DB without :8090.

## Scope (in)

1. **ADR-0039 retirement (Option A):**
   - `open_forum` room creation → `mode_not_enabled` (Deferred until SOC-G2).
   - Retire the `runtime/open_forum.py` cadence producer from the worker loop
     (no-op; the module is retained for the SOC-5 §7 demand-driven
     repurpose). The `scheduled` wake reason stays defined but has no
     open-forum producer until SOC-5.
   - The `OPEN_FORUM` run-start branch in `api/rooms.py` is **retained but
     data-compat only** (the mode gate above makes it unreachable in
     production): it still creates a `Phase.OPEN_FORUM` run with
     `kind=research_protocol`, so legacy/fixture rooms never hit the bounded
     session machinery. `Phase.OPEN_FORUM` enum + policy surface are RETAINED
     (data-compat with the 15 existing failed rows).

2. **`services/forum_sessions.py` (NEW):** `ForumSessionService(session_factory)`.
   - `create_session(room_id)`: freeze members (1–32, no mandatory roles) +
     current charter/policy versions + `default_policy()` snapshot; create
     `Run(kind=forum_session, phase=FORUM, config_snapshot=...,
     forum_policy_snapshot=...)`; room → `running`, `active_run_id`,
     `last_session_run_id`. Fails if a nonterminal session already exists.
   - `close_session(run_id, reason)`: `FORUM → FORUM_CLOSING` (system-only,
     **no model dispatch**) → build a deterministic `ForumSessionSummary` from
     committed records (post/thread counts, usage, reason) → `Run.state=
     completed`, `phase=DONE`, `ended_at`. Idempotent if already terminal.
   - `can_renew(room_id)`: wraps core `session_can_renew` (hold blocks,
     `auto_renew` must be on, prior session terminal).

3. **`services/forum_controls.py` (NEW):** §3.3 semantics (pure-ish,
   DB-bound): `stop` (close session + `renewal_hold_reason=operator_stop`),
   `archive` (fence + `archived_at` + renewal hold), `failure` (persistent
   hold, no restart loop). A renewal hold is NOT cleared by timer ticks.

4. **Tests:** unit (closure-reason + summary-payload pure helpers) +
   integration (dev DB 127.0.0.1:5435, service-level, fake model — no :8090).

## Scope (out)

- Forum **agent actions + events** (SOC-4), **attention/scheduler** (SOC-5),
  budget scopes (SOC-6), proposals/ballots (SOC-7), research bridge (SOC-8),
  accounting cutover (SOC-9), **API/UI routes** (SOC-10). The mode stays
  `mode_not_enabled` until SOC-G2.

## Acceptance

- `open_forum` room creation returns `mode_not_enabled` (deferred, spec row 142).
- Cadence producer no longer runs in the worker (no `scheduled` wakes created).
- A FORUM session can be created (frozen members + policy snapshot,
  `kind=forum_session`, `phase=FORUM`) and closed deterministically
  (`FORUM_CLOSING` → `ForumSessionSummary` → `completed`/`DONE`, **0 model
  calls**).
- §3.3 stop/archive/failure set the correct `renewal_hold_reason`; a hold is
  not cleared by a timer tick; `can_renew` reflects core `session_can_renew`.
- `research`/`debate` lifecycle UNCHANGED (full suite green, no regressions).

## GATE

- **ruff:** `uv run ruff check backend/` → All checks passed (178 files);
  `ruff format --check` → 178 files already formatted.
- **mypy (canonical, backend/):** `uv run mypy src/agora` → Success: no issues
  in 99 source files.
- **Full canonical suite (dev DB 127.0.0.1:5435, `soc1`):** `uv run pytest
  tests/` → **2120 passed / 18 deselected** (baseline 2105 + 12 SOC-3
  integration + 5 SOC-3 unit − 2 retired P9.4). No regressions.
- **SOC-3 integration** (`tests/integration/test_forum_soc3.py`, replaces the
  retired `test_open_forum_p94.py`): 12/12 — mode gate (422), retired run-start
  data-compat, create_session (kind/phase/snapshot/deadlines/room
  stamping/event), idempotent create replay, **deterministic close (0 model
  calls, summary byte-stable)**, stop/hold + archive fence, resume clears
  hold, archive/unarchive round-trip, archive/unarchive rejected for
  research rooms, cadence producer retired from the worker.
- **SOC-3 unit** (`tests/unit/test_social_core.py` +5): `forum_summary_payload`
  deterministic/stable-order/phase-path, all closure reasons accepted, unknown
  reason rejected; `forum_control_status` derives stopped/archived and passes
  ordinary states through; `forum_mode_enabled` pure.
- **Semantic resolution (start_run):** the legacy `OPEN_FORUM` run-start
  branch is retained data-compat (mode-gated → unreachable in production) and
  stays `kind=research_protocol`. Bounded sessions are created exclusively via
  `ForumSessionService.create_session` (`kind=forum_session`, `phase=FORUM`),
  which is the primitive the §3.3 controls + `close_session` operate on. This
  keeps the ADR-0061 kind↔phase cross-field constraint intact (a
  `kind=research_protocol` OPEN_FORUM run is never fed to `_commit_close`,
  whose guard only accepts FORUM/FORUM_CLOSING).
- **Test helper fix:** `test_contracts.py::_fill` gained `datetime` support so
  the new `ForumRoomArchivedPayload.archived_at` builds a valid payload (the
  extra-forbid contract test is otherwise parameterized over every catalog
  model).

Verdict: **PASS** — ADR-0039 retired (Option A), bounded FORUM session
lifecycle + §3.3 controls verified on the dev DB without :8090. Mode stays
`mode_not_enabled` until SOC-G2 (machinery behind `AGORA_SOC_FORUM_ENABLED`,
default off).
