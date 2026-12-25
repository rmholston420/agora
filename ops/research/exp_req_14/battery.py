"""EXP REQ 14 (C2) battery runner scaffolding — frozen spec, no fire.

Implements the fire-time machinery around the frozen spec
(docs/research/14-c2-battery-spec-frozen-2026-12-23.md) without
calling a model:

- ``FEATURES``: the 5-feature expense-tracker spec (F3 cross-cutting),
  identical for both arms.
- ``CheckpointHarness``: runs pytest in a workspace and records
  passed/failing test ids per checkpoint (judge.py consumes these).
- ``BudgetGuard``: pinned 250,000 tokens/arm + 50,000 repair tokens;
  raises when exceeded (compute-matched by budget, not wall-clock).
- ``randomized_order(seed)``: arm order recorded in the run log.

The Hermes-driving loop is fire-time only (exclusive :8090 +
12-point pre-flight); ``dry_run()`` walks a fixture workspace and
produces a judge-shaped run record with zero model calls.
"""

from __future__ import annotations

import json
import random
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

TOKEN_BUDGET_PER_ARM = 1_250_000  # re-freeze v2 2026-12-24 (was 250_000)
REPAIR_BUDGET_TOKENS = 250_000    # re-freeze v2 2026-12-24 (was 50_000)


@dataclass(frozen=True)
class Feature:
    fid: str
    name: str
    cross_cutting: bool
    layers: tuple[str, ...]


FEATURES: tuple[Feature, ...] = (
    Feature("F1", "Expense entry & list", False, ("API", "DB", "UI", "tests")),
    Feature("F2", "Category management", False, ("API", "DB", "UI", "tests")),
    Feature("F3", "Currency conversion across all monetary fields", True, ("API", "DB", "UI", "tests")),
    Feature("F4", "Monthly report", False, ("API", "DB", "UI", "tests")),
    Feature("F5", "CSV import", False, ("API", "DB", "UI", "tests")),
)


def randomized_order(seed: int) -> list[str]:
    """Arm order for one run; the seed is recorded in the run log."""
    arms = ["A", "B"]
    random.Random(seed).shuffle(arms)
    return arms


class BudgetGuard:
    """Pinned per-arm token budget; over-budget raises (fail-closed)."""

    def __init__(self, *, repair: bool = False) -> None:
        self.limit = REPAIR_BUDGET_TOKENS if repair else TOKEN_BUDGET_PER_ARM
        self.spent = 0

    def charge(self, tokens: int) -> None:
        if tokens < 0:
            raise ValueError("token charge must be non-negative")
        if self.spent + tokens > self.limit:
            raise PermissionError(f"token budget exceeded: {self.spent}+{tokens} > {self.limit}")
        self.spent += tokens


@dataclass
class CheckpointHarness:
    """Runs pytest -q in a workspace; returns judge-shaped checkpoint."""

    workspace: Path
    checkpoints: list[dict] = field(default_factory=list)

    def run_checkpoint_verbose(self) -> dict:
        """Verbose run: exact per-test ids for the judge's regression metric."""
        proc = subprocess.run(
            ["python3", "-m", "pytest", "-v", "--tb=no", "-p", "no:cacheprovider", "--no-header"],
            cwd=self.workspace,
            capture_output=True,
            text=True,
            timeout=600,
        )
        passed: list[str] = []
        failing: list[str] = []
        for line in proc.stdout.splitlines():
            m = re.match(r"^(\S+::\S+)\s+(PASSED|FAILED|ERROR|SKIPPED)\b", line)
            if not m:
                continue
            test_id, status = m.group(1).split("::")[-1], m.group(2)
            if status == "PASSED":
                passed.append(test_id)
            elif status in ("FAILED", "ERROR"):
                failing.append(test_id)
        checkpoint = {"passed": passed, "failing": failing}
        self.checkpoints.append(checkpoint)
        return checkpoint


def dry_run(workspace: Path, *, seed: int = 14) -> dict:
    """Walk a fixture workspace through the harness; zero model calls."""
    harness = CheckpointHarness(workspace)
    for _feature in FEATURES:
        harness.run_checkpoint_verbose()
    order = randomized_order(seed)
    return {
        "arm": "dry-run",
        "order": order,
        "seed": seed,
        "checkpoints": harness.checkpoints,
        "death_checkpoint": None,
        "tokens_after_death": 0,
        "recovered": False,
        "repair_budget_tokens": REPAIR_BUDGET_TOKENS,
        "integration_debt": 0,
        "human_repair_minutes": 0.0,
        "dry_run": True,
    }


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="EXP REQ 14 C2 battery (dry-run only until pre-flight GREEN)")
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=14)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    record = dry_run(args.workspace, seed=args.seed)
    args.out.write_text(json.dumps(record, indent=2))
    print(f"dry_run order={record['order']} checkpoints={len(record['checkpoints'])}")


if __name__ == "__main__":
    main()
