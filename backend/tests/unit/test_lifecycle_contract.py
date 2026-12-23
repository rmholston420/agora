"""Contract-vs-model drift guard for the EXP REQ 20 lifecycle contract.

The declared contract (agora.contracts.lifecycle) must mirror the
ORM enum (agora.db.models.ActivationState) and the transition
table must be closed under terminal states.
"""

from agora.contracts.lifecycle import (
    ALL_STATES,
    ALLOWED_TRANSITIONS,
    TERMINAL_STATES,
    is_allowed,
    is_terminal,
)
from agora.db.models import ActivationState


def test_contract_states_match_orm_enum():
    assert {s.value for s in ActivationState} == set(ALL_STATES)


def test_terminal_states_have_no_outgoing_transitions():
    for state in TERMINAL_STATES:
        assert ALLOWED_TRANSITIONS[state] == frozenset(), state
        assert is_terminal(state)


def test_core_states_have_outgoing_transitions():
    for state in ("queued", "running"):
        assert ALLOWED_TRANSITIONS[state], state
        assert not is_terminal(state)


def test_no_self_transitions():
    for from_state, targets in ALLOWED_TRANSITIONS.items():
        assert from_state not in targets


def test_transition_targets_are_declared_states():
    for targets in ALLOWED_TRANSITIONS.values():
        assert targets <= set(ALL_STATES)


def test_is_allowed_matches_table():
    assert is_allowed("queued", "running") is True
    assert is_allowed("running", "completed") is True
    assert is_allowed("completed", "running") is False
    assert is_allowed("queued", "completed") is False
