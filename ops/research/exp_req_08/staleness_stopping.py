"""EXP REQ 08 follow-on: staleness-aware stopping rule (design, unfired).

Implements the rule in
``docs/research/exp-req-08-staleness-aware-stopping-design-2026-12-26.md``
as a pure decision function over an appraisal record. No model calls,
no corpus dependency, no fire wiring.

Gates before any fire (design doc, unchanged by this build):
- the debate trigger must be re-probed until it fires on the intended
  subset (it fired 12.5% of the time in the replication);
- a corpus with genuine same-paper polarity conflicts is needed;
- >= 1 h pre-flight before any burn.

Rule order, evaluated at each retrieval round after appraisal:
1. Any retrieved passage carries a staleness ``critical_flag``
   (superseded / retracted / version-mismatch) -> STOP and surface
   the flag; never retrieve past a flagged passage.
2. No flags and the round added >= 1 passage that changes the
   appraisal verdict -> CONTINUE (max 5 rounds).
3. Otherwise STOP (no new signal, no new staleness).
"""

from __future__ import annotations

from dataclasses import dataclass, field

STALENESS_FLAGS = frozenset({"superseded", "retracted", "version-mismatch"})
DEFAULT_MAX_ROUNDS = 5


@dataclass(frozen=True)
class AppraisedPassage:
    passage_id: str
    critical_flags: tuple[str, ...] = ()


@dataclass(frozen=True)
class RoundAppraisal:
    """One retrieval round as seen by the stopping rule.

    ``verdict_changed`` is True iff the round added >= 1 passage that
    changes the appraisal verdict (new contradiction or new supporting
    evidence).
    """

    passages: tuple[AppraisedPassage, ...]
    verdict_changed: bool


@dataclass(frozen=True)
class StoppingDecision:
    action: str  # "stop" | "continue"
    reason: str  # "staleness_flag" | "max_rounds" | "new_signal" | "no_new_signal"
    flagged: tuple[tuple[str, str], ...] = field(default_factory=tuple)
    """(passage_id, flag) pairs for staleness stops; empty otherwise."""

    @property
    def stop(self) -> bool:
        return self.action == "stop"


def staleness_flags_in(
    passages: tuple[AppraisedPassage, ...],
) -> tuple[tuple[str, str], ...]:
    """All (passage_id, flag) pairs carrying a staleness flag, in order."""
    return tuple(
        (p.passage_id, flag)
        for p in passages
        for flag in p.critical_flags
        if flag in STALENESS_FLAGS
    )


def decide(
    round_no: int,
    appraisal: RoundAppraisal,
    *,
    max_rounds: int = DEFAULT_MAX_ROUNDS,
) -> StoppingDecision:
    """Decide whether to stop retrieving after ``round_no`` (1-based).

    Staleness is checked before the round cap: a flagged passage must
    be surfaced even on the final allowed round.
    """
    flagged = staleness_flags_in(appraisal.passages)
    if flagged:
        return StoppingDecision("stop", "staleness_flag", flagged)
    if round_no >= max_rounds:
        return StoppingDecision("stop", "max_rounds")
    if appraisal.verdict_changed:
        return StoppingDecision("continue", "new_signal")
    return StoppingDecision("stop", "no_new_signal")
