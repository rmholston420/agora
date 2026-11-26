# SOC-1 Handoff — core pure policies (`social.py` + `ballots.py`)

**Commit:** (branch `task/SOC-1-core-pure-policies`, merged to `main`).
**Gate:** SOC-G0 (ADR-0061 Accepted, Option A).
**Files:** `backend/src/agora/core/social.py`, `backend/src/agora/core/ballots.py`,
`backend/tests/unit/test_social_core.py`.

## What exists now (SOC-1 surface)

`core/social.py` (pure — no DB, no clock, no I/O; core/ rule):
- `RunKind` (`RESEARCH_PROTOCOL` / `FORUM_SESSION`), `ForumPhase`
  (`FORUM`/`FORUM_CLOSING`/`DONE`), `ForumRole` (PARTICIPANT/OBSERVER),
  `PermissionFlag` (8), `ProposalState`, `BallotState`, `ExecutionState`,
  `DenialCode`.
- `default_policy()` — §4.1 defaults as an exact dict (2/3 as integer pair).
- `FORUM_ACTIONS` (10, §4.2), `SHARED_WITH_RESEARCH` (4),
  `FORUM_ONLY_ACTIONS` (6).
- `forum_action_allowed(action, kind, phase, role, permissions) -> (bool,
  DenialCode|None)` — single eligibility seam: shared families defer to
  `policy.action_allowed` (ADR-0061 row 8); FORUM-only actions denied in
  every research phase; FORUM_CLOSING/DONE dispatch nothing (Option A).
- `proposal_can_revise/can_edit/can_withdraw/submit_ok` (§10.1).
- `control_eligibility` (§3.3), `session_can_renew` (demand-driven only).
- `validate_publish_post` / `validate_proposal_payload` (§6.1, XOR + bounds).

`core/ballots.py` (pure): `BallotPolicy`, `BallotTally`, `ClosureResult`
(frozen, exact 6-field payload), `evaluate_closure` — exact integer math,
precedence participation→decisive→ratio→quorum; `opening_feasible`;
`window_accepts` (start-inclusive/end-exclusive); `vote_rationale_ok`;
`vote_choice_valid`; `vote_change_conflict` (expected-revision);
`withdrawal_allowed`.

## Invariants pinned
SOC-1 exact-integers · SOC-2 single eligibility seam · SOC-3 no silent
success (DenialCode on every refusal) · SOC-4 no time in pure layer ·
SOC-5 no I/O in core.

## Tests
`test_social_core.py` — 36 tests, no DB/:8090/fixture. Full canonical
suite 2103 passed / 18 deselected; ruff + format + mypy clean on both
modules.

## Open questions / next (SOC-2+)
- SOC-2 migration `soc1` (24 new tables, Map B) — additive only;
  `p98fix` head.
- `OPEN_FORUM` enum member + permissions row retirement (Option A) is
  migration-adjacent code, NOT part of this pure layer.
- SOC-7 services wrap these pure fns on locked rows; they must not
  re-derive policy.
