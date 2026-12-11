#!/usr/bin/env python3
"""A-1 tiered-escalation router — decision SPIKE (pure Python, zero GPU).

Design: docs/research/tier-escalation-router-design.md. Provenance: motion
A-1 (draw #32) — multi-agent debate is a three-tier escalation policy
(T0 single-agent -> T1 parallel sampling + majority -> T2 adversarial
debate) with *provisional* thresholds pending the four-arm A-1
calibration. This spike is the decision SHAPE; the experiment fills the
numbers.

NOT production code: the router is a research-program / ops-layer
decision (which whole pipeline to run per task), not a per-token route.
It lives here with the other research-program harnesses
(debate_session.py, seat_telemetry.py, bolt_calibration.py).

Run the self-test:  python3 tier_router.py --self-test
"""
from __future__ import annotations

import enum
from dataclasses import dataclass, field


class Tier(enum.IntEnum):
    """Escalation tiers (IntEnum so a higher tier is 'more expensive')."""
    T0 = 0  # single strong-agent completion
    T1 = 1  # k parallel completions + majority aggregation
    T2 = 2  # adversarial debate (the full series driver)


class Difficulty(enum.Enum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


@dataclass(frozen=True)
class TaskFeatures:
    """Computed from the task BEFORE any GPU is spent (cheap triage)."""
    difficulty: Difficulty = Difficulty.MEDIUM
    disagreement_risk: float = 0.5          # P(seats land on different options)
    evidence_bounded: bool = True            # frozen source pack (not live search)
    two_sided: bool = False                  # genuinely two-sided claim (vs a lookup)
    est_tier_tokens: dict = field(           # per-tier estimated cost (for the budget guard)
        default_factory=lambda: {Tier.T0: 1000, Tier.T1: 5000, Tier.T2: 40000})

    def __post_init__(self) -> None:
        if not (0.0 <= self.disagreement_risk <= 1.0):
            raise ValueError("disagreement_risk must be in [0,1]")


@dataclass(frozen=True)
class TierPolicy:
    """Thresholds are DATA (the A-1 experiment writes these, not logic).
    All provisional until calibration."""
    t0_max_disagreement: float = 0.30   # below this, T1 doesn't beat T0
    t1_max_disagreement: float = 0.70   # below this (and T0 not taken), T1 suffices
    max_t2_budget: int = 60000          # per-task T2 ceiling (A-1 budget-match anchor)

    def __post_init__(self) -> None:
        if not (0 < self.t0_max_disagreement < self.t1_max_disagreement < 1.0):
            raise ValueError("need 0 < t0_max_disagreement < t1_max_disagreement < 1")


@dataclass(frozen=True)
class RoutingDecision:
    tier: Tier
    reason: str
    downgraded_from: Tier | None = None   # set when the budget guard downgraded


def choose_tier(f: TaskFeatures, p: TierPolicy) -> RoutingDecision:
    """The escalation ladder. Pure; returns a reason for every decision.

    Ladder (provisional, A-1 calibrates):
      T2 if hard AND two-sided AND bounded-evidence (the debate is worth it
          only on a genuine two-sided hard claim over frozen sources).
      else T1 if disagreement_risk >= t0_max_disagreement (sampling helps)
          -- the common case: medium tasks, or easy tasks with real dispute.
      else T0 (cheap, little room to disagree).
    """
    if f.difficulty is Difficulty.HARD and f.two_sided and f.evidence_bounded:
        return RoutingDecision(Tier.T2,
            "hard + two-sided + bounded-evidence: debate is the load-bearing tier")
    if f.disagreement_risk >= p.t0_max_disagreement:
        return RoutingDecision(Tier.T1,
            f"disagreement_risk {f.disagreement_risk:.2f} >= "
            f"t0_max_disagreement {p.t0_max_disagreement:.2f}: sampling pays")
    return RoutingDecision(Tier.T0,
        f"disagreement_risk {f.disagreement_risk:.2f} < "
        f"t0_max_disagreement {p.t0_max_disagreement:.2f}: single pass suffices")


def route_with_budget(f: TaskFeatures, p: TierPolicy) -> RoutingDecision:
    """choose_tier + the budget guard. Never exceeds the matched A-1 budget:
    if the chosen tier's estimated cost exceeds the ceiling, downgrade one
    rung (recording it) rather than overspend. T0 can't be downgraded."""
    d = choose_tier(f, p)
    if d.tier is Tier.T0:
        return d
    if f.est_tier_tokens.get(d.tier, 0) > p.max_t2_budget:
        lower = Tier.T1 if d.tier is Tier.T2 else Tier.T0
        return RoutingDecision(lower,
            f"BUDGET: {d.tier.name} est {f.est_tier_tokens.get(d.tier)} > "
            f"max_t2_budget {p.max_t2_budget}; downgraded to {lower.name} ({d.reason})",
            downgraded_from=d.tier)
    return d


def majority_over_fields(draws: list[dict], fields: list[str]) -> dict:
    """T1 aggregator: majority vote per structured field. A field with no
    strict majority is marked 'contested' -> a T2 candidate (the sampled
    single-agent can't agree = exactly the signal T2 exists to resolve)."""
    out: dict = {}
    for fld in fields:
        votes: dict = {}
        for d in draws:
            v = d.get(fld)
            votes[v] = votes.get(v, 0) + 1
        best, n = max(votes.items(), key=lambda kv: kv[1])
        if n > len(draws) / 2:
            out[fld] = best
        else:
            # no strict majority -> the sampled single-agent can't agree:
            # exactly the signal T2 (adversarial debate) exists to resolve.
            out[fld] = {"contested": True, "votes": votes}
    return out


# ---------------------------------------------------------------------------
def _self_test() -> None:
    p = TierPolicy()

    # easy + low disagreement -> T0
    d = choose_tier(TaskFeatures(Difficulty.EASY, 0.1), p)
    assert d.tier is Tier.T0, d

    # medium + real dispute -> T1
    d = choose_tier(TaskFeatures(Difficulty.MEDIUM, 0.5), p)
    assert d.tier is Tier.T1, d

    # hard + two-sided + bounded -> T2
    d = choose_tier(TaskFeatures(Difficulty.HARD, 0.8, True, True), p)
    assert d.tier is Tier.T2, d

    # hard but NOT two-sided (a lookup) -> not T2 (falls to T1 on risk)
    d = choose_tier(TaskFeatures(Difficulty.HARD, 0.5, True, False), p)
    assert d.tier is Tier.T1, d

    # budget guard: T2 that would overspend downgrades to T1 (recorded)
    big = TaskFeatures(Difficulty.HARD, 0.9, True, True,
                       est_tier_tokens={Tier.T2: 999999})
    d = route_with_budget(big, p)
    assert d.tier is Tier.T1 and d.downgraded_from is Tier.T2, d
    assert "BUDGET" in d.reason, d

    # budget guard passes a cheap T2 through
    cheap = TaskFeatures(Difficulty.HARD, 0.9, True, True,
                         est_tier_tokens={Tier.T2: 50000})
    d = route_with_budget(cheap, p)
    assert d.tier is Tier.T2 and d.downgraded_from is None, d

    # aggregator: strict majority
    draws = [{"opt": "a"}, {"opt": "a"}, {"opt": "b"}]
    assert majority_over_fields(draws, ["opt"])["opt"] == "a"

    # aggregator: no strict majority -> contested (T2 candidate)
    draws = [{"opt": "a"}, {"opt": "b"}, {"opt": "c"}]
    assert "contested" in repr(majority_over_fields(draws, ["opt"])["opt"]), \
        majority_over_fields(draws, ["opt"])

    print("self-test PASS: ladder + budget guard + aggregator all hold")


if __name__ == "__main__":
    import sys
    if "--self-test" in sys.argv:
        _self_test()
    else:
        print("A-1 tiered-escalation router — decision spike (zero GPU)")
        print("usage: python3 tier_router.py --self-test")
