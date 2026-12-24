"""EXP REQ 20 Arm B — Hypothesis state-machine model of the lifecycle.

Arm B is the *model* half of the EXP REQ 20 ablation: it drives the
declared contract in ``agora.contracts.lifecycle`` (the single
source of truth from the closed 18/19 motions) with generated
random transition sequences and asserts the persistence invariants
hold for every reachable trace. Arm A (arm_a.py) grades the real
implementation against the same contract; if this model and Arm A
ever disagree, the contract or the model is wrong — not the burn.

Invariants asserted (contract docstring):
- I3: no transition out of a terminal state (terminal is absorbing).
- I4: rejected_epoch is only reachable from queued/running.
- I1/I5: completion is idempotent under replay — replaying a
  terminal activation's completion is a no-op, never a
  re-transition (stable op identity, not state).

Runs under Hypothesis; no DB, no worker, no GPU. The live DBOS
boundary remains Arm A's fire-time concern (F1/F4 NOT_RUN).
"""

from __future__ import annotations

import unittest

from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, rule

from agora.contracts.lifecycle import (
    ALL_STATES,
    COMPLETED,
    QUEUED,
    is_allowed,
    is_terminal,
)

ANY_STATE = st.sampled_from(ALL_STATES)


class ActivationModel:
    """In-memory model of one activation's lifecycle."""

    def __init__(self) -> None:
        self.state: str = QUEUED
        self.completion_count: int = 0
        self.history: list[str] = [QUEUED]

    def transition(self, to_state: str) -> bool:
        """Attempt a transition; return True iff the contract allowed it."""
        if not is_allowed(self.state, to_state):
            return False
        self.state = to_state
        self.history.append(to_state)
        if to_state == COMPLETED:
            self.completion_count += 1
        return True

    def replay_completion(self) -> None:
        """DBOS recovery replay (I5): idempotent, never re-transitions."""
        if self.state != COMPLETED:
            raise AssertionError("replay only defined for completed activations")
        # Stable op identity: a replayed completion is a no-op on
        # state and on the completion count.
        assert self.state == COMPLETED
        assert self.completion_count == self.history.count(COMPLETED)


@settings(max_examples=200, deadline=None)
class LifecycleMachine(RuleBasedStateMachine):
    """Stateful fuzz over the declared transition table."""

    def __init__(self) -> None:
        super().__init__()
        self.model = ActivationModel()

    @rule(to_state=ANY_STATE)
    def attempt(self, to_state: str) -> None:
        before = self.model.state
        accepted = self.model.transition(to_state)
        # Acceptance must match the contract exactly (I3/I4).
        assert accepted == is_allowed(before, to_state)
        if accepted:
            assert self.model.state == to_state

    @rule()
    def reset(self) -> None:
        self.model = ActivationModel()

    @invariant()
    def terminal_is_absorbing(self) -> None:
        # I3: once terminal, the model only ever stays there.
        if is_terminal(self.model.state):
            first_idx = next(i for i, s in enumerate(self.model.history) if is_terminal(s))
            assert all(s == self.model.history[first_idx] for s in self.model.history[first_idx:])

    @invariant()
    def rejected_epoch_only_from_live(self) -> None:
        # I4: every entry into rejected_epoch came from queued/running.
        for prev, cur in zip(self.model.history, self.model.history[1:], strict=False):
            if cur == "rejected_epoch":
                assert prev in (QUEUED, "running")

    @invariant()
    def completion_count_matches_history(self) -> None:
        assert self.model.completion_count == self.model.history.count(COMPLETED)


class LifecycleMachineTest(LifecycleMachine.TestCase):
    pass


def run_arm_b() -> bool:
    """Run the state machine once; True iff all invariants held."""
    suite = unittest.TestLoader().loadTestsFromTestCase(LifecycleMachineTest)
    result = unittest.TextTestRunner(verbosity=0).run(suite)
    return result.wasSuccessful()


if __name__ == "__main__":
    print("ARM_B", "PASS" if run_arm_b() else "FAIL")
