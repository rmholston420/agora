"""Social ballots — pure quorum/closure rules (SOC 1.0 §10.2/§10.3, ADR-0061).

Pure module: no database, no clock calls, no I/O. The SOC-7 services call
these on LOCKED ballot rows so every count and timestamp is authoritative
at decision time (the services re-check ``state=OPEN`` and the window under
the ballot lock — SOC 10.2 — then delegate the math here).

The central rule (SOC 10.3) uses EXACT INTEGER arithmetic —
``approve * denominator >= decisive * numerator`` — never float rounding.
"""

from __future__ import annotations

from dataclasses import dataclass

from agora.core.social import (
    BallotChoice,
    BallotOutcome,
    BallotState,
    DenialCode,
    deny,
)


class BallotPolicy:
    """The exact frozen policy a ballot was opened with (SOC 10.2: snapshot
    exact policy; the fraction is an integer pair — SOC 10.3)."""

    min_participation: int
    approval_numerator: int
    approval_denominator: int

    def __init__(self, min_participation: int, approval_fraction: tuple[int, int]) -> None:
        num, den = approval_fraction
        if den <= 0 or num <= 0 or num > den:
            raise ValueError("approval fraction must be 0 < numerator <= denominator")
        if min_participation < 1:
            raise ValueError("min_participation must be >= 1")
        self.min_participation = min_participation
        self.approval_numerator = num
        self.approval_denominator = den


@dataclass(frozen=True)
class BallotTally:
    """Current active-vote counts under the ballot lock (SOC 10.2: a vote
    change requires the expected revision; withdrawal sets ``active=false``
    and creates history, so only active votes count here)."""

    approve: int
    reject: int
    abstain: int
    electorate_size: int

    @property
    def participation(self) -> int:
        """SOC 10.3: active approve + reject + abstain."""
        return self.approve + self.reject + self.abstain

    @property
    def decisive(self) -> int:
        """SOC 10.3: approve + reject (abstains are not decisive)."""
        return self.approve + self.reject


@dataclass(frozen=True)
class ClosureResult:
    """SOC 10.3: the immutable closure payload. The services persist exactly
    these fields (counts, electorate size, policy fraction, closure time,
    outcome) in the closure record; the closure NEVER calls a model or
    launches research."""

    outcome: BallotOutcome
    participation: int
    decisive: int
    electorate_size: int
    min_participation: int
    approval_fraction: tuple[int, int]


def opening_feasible(electorate_size: int, policy: BallotPolicy) -> tuple[bool, DenialCode | None]:
    """SOC 4.1/10.2: reject a quorum greater than the eligible electorate at
    ballot opening. Rooms with too few eligible agents must change policy
    explicitly or use the operator override pathway (SOC 10.4)."""
    if electorate_size < policy.min_participation:
        return False, DenialCode.QUORUM_INFEASIBLE
    return True, None


def window_accepts(decision_time: float, opens_at: float, closes_at: float) -> bool:
    """SOC 10.2 (database time is authoritative): accept only when
    ``opens_at <= decision_time < closes_at``. No grace period, no implicit
    deadline extension. (Floats stand in for the services' authoritative
    DB timestamps — the comparison is exact at the boundary by design.)"""
    return opens_at <= decision_time < closes_at


def evaluate_closure(tally: BallotTally, policy: BallotPolicy) -> ClosureResult:
    """SOC 10.3 closure math, computed once at/after deadline (or operator
    early-close — which the services gate; this function is the pure
    computation either path feeds).

    - participation = active approve + reject + abstain;
    - decisive = approve + reject;
    - quorum requires participation >= min_participation;
    - approval requires decisive > 0 and
      ``approve * denominator >= decisive * numerator`` (exact integers);
    - absent quorum OR no decisive votes -> EXPIRED;
    - quorum with threshold unmet -> REJECTED;
    - quorum with threshold met -> RECOMMENDED.
    """
    fraction = (policy.approval_numerator, policy.approval_denominator)
    if tally.participation < policy.min_participation or tally.decisive <= 0:
        outcome = BallotOutcome.EXPIRED
    elif tally.approve * policy.approval_denominator >= tally.decisive * policy.approval_numerator:
        outcome = BallotOutcome.RECOMMENDED
    else:
        outcome = BallotOutcome.REJECTED
    return ClosureResult(
        outcome=outcome,
        participation=tally.participation,
        decisive=tally.decisive,
        electorate_size=tally.electorate_size,
        min_participation=policy.min_participation,
        approval_fraction=fraction,
    )


def vote_rationale_ok(rationale: str, bounds: tuple[int, int] = (10, 2000)) -> bool:
    """SOC 6.1: vote rationale 10–2000 chars (both withdrawals and casts)."""
    lo, hi = bounds
    return lo <= len(rationale) <= hi


def vote_choice_valid(choice: str) -> bool:
    return choice in {c.value for c in BallotChoice}


def closure_state() -> BallotState:
    """A closed ballot's state (SOC 10.2: the primary ``ballot.closed``
    event covers the proposal state update in that transaction)."""
    return BallotState.CLOSED


def denial_message(code: DenialCode) -> str:
    """Re-export for the services (fixed messages, no record contents)."""
    return deny(code)


# ---------------------------------------------------------------------------
# Vote change protocol (SOC 10.2) — pure guards
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CurrentVote:
    """The ballot/agent's current active vote (``expected_vote_revision``
    protocol: 0 if absent). ``vote_changes`` requires the expected revision
    to match; a mismatch is a stable conflict denial, not a silent override."""

    agent_id: str
    choice: str
    revision: int


def vote_change_conflict(
    expected_revision: int, current: CurrentVote | None
) -> tuple[bool, DenialCode | None]:
    """SOC 10.2: unique ballot/agent current vote; changes require the
    expected revision. ``current is None`` expects revision 0; a present
    current vote expects its exact revision."""
    if current is None:
        return (expected_revision == 0), None if expected_revision == 0 else DenialCode.BALLOT_NOT_OPEN
    if expected_revision == current.revision:
        return True, None
    return False, DenialCode.BALLOT_NOT_OPEN


def withdrawal_allowed(current: CurrentVote | None, *, ballot_open: bool) -> bool:
    """SOC 10.2: withdrawals apply to the agent's current active vote, open
    ballot only; they create history (active=false) — the services keep the
    history row, this guard decides eligibility."""
    return ballot_open and current is not None


#: Sentinel namespace for the frozen closure fields (SOC 10.3 immutable
#: payload) — kept module-level so tests can assert the exact set.
CLOSURE_PAYLOAD_FIELDS: tuple[str, ...] = tuple(ClosureResult.__dataclass_fields__)
