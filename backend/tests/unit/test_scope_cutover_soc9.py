"""SOC-9 (9c) unit acceptance: the reserve/settle consumers cutover
(ADR-0061 D3).

The seam (run_model_step / execute_tool) branches on ``run.kind``: a
forum_session run routes to the hierarchical ScopeLedger via
``social_scope_lease``, a research_protocol run returns ``None`` (the flat
path is byte-identical). These tests exercise the routing helper and the
non-additive report — the two new pure pieces — without :8090 or a DB.
"""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

from agora.core.budget_scopes import (
    SCOPE_AGENT_SOCIAL,
    SCOPE_GLOBAL_SOCIAL,
    SCOPE_ROOM_SOCIAL,
    SCOPE_SESSION,
    SCOPE_TOKENS,
)
from agora.core.social import default_policy
from agora.services.budgets import ScopeLease, scope_report, social_scope_lease, tool_call_scope_refs

NOW = datetime(2026, 11, 26, 10, 0, tzinfo=UTC)


def _run(**overrides) -> SimpleNamespace:
    policy = default_policy()
    budget = {"max_tokens": 50_000, "max_activations": 12, "max_tool_calls": 3}
    base = dict(
        id="00000000-0000-7000-8000-000000000001",
        kind="forum_session",
        forum_policy_snapshot={"policy": dict(policy)},
        config_snapshot={"budget": dict(budget)},
    )
    base.update(overrides)
    return SimpleNamespace(**base)


# --- D1: the seam routes on run.kind ------------------------------------------


def test_forum_run_gets_the_four_scope_lease() -> None:
    lease = social_scope_lease(_run(), room_id="room-1", agent_id="agent-1", now=NOW)
    assert lease is not None
    types = [ref.scope_type for ref in lease.scope_refs]
    assert types == [SCOPE_GLOBAL_SOCIAL, SCOPE_ROOM_SOCIAL, SCOPE_AGENT_SOCIAL, SCOPE_SESSION] or set(
        types
    ) == {SCOPE_GLOBAL_SOCIAL, SCOPE_ROOM_SOCIAL, SCOPE_AGENT_SOCIAL, SCOPE_SESSION}
    # Canonical order: the global-social scope (widest) is not necessarily first
    # (order is by canonical key), but the agent scope IS present.
    assert SCOPE_AGENT_SOCIAL in types


def test_forum_run_without_agent_omits_the_agent_scope() -> None:
    lease = social_scope_lease(_run(), room_id="room-1", agent_id=None, now=NOW)
    assert lease is not None
    types = [ref.scope_type for ref in lease.scope_refs]
    assert SCOPE_AGENT_SOCIAL not in types
    assert set(types) == {SCOPE_GLOBAL_SOCIAL, SCOPE_ROOM_SOCIAL, SCOPE_SESSION}


def test_research_run_returns_none() -> None:
    lease = social_scope_lease(
        _run(kind="research_protocol", forum_policy_snapshot=None, config_snapshot={}),
        room_id="room-1",
        agent_id="agent-1",
        now=NOW,
    )
    assert lease is None


def test_lease_ceilings_come_from_the_frozen_snapshot() -> None:
    policy = default_policy()
    policy["global_social_tokens_per_utc_day"] = 999
    run = _run(forum_policy_snapshot={"policy": dict(policy)}, config_snapshot={"budget": {"max_tokens": 77}})
    lease = social_scope_lease(run, room_id="room-1", agent_id="agent-1", now=NOW)
    assert lease is not None
    from agora.core.budget_scopes import canonical_scope_key

    gkey = canonical_scope_key(next(r for r in lease.scope_refs if r.scope_type == SCOPE_GLOBAL_SOCIAL))
    skey = canonical_scope_key(next(r for r in lease.scope_refs if r.scope_type == SCOPE_SESSION))
    assert lease.ceilings[gkey] == {SCOPE_TOKENS: 999}
    assert lease.ceilings[skey][SCOPE_TOKENS] == 77


def test_missing_snapshot_falls_back_to_default_policy() -> None:
    lease = social_scope_lease(
        _run(forum_policy_snapshot=None, config_snapshot={}),
        room_id="room-1",
        agent_id="agent-1",
        now=NOW,
    )
    assert lease is not None
    from agora.core.budget_scopes import canonical_scope_key

    gkey = canonical_scope_key(next(r for r in lease.scope_refs if r.scope_type == SCOPE_GLOBAL_SOCIAL))
    assert lease.ceilings[gkey] == {SCOPE_TOKENS: default_policy()["global_social_tokens_per_utc_day"]}


# --- D3: the tool path charges agent-social + session only --------------------


def test_tool_call_scopes_are_agent_and_session() -> None:
    lease = social_scope_lease(_run(), room_id="room-1", agent_id="agent-1", now=NOW)
    assert lease is not None
    types = [ref.scope_type for ref in tool_call_scope_refs(lease)]
    assert set(types) == {SCOPE_AGENT_SOCIAL, SCOPE_SESSION}


def test_tool_call_scopes_without_agent_is_session_only() -> None:
    lease = social_scope_lease(_run(), room_id="room-1", agent_id=None, now=NOW)
    assert lease is not None
    types = [ref.scope_type for ref in tool_call_scope_refs(lease)]
    assert types == [SCOPE_SESSION]


def test_lease_is_frozen_and_immutable() -> None:
    lease = ScopeLease(run_id="r", scope_refs=(), ceilings={})
    try:
        lease.run_id = "other"  # type: ignore[misc]
        raise AssertionError("expected FrozenInstanceError")
    except AttributeError:
        pass  # frozen dataclass raises FrozenInstanceError (subclass of AttributeError)


# --- D4: the non-additive report ----------------------------------------------


def _scope_row(spent: dict, reserved: dict) -> SimpleNamespace:
    return SimpleNamespace(spent=spent, reserved=reserved)


def test_report_reads_one_scope_row_directly() -> None:
    # The report's scope is ONE row (e.g. the room_social row). Two operations
    # each landed once on it: op1 charged 100 tokens, op2 charged 50 — the row
    # therefore holds spent {tokens: 150}. The report returns that row's own
    # projection: 150 (NOT 4 x 150 from summing the nested scopes that share
    # the same operation, and NOT 100 from just the max single op).
    row = _scope_row({SCOPE_TOKENS: 150.0}, {})
    report = scope_report(row)
    assert report[SCOPE_TOKENS]["spent"] == 150.0
    assert report[SCOPE_TOKENS]["reserved"] == 0.0
    assert report[SCOPE_TOKENS]["uncertain"] == 0.0


def test_report_reserved_tracks_in_flight_not_settled() -> None:
    # op1 settled 100 (in spent), op2 reserved 40 (in reserved, not yet spent).
    row = _scope_row({SCOPE_TOKENS: 100.0}, {SCOPE_TOKENS: 40.0})
    report = scope_report(row)
    assert report[SCOPE_TOKENS]["spent"] == 100.0
    assert report[SCOPE_TOKENS]["reserved"] == 40.0


def test_report_empty_row_is_empty() -> None:
    assert scope_report(_scope_row({}, {})) == {}


def test_report_folds_in_uncertain_total() -> None:
    # Uncertainty lives per-operation on the reservation, not the scope row;
    # the caller derives it (scope_uncertain_total) and folds it in here.
    row = _scope_row({SCOPE_TOKENS: 150.0}, {})
    report = scope_report(row, uncertain=50.0)
    assert report[SCOPE_TOKENS]["uncertain"] == 50.0


def test_report_ignores_non_numeric_and_bool_values() -> None:
    row = _scope_row({SCOPE_TOKENS: "bad", "x": True, "y": 5.0}, {})
    report = scope_report(row)
    # The resource is registered on first sight (stable report shape) but a
    # malformed value is skipped, so its projection stays 0.0.
    assert report[SCOPE_TOKENS]["spent"] == 0.0  # non-numeric skipped
    assert report["x"]["spent"] == 0.0  # bool skipped
    assert report["y"]["spent"] == 5.0
