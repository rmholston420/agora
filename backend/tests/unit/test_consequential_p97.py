"""P9.7 / ADR-0042 acceptance 1: the pure consequential core.

* ``args_fingerprint`` is CANONICAL — key order and JSON whitespace are
  insensitive (the same logical args fingerprint identically), while any
  difference in the argument VALUES produces a distinct fingerprint. This is
  the "exact call" of §19.4 SEC-7 made inspectable: an approval is spendable
  only when the proposal's fingerprint and the approval's fingerprint agree.

* ``consumption_decision`` is a PURE function of (approval presence, state,
  scope match, expiry) -> CONSUME or the exact typed denial. No database, no
  clock read — ``now`` is injected, so the expiry branch is a pure function of
  its inputs. The full matrix is pinned here (ADR-0042 acceptance 1).

The atomic CAS + outbox enqueue that EXECUTES a consume lives at the §7.1
mutation seam (``services/controller.py``) and is covered by the integration
test (real Postgres + loopback stub), not here.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from agora.core.consequential import (
    APPROVAL_EXPIRED,
    APPROVAL_REQUIRED,
    APPROVAL_REVOKED,
    APPROVAL_SCOPE_MISMATCH,
    CONSUME,
    ApprovalFacts,
    ConsequentialOutcome,
    args_fingerprint,
    consumption_decision,
)

# --- args_fingerprint: canonicality ----------------------------------------------


def test_fingerprint_empty_args_is_stable() -> None:
    # Empty args fingerprint to the sha256 of "{}" — stable across runs.
    a = args_fingerprint({})
    b = args_fingerprint({})
    assert a == b
    assert len(a) == 64  # hex sha256
    assert a != args_fingerprint({"x": 1})


def test_fingerprint_insensitive_to_key_order() -> None:
    # The SAME logical args — different dict key order — must agree. This is
    # the property that makes an approval's binding independent of how the
    # agent serialized the args.
    assert args_fingerprint({"a": 1, "b": 2, "c": 3}) == args_fingerprint({"c": 3, "b": 2, "a": 1})


def test_fingerprint_insensitive_to_nested_key_order() -> None:
    # Canonicality recurses into nested dicts.
    x = args_fingerprint({"outer": {"y": 1, "z": 2}, "top": True})
    y = args_fingerprint({"top": True, "outer": {"z": 2, "y": 1}})
    assert x == y


def test_fingerprint_distinct_arg_sets_differ() -> None:
    # Any difference in VALUES (not just order) produces a different
    # fingerprint — the "exact call" is exact about the values.
    base = {"title": "hello", "count": 3}
    assert args_fingerprint(base) != args_fingerprint({"title": "hello", "count": 4})
    assert args_fingerprint(base) != args_fingerprint({"title": "HELLO", "count": 3})
    assert args_fingerprint(base) != args_fingerprint({"title": "hello"})
    assert args_fingerprint(base) != args_fingerprint({"title": "hello", "count": 3, "extra": None})


def test_fingerprint_is_deterministic_sha256() -> None:
    import hashlib
    import json

    args = {"k": [1, 2, {"deep": True}]}
    canonical = json.dumps(args, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    assert args_fingerprint(args) == hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def test_fingerprint_non_ascii_is_stable_encoding() -> None:
    # ensure_ascii escapes non-ASCII to \uXXXX — the encoding is stable, so the
    # same logical value always fingerprints identically (platform-independent).
    a = args_fingerprint({"msg": "café"})
    b = args_fingerprint({"msg": "café"})
    assert a == b
    assert a != args_fingerprint({"msg": "cafe"})


# --- consumption_decision: the pure SEC-7 matrix ----------------------------------

_NOW = datetime(2026, 11, 23, 12, 0, 0, tzinfo=UTC)


def _facts(
    *,
    state: str = "pending",
    run_id: str | None = "run-1",
    agent_id: str = "agent-1",
    expires_at: datetime | None = None,
    approval_id: str = "app-1",
) -> ApprovalFacts:
    return ApprovalFacts(
        approval_id=approval_id,
        state=state,
        run_id=run_id,
        agent_id=agent_id,
        expires_at=expires_at,
    )


def test_no_approval_is_approval_required() -> None:
    d = consumption_decision(None, run_id="run-1", agent_id="agent-1", now=_NOW)
    assert d.consume is False
    assert d.outcome is ConsequentialOutcome.approval_required
    assert d.denial_code == APPROVAL_REQUIRED
    assert d.approval_id is None


def test_pending_in_scope_not_expired_consumes() -> None:
    d = consumption_decision(
        _facts(expires_at=_NOW + timedelta(hours=1)), run_id="run-1", agent_id="agent-1", now=_NOW
    )
    assert d.consume is True
    assert d.outcome is ConsequentialOutcome.consume
    assert d.denial_code is None
    assert d.approval_id == "app-1"


def test_pending_with_null_expiry_consumes() -> None:
    d = consumption_decision(_facts(), run_id="run-1", agent_id="agent-1", now=_NOW)
    assert d.consume is True  # no expiry = never expires


def test_scope_mismatch_agent_denies() -> None:
    d = consumption_decision(_facts(), run_id="run-1", agent_id="agent-OTHER", now=_NOW)
    assert d.consume is False
    assert d.outcome is ConsequentialOutcome.approval_scope_mismatch
    assert d.denial_code == APPROVAL_SCOPE_MISMATCH
    assert d.approval_id == "app-1"


def test_scope_mismatch_run_denies() -> None:
    # No cross-run reuse: the approval is bound to its run.
    d = consumption_decision(_facts(run_id="run-1"), run_id="run-OTHER", agent_id="agent-1", now=_NOW)
    assert d.consume is False
    assert d.outcome is ConsequentialOutcome.approval_scope_mismatch


def test_expired_approval_denies_with_expired_code() -> None:
    # Pending but past its expiry — the expiry check runs AFTER scope, so a
    # scope match + expired row -> approval_expired (not scope_mismatch).
    d = consumption_decision(
        _facts(expires_at=_NOW - timedelta(seconds=1)), run_id="run-1", agent_id="agent-1", now=_NOW
    )
    assert d.consume is False
    assert d.outcome is ConsequentialOutcome.approval_expired
    assert d.denial_code == APPROVAL_EXPIRED


def test_expiry_boundary_inclusive_denies() -> None:
    # expires_at <= now is expired (inclusive boundary: exactly-at-expiry is
    # already spent).
    d = consumption_decision(_facts(expires_at=_NOW), run_id="run-1", agent_id="agent-1", now=_NOW)
    assert d.consume is False
    assert d.denial_code == APPROVAL_EXPIRED


def test_revoked_approval_denies_with_revoked_code() -> None:
    d = consumption_decision(_facts(state="revoked"), run_id="run-1", agent_id="agent-1", now=_NOW)
    assert d.consume is False
    assert d.outcome is ConsequentialOutcome.approval_revoked
    assert d.denial_code == APPROVAL_REVOKED


def test_consumed_approval_denies_as_required() -> None:
    # The single-use grant is already spent: asking again needs a FRESH
    # approval (SEC-7 single-use), so it reads approval_required — not a
    # scope/expiry code.
    d = consumption_decision(_facts(state="consumed"), run_id="run-1", agent_id="agent-1", now=_NOW)
    assert d.consume is False
    assert d.outcome is ConsequentialOutcome.approval_required
    assert d.denial_code == APPROVAL_REQUIRED


def test_stored_expired_row_denies_as_expired() -> None:
    d = consumption_decision(_facts(state="expired"), run_id="run-1", agent_id="agent-1", now=_NOW)
    assert d.consume is False
    assert d.outcome is ConsequentialOutcome.approval_expired


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        ("pending", CONSUME),
        ("revoked", APPROVAL_REVOKED),
        ("consumed", APPROVAL_REQUIRED),
        ("expired", APPROVAL_EXPIRED),
    ],
)
def test_full_state_matrix(state: str, expected: str) -> None:
    d = consumption_decision(_facts(state=state), run_id="run-1", agent_id="agent-1", now=_NOW)
    if expected == CONSUME:
        assert d.consume is True and d.denial_code is None
    else:
        assert d.consume is False and d.denial_code == expected


@pytest.mark.parametrize("run_id", ["run-1", "run-2", None])
@pytest.mark.parametrize("agent_id", ["agent-1", "agent-2"])
def test_scope_matrix(run_id: str | None, agent_id: str) -> None:
    # A pending, unexpired approval scoped to (run-1, agent-1): only the exact
    # scope consumes; every other (run, agent) combination is a scope mismatch.
    approval = _facts(run_id="run-1", agent_id="agent-1")
    d = consumption_decision(approval, run_id=run_id, agent_id=agent_id, now=_NOW)
    in_scope = run_id == "run-1" and agent_id == "agent-1"
    if in_scope:
        assert d.consume is True
    else:
        assert d.consume is False and d.denial_code == APPROVAL_SCOPE_MISMATCH


def test_decision_is_frozen_and_pure() -> None:
    # Two identical calls with the same inputs return equal decisions (no
    # hidden state / clock read).
    a = consumption_decision(
        _facts(expires_at=_NOW + timedelta(hours=1)), run_id="run-1", agent_id="agent-1", now=_NOW
    )
    b = consumption_decision(
        _facts(expires_at=_NOW + timedelta(hours=1)), run_id="run-1", agent_id="agent-1", now=_NOW
    )
    assert a == b
    # ``now`` is INJECTED (never read internally): the decision at a later clock
    # is computed from THAT clock. A later clock still inside the validity
    # window consumes; one past the expiry flips to approval_expired. Both
    # outcomes are pure functions of the injected ``now``.
    long_lived = _facts(expires_at=_NOW + timedelta(hours=24))
    c = consumption_decision(long_lived, run_id="run-1", agent_id="agent-1", now=_NOW + timedelta(hours=2))
    assert c.consume is True
    short_lived = _facts(expires_at=_NOW + timedelta(hours=1))
    d = consumption_decision(short_lived, run_id="run-1", agent_id="agent-1", now=_NOW + timedelta(hours=2))
    assert d.consume is False and d.denial_code == APPROVAL_EXPIRED
