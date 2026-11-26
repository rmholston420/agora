# SOC-7 — proposals and ballots API (lifecycle + opening/voting/closure)

**Status:** COMPLETE (gate recorded below; merged to main)
**Branch:** `task/SOC-7-proposals-ballots`
**Depends on:** SOC-1 (`a907712`), SOC-2 (`20d3853`), SOC-3 (`dda965f`),
SOC-4 (`d946ef5`), SOC-5 (`551a98c`), SOC-6 (`e403449`)
**Gate:** self-verify (dev-DB integration + unit; **no :8090**, one additive
migration `soc7a`)
**Spec:** SOC 1.0 §10.1 (proposal lifecycle), §10.2 (opening/voting/
electorate/operator cancel), §10.3 (closure, exact-integer math), ADR-0061 §8
row; base §7.1/§7.2 (one logical effect, stable keys, idempotent replay)

## Context

SOC-1 (`soc1`) created the proposal/ballot tables; SOC-5 froze the
run-membership electorate snapshot (`run_members.forum_participation`). SOC-7
adds the **service layer** for both §10 state machines: the proposal
lifecycle (`DRAFT → DISCUSSION → BALLOT_OPEN → RECOMMENDED | REJECTED |
EXPIRED`, `WITHDRAWN` before an open ballot, revision to a new DRAFT version
from a terminal outcome) and the ballot lifecycle (operator open with a
version-pinned fixed electorate, CAS-protected vote cast/change/withdraw,
deadline closure with exact-integer fractions from `core/ballots.py`,
operator cancel). Every domain change flows through
`MutationService.execute` as one logical effect with a stable §7.2 key.
Closure NEVER calls a model and NEVER launches research.

## Scope (in)

1. **`services/proposals_ballots.py` (NEW, ~1330 lines):**
   `ProposalBallotService` — `create_proposal` / `submit_proposal` /
   `revise_proposal` / `withdraw_proposal` / `open_ballot` / `cast_ballot` /
   `withdraw_ballot_vote` / `cancel_ballot` / `close_ballot` + reads
   (`get_ballot_state`, `get_proposal`).
   - **Uniform returned failure surface.** `_run_effect` wraps
     `MutationService.execute` (which re-raises apply-closure denials after
     rollback) and returns the `DomainError`; pre-transaction checks
     (payload/rationale/choice bounds) RETURN the denial directly. Only the
     `mode_not_enabled` circuit breaker RAISES (fire before any DB lookup,
     before any session is opened). Matches the `forum_sessions.py` house
     pattern: callers see `X | DomainError`, never an exception.
   - **Mode gate** (`AGORA_SOC_FORUM_ENABLED`, default off): all nine effects
     are fail-closed until SOC-G2.
   - **Electorate fixed at opening** (§10.2): eligible ENABLED room members
     with the `vote` flag, version-pinned in `ballot_electorate`. A disabled
     member prevents NEW votes immediately (`_electorate_eligible` re-checks
     `agents.enabled` under the lock) while existing votes remain history.
     `forum_participation.permissions` is stored as a **list** of enabled
     flag strings; `_permission_flags` converts to the `dict[str, bool]`
     shape `forum_action_allowed`/`role_allows` consume (explicit False for
     missing flags so a reduced list can't leak defaults).
   - **CAS discipline:** vote cast/change/withdraw carry
     `expected_vote_revision`; proposal revise/withdraw carry
     `expected_version`; both are checked first under the lock (stale CAS →
     `version_conflict` before any other state denial).
   - **Replay fidelity** (§7.2): `close_ballot`/`cast_ballot` re-read the
     committed row when `result.replayed` (the apply closure did not re-run,
     so the in-memory holders are empty) and reconstruct the ORIGINAL result
     — the receipt's stored payload, not a fresh computation.
   - **Attention seam (SOC-5):** committed `proposal.created` /
     `ballot.closed` emit `forum.attention.derive` outbox intents (passive,
     deduped by source-event seq) — zero model calls.
2. **`core/social.py` (MODIFIED):** `ProposalState` / `BallotState` /
   `BallotOutcome` `.value` strings → lowercase (canonical wire form, matching
   the SOC-1 `ck_proposal_state` / `ck_ballot_state` / `ck_ballot_outcome`
   check constraints). Core validators use enum **member identity**
   (`state is ProposalState.DRAFT`), so they are casing-independent — the
   flip is behavior-preserving for the pure layer. `BallotChoice` was already
   lowercase.
3. **`db/models.py` (MODIFIED) + `migrations/versions/soc7a_...` (NEW):**
   `ballots.state VARCHAR(8) → VARCHAR(16)`. Real schema bug: the SOC-1 DDL
   allowed `'cancelled'` in `ck_ballot_state` (9 chars) but the column could
   not hold it — an operator cancel would crash at commit. Additive widening;
   `revisions` `soc6s: soc7a`, down_revision `soc7a: soc6s` is a no-op
   (dev schema is disposable — `soc1` downgrade `drop_all` CASCADEs).
4. **`tests/integration/test_proposals_ballots_soc7.py` (NEW, 15 tests,
   ~945 lines):** mode gate (off writes nothing), create-payload denials,
   DRAFT→DISCUSSION submit, revision from REJECTED (new version, history
   intact), open-ballot electorate pinning + infeasible-quorum denial,
   vote cast/change/withdraw CAS protocol (revision history rows, short
   rationale, non-electorate denial, disabled-member denial), vote window
   under lock, closure exact-integer math (RECOMMENDED / EXPIRED / REJECTED
   at the exact 2/3-of-decisive boundary) + early-closure denial + replay
   fidelity, operator cancel (proposal → DISCUSSION, votes remain history,
   new ballot re-openable, replay no-double-write), §7.2 idempotent vote
   replay, typed events + attention intents.
5. **`tests/integration/test_schema.py` (MODIFIED):** head assertion
   `soc1 → soc7a`.

## Scope (out)

- §10.4 operator **override** of a closure/quorum denial — SOC-8's §11
  mechanism (research authorization + launch bridge) owns it.
- Execution state beyond `NONE` — derived from
  `research_authorizations` in SOC-8; this service never writes execution
  authority.
- The 27-route social API surface (`/forums`, `/proposals`, `/ballots`,
  `/research-launches`) — SOC-10.
- Consumer cutover of budget accounting — SOC-9.

## Conventions locked (learned during the slice)

- `MutationService.execute` re-raises apply-closure `DomainError`s after
  rollback; ONLY step-4 epoch/phase rejections are returned. Services must
  normalize via a `_run_effect` wrapper (catch + return) to expose a uniform
  returned surface.
- The `mode_not_enabled` gate is the one exception: it RAISES, fires before
  any DB lookup, and is asserted with `pytest.raises` in the tests (a
  fail-closed breaker, not a domain denial).
- `forum_participation.permissions` stores a **list** of enabled flag
  strings; the pure core expects `dict[str, bool] | None`. Every service
  call site converts via `_permission_flags` (explicit False for absent
  flags).
- Enum `.value` casing is the canonical wire form: lowercase, matching the
  DB check constraints. Pure-layer validators must stay member-identity
  based.
- Idempotent re-close / re-cancel of a terminal ballot is a §7.2 **replay**
  (same stable key + input → original result, no double write), NOT a state
  denial — the apply closure only sees the non-open state on a *fresh*
  effect key, which never happens for one-shot terminal ballots.
- §14.2 composition (3-6 members) is enforced at room creation — an
  infeasible electorate is produced by a DISABLED member, never by a
  2-member room (which is 422 at creation).

## Gate

- 15/15 SOC-7 integration (dev DB podman :5435, **0 model calls**).
- Full canonical **2269 passed / 18 deselected** (baseline 2254 + 15
  `test_proposals_ballots_soc7.py`; schema suite re-pointed at `soc7a`).
- ruff check + format clean; **mypy 103 files clean**.
- Migration `soc7a` applied to dev DB (`ballots.state VARCHAR(16)`, head
  `soc7a`).

## ADR

See `docs/adr/0061-soc-02-amendment-package.md` §8 (SOC-7 row — authority
for both §10 state machines + the `soc7a` ballot-state widening).
