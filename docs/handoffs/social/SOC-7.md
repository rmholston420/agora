# SOC-7 handoff — proposals and ballots API

**Slice:** SOC-7 (SOC 1.0 §10.1/§10.2/§10.3) — proposal lifecycle + ballot
opening/voting/closure. **Merged to main** from
`task/SOC-7-proposals-ballots`; gate 2269/18, ruff clean, mypy 103 files,
migration `soc7a` applied to dev DB.

## What exists now (production code)

- `services/proposals_ballots.py` — `ProposalBallotService` (the §10.1/10.2/
  10.3 state machines). Public effects: `create_proposal` /
  `submit_proposal` / `revise_proposal` / `withdraw_proposal` /
  `open_ballot` / `cast_ballot` / `withdraw_ballot_vote` / `cancel_ballot` /
  `close_ballot`; reads `get_ballot_state` / `get_proposal`.
  - Every effect = one `MutationRequest` through `MutationService.execute`
    with a stable §7.2 key (`proposal:create:{run}:{agent}:{sha}`,
    `ballot:open:{proposal}:{version}`, `ballot:cast:{ballot}:{agent}`,
    `ballot:close:{ballot}`, `ballot:cancel:{ballot}`, …).
  - `_run_effect(req)` — the normalization seam: `execute` re-raises
    apply-closure `DomainError`s after rollback; `_run_effect` catches and
    RETURNS them. Pre-transaction bound checks (payload validation, rationale
    length, choice validity) RETURN the denial inline. Only
    `mode_not_enabled` RAISES (fail-closed breaker, before any DB lookup).
    Callers see `X | DomainError` — never an exception.
  - `_permission_flags(list[str] | None) -> dict[str, bool] | None` — the
    ONE conversion between the stored shape (list of enabled flags) and the
    pure-core shape. Used by `_agent_allowed` AND the `open_ballot`
    electorate scan (both sites — forgetting one was a live bug in this
    slice).
  - Electorate: version-pinned at `open_ballot` (`ballot_electorate` rows);
    `_electorate_eligible` re-checks `agents.enabled` under the ballot lock
    (disabling blocks NEW votes only; existing votes remain history).
  - Replay fidelity: on `result.replayed`, `close_ballot` re-reads
    `ballot.closure_counts` and `cast_ballot` returns the receipt's stored
    result — the holders are empty on replay (apply did not re-run).
  - Attention: `proposal.created` / `ballot.closed` emit
    `forum.attention.derive` outbox intents via
    `emit_attention_intent(session, room_id=, event_seq=room.last_seq+1,
    reason=, passive_only=True)`.
- `core/social.py` — `ProposalState` / `BallotState` / `BallotOutcome`
  `.value`s are **lowercase** (wire form == DB check-constraint literals).
  All pure validators are member-identity based (`is`), casing-independent.
- `db/models.py` — `Ballot.state` is `String(16)` (was `String(8)`;
  `'cancelled'` is 9 chars — the SOC-1 DDL had a latent overflow).
- `migrations/versions/soc7a_t9_ballot_state_width.py` — the additive
  widening; head `soc7a` (down_revision `soc6s`, whose own downgrade is a
  no-op).

## Conventions a SOC-8/9/10 author MUST inherit

1. **Uniform returned surface.** A new service effect must wrap
   `MutationService.execute` in its own `_run_effect` (copy the pattern) —
   `execute` will happily re-raise an apply-closure denial through your API
   otherwise.
2. **The mode gate raises.** `mode_not_enabled` fires before any DB lookup
   and is the ONLY raise in the service surface; assert it with
   `pytest.raises(DomainError)` in tests, everything else with the
   `_error(await …)` returned-assertion helper.
3. **List→dict permission conversion at every site.** Raw
   `forum_participation` lists must not reach `forum_action_allowed` /
   `role_allows` — convert with the service's `_permission_flags`
   (explicit `False` for absent flags).
4. **One-shot terminal effects (close/cancel) never get a second effect
   key.** A retry of the same operator action is a §7.2 replay (original
   result), not a state-machine denial. Don't design tests or API routes
   around "re-close is denied" — the receipt short-circuits first.
5. **CAS before state.** `expected_vote_revision` / `expected_version` are
   checked FIRST under the lock; a stale CAS yields `version_conflict` even
   when the state would deny anyway (stable, testable ordering).
6. **Enum wire form is lowercase.** If you add a state/outcome value, add
   it to the DB check constraint in the SAME change and keep pure validators
   member-identity based.

## Known deferred items (NOT bugs)

- §10.4 override (operator forces closure / bypasses quorum) → SOC-8 §11.
- `_execution_state` always returns `NONE` in SOC-7 (no
  `research_authorizations` yet) — SOC-8 derives it.
- `uq_resource_budget_scope` plain-UNIQUE defect (SOC-6) still deferred.

## Quick re-verification

```
cd backend
AGORA_DATABASE_URL=postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora \
  uv run pytest tests/integration/test_proposals_ballots_soc7.py -q   # 15/15
uv run pytest -q    # 2269 passed / 18 deselected (needs dev DB free of a worker)
uv run ruff check . && uv run mypy src/agora
```
