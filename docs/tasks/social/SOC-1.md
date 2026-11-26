# SOC-1 — Core pure policies: `social.py` + `ballots.py`

**Gate:** SOC-G0 passed (ADR-0061 accepted, Option A — `6ee2bd8`).
**Branch:** `task/SOC-1-core-pure-policies`. One packet, one diff.
**Scope:** pure modules only — no DB, no I/O, no clock, no actor identity.
Everything here is a pure function/data, unit-testable with fakes.

## In-scope (SOC 1.7 module map: `core/social.py`, `core/ballots.py`)

1. **`core/social.py`** — enums + policy constants + pure validators:
   - `RunKind` (`research_protocol` / `forum_session`), `ForumPhase`
     (`FORUM` / `FORUM_CLOSING` / `DONE`) — Option A: ADR-0039's `OPEN_FORUM`
     is NOT a forum phase (retired).
   - Proposal lifecycle states (§10.1) + pure transition guard; execution
     states derived from authorization/launch records (§10.1, no duplicated
     mutable authority).
   - Ballot choices (`approve`/`reject`/`abstain`), outcomes
     (`RECOMMENDED`/`REJECTED`/`EXPIRED`), `BallotState`.
   - Post kinds (agent: `comment`/`question`/`evidence_request`; server:
     `operator_note`/`research_result`), intent enum (§4.2), reactions
     (§2.1 SOC-R02), subscription targets.
   - Participation roles: `participant` granular flags (post, react,
     subscribe, propose, vote, browse, use_library, use_web) with the §4.2
     defaults (all enabled except `use_web`); `observer` = no scheduling.
   - `FORUM_POLICY_DEFAULTS` — the full §4.1 table (31 fields, exact values;
     `ballot_approval_fraction` stored as integer numerator/denominator).
   - Field limit tables for the 14 forum actions (§6.1) + proposal payload
     (§6.1) + pure payload validators (bounds, XOR, tag/mention caps).
   - Pure action-eligibility guard: social actions ONLY in
     `forum_session`/`FORUM`; denied in every research phase (incl.
     CROSS_EXAM) and in `FORUM_CLOSING`/`DONE` (system-only, no dispatch);
     machine-readable denial codes, no record contents leaked.
   - Pure session-control eligibility (§3.3): pause/resume/step/stop/archive
     rules vs room status + session terminality (incl. `no_active_session`).
2. **`core/ballots.py`** — pure quorum/closure rules (§10.2/§10.3):
   - `evaluate_closure`: participation/decisive counts, quorum check,
     **exact integer** threshold math (`approve * denominator >= decisive *
     numerator`), outcome RECOMMENDED/REJECTED/EXPIRED, immutable closure
     payload (counts, electorate size, fraction, time, outcome).
   - Opening validation: `min_participation <= eligible electorate` (reject
     infeasible quorum); window check `opens_at <= t < closes_at`.
   - Vote rules: rationale 10–2000 chars, expected-revision protocol,
     withdrawal history semantics (active flag), unique current vote per
     ballot/agent.

## Out-of-scope

Migrations, services, API, UI, scheduler, attention, budgets, events,
research-bridge. (SOC-2 onward.)

## Acceptance

- `core/social.py` and `core/ballots.py` import nothing from
  `db`/`services`/`api`/`runtime` (core stays I/O-free; may import
  `core.actions` for the shared batch constants).
- Unit tests: ballot closure exact-integer edges (2/3 boundary both sides,
  zero decisive, quorum-met-but-threshold-unmet, abstain-only), infeasible
  quorum rejection, window boundary (inclusive start, exclusive end),
  proposal state machine (open ballot blocks edits/withdrawal; WITHDRAWN
  only pre-ballot; revision from terminal without pending authorization),
  action-eligibility matrix (research phases × social actions = denied;
  FORUM_CLOSING dispatches nothing), role-flag defaults, payload validator
  bounds (XOR, tags ≤6, mentions ≤3, rationale bounds, fraction as int
  pair).
- `make check` green (unit + ruff + mypy per AGENTS.md); no live inference;
  no :8090.

## Gate — CLOSED (PASS)

- 36/36 unit tests pass (`tests/unit/test_social_core.py`).
- Full canonical suite: 2103 passed / 18 deselected (baseline 2065 + 38 new,
  zero regressions).
- ruff check + ruff format + mypy clean on both modules.
- No DB, no :8090, no I/O: `social.py` + `ballots.py` import only stdlib +
  `core.actions`/`core.policy`.
- Handoff: `docs/handoffs/social/SOC-1.md`.
