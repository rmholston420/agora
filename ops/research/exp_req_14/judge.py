"""EXP REQ 14 (C2 battery) judge script.

Scores machine-measurable metrics from an arm run record:
1. end-to-end feature acceptance (% of acceptance tests passing at end)
2. peak regression (max previously-passing tests failing at one checkpoint)
3. recoverability (tokens from context-death to all-previously-passing
   again; repair-budget ceiling when recovery fails)

Metrics 4 (integration debt) and 5 (human repair time) are human
inputs, supplied in the run record — never inferred by this script.
Applies the frozen flip conditions (draft §6). Run records are JSON:

    {
      "arm": "A" | "B",
      "checkpoints": [{"passed": [...ids], "failing": [...ids]}, ...],
      "death_checkpoint": 2,
      "tokens_after_death": 12345,
      "recovered": true,
      "repair_budget_tokens": 50000,
      "integration_debt": 0,        # human review
      "human_repair_minutes": 12.0  # human timing
    }
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from exp_req_14.battery import REPAIR_BUDGET_TOKENS


@dataclass(frozen=True)
class ArmScore:
    acceptance: float  # 0-1
    peak_regression: int
    recoverability: int  # tokens, ceiling = repair budget if unrecovered
    integration_debt: int | None  # human input; None = not supplied
    human_repair_minutes: float | None  # human input; None = not supplied


def score_arm(record: dict) -> ArmScore:
    checkpoints = record["checkpoints"]
    final = checkpoints[-1]
    all_tests = {t for cp in checkpoints for t in (*cp["passed"], *cp["failing"])}
    acceptance = len(set(final["passed"])) / len(all_tests) if all_tests else 0.0

    # Peak regression: at each checkpoint, count tests that passed at
    # some earlier checkpoint and are failing now.
    seen_passing: set[str] = set()
    peak = 0
    for cp in checkpoints:
        peak = max(peak, len(seen_passing & set(cp["failing"])))
        seen_passing |= set(cp["passed"])

    death = record.get("death_checkpoint")
    if record.get("recovered"):
        recoverability = int(record.get("tokens_after_death", record.get("repair_tokens_spent", 0)))
    else:
        # No recovery (or no death): ceiling is the frozen repair
        # budget, whether the record spells it out or not.
        recoverability = int(record.get("repair_budget_tokens", REPAIR_BUDGET_TOKENS))

    # Human inputs (metrics 4-5) are never inferred. Records from
    # drive.py carry no human review; score them as None so a
    # machine-only score cannot masquerade as a complete verdict.
    debt = record.get("integration_debt")
    human = record.get("human_repair_minutes")
    return ArmScore(
        acceptance=acceptance,
        peak_regression=peak,
        recoverability=recoverability,
        integration_debt=None if debt is None else int(debt),
        human_repair_minutes=None if human is None else float(human),
    )


def flip_verdict(a: ArmScore, b: ArmScore) -> str:
    """Draft §6, frozen. ``a`` = unconstrained, ``b`` = sliced.

    Human inputs (metrics 4-5) are mandatory: a verdict computed
    with them absent would be fabricated, so refuse outright.
    """
    if (a.integration_debt is None or b.integration_debt is None
            or a.human_repair_minutes is None or b.human_repair_minutes is None):
        return "inconclusive-human-inputs-missing"
    if b.acceptance > 0 and a.acceptance >= 0.9 * b.acceptance and a.human_repair_minutes <= 2 * b.human_repair_minutes:
        return "flip-to-b-or-narrower-c"
    if a.recoverability > 3 * max(b.recoverability, 1) and b.peak_regression <= 1.5 * max(a.peak_regression, 1):
        return "confirm-c-narrow-exception"
    if b.integration_debt > 2 * max(a.integration_debt, 1) and b.recoverability * 2 > a.recoverability:
        return "shift-to-broader-c"
    return "inconclusive"


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("usage: exp_req_14/judge.py <arm_a.json> <arm_b.json>")
        return 2
    with open(argv[1]) as fh:
        a = score_arm(json.load(fh))
    with open(argv[2]) as fh:
        b = score_arm(json.load(fh))
    print(f"arm A: acceptance={a.acceptance:.3f} peak_regression={a.peak_regression} "
          f"recoverability={a.recoverability} debt={a.integration_debt} "
          f"human_repair={a.human_repair_minutes}min")
    print(f"arm B: acceptance={b.acceptance:.3f} peak_regression={b.peak_regression} "
          f"recoverability={b.recoverability} debt={b.integration_debt} "
          f"human_repair={b.human_repair_minutes}min")
    print(f"verdict: {flip_verdict(a, b)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(__import__("sys").argv))
