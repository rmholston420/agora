"""EXP REQ 10 — freeze the structural-gate step budget from a
`--raw-out` JSONL (per-draw attempt lists captured at fire time).

The frozen rule is `structural_gate.compute_step_budget` (median +
1 IQR of per-draw step counts). This module is the only sanctioned
path from raw fire data to a frozen number: it reads the JSONL
written by `agent_overshoot.run(raw_out=...)`, computes one budget
per task, and writes a JSON freeze record. It never invents step
counts — a raw line without `step_count` (or with `attempts`
disagreeing with it) is a hard error.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from exp_req_10.structural_gate import (
    compute_step_budget,
    compute_step_budget_median,
)

_BUDGET_RULES = {
    "median+iqr": compute_step_budget,  # v1, frozen
    "median": compute_step_budget_median,  # v2
}


def load_raw(path: Path) -> list[dict]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    for row in rows:
        if "step_count" not in row or "attempts" not in row:
            raise ValueError(f"raw line missing step_count/attempts: {row!r}")
        if len(row["attempts"]) != row["step_count"]:
            raise ValueError(
                f"step_count {row['step_count']} != len(attempts) "
                f"{len(row['attempts'])} for {row.get('task_id')} draw {row.get('draw')}"
            )
    return rows


def freeze_budget(rows: list[dict], *, policies: list[str] | None = None,
                  rule: str = "median+iqr") -> dict:
    """Freeze per-task step budgets.

    `rule` selects the frozen budget rule: ``"median+iqr"`` (v1,
    default, unchanged behavior) or ``"median"`` (v2). The frozen v1
    budget file is never rewritten by a v2 freeze; write v2 output
    to a new file.
    """
    if rule not in _BUDGET_RULES:
        raise ValueError(f"unknown budget rule {rule!r}; expected one of {sorted(_BUDGET_RULES)}")
    budget_fn = _BUDGET_RULES[rule]
    by_task: dict[str, list[int]] = {}
    for row in rows:
        if policies and row["policy"] not in policies:
            continue
        by_task.setdefault(row["task_id"], []).append(row["step_count"])
    if not by_task:
        raise ValueError("no raw rows for the requested policies")
    return {
        "budgets": {task: budget_fn(counts) for task, counts in sorted(by_task.items())},
        "step_counts": {task: sorted(counts) for task, counts in sorted(by_task.items())},
        "n_rows": sum(len(c) for c in by_task.values()),
        "rule": rule,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-out", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--policies", type=str, default=None,
                        help="comma-separated policy subset (default: all)")
    parser.add_argument("--rule", default="median+iqr", choices=sorted(_BUDGET_RULES),
                        help="budget rule: median+iqr (v1, default) or median (v2)")
    args = parser.parse_args()
    policies = args.policies.split(",") if args.policies else None
    freeze = freeze_budget(load_raw(args.raw_out), policies=policies, rule=args.rule)
    args.out.write_text(json.dumps(freeze, indent=2))
    print(f"frozen budgets: {freeze['budgets']} from {freeze['n_rows']} raw rows")


if __name__ == "__main__":
    main()
