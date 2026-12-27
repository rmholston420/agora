"""Merge human metrics 4-5 into COPIES of C2 run records and judge them.

Raw driver records under ``runs/`` are never edited. The human input
file follows the template in
``docs/research/exp-req-14-human-metrics-request-2026-12-26.md``::

    {"reviewer": ..., "date": ..., "blinding": {"review-1": "A", ...},
     "arm_A": {"integration_debt": int, "human_repair_minutes": float},
     "arm_B": {...}}

All four values must be non-null (a partial collection stays
``inconclusive-human-inputs-missing`` by design). Writes merged
copies to ``runs/human-merged/`` and prints the frozen verdict.
"""

from __future__ import annotations

import json
from pathlib import Path

from exp_req_14.judge import flip_verdict, score_arm


def validate_human_metrics(data: dict) -> dict[str, dict]:
    arms = {}
    for key in ("arm_A", "arm_B"):
        block = data.get(key)
        if not isinstance(block, dict):
            raise ValueError(f"missing {key} block")
        debt = block.get("integration_debt")
        repair = block.get("human_repair_minutes")
        if debt is None or repair is None:
            raise ValueError(f"{key}: both metrics 4 and 5 must be non-null")
        if not isinstance(debt, int) or isinstance(debt, bool) or debt < 0:
            raise ValueError(f"{key}: integration_debt must be a non-negative int")
        if not isinstance(repair, (int, float)) or isinstance(repair, bool) or repair < 0:
            raise ValueError(f"{key}: human_repair_minutes must be a non-negative number")
        arms[key] = {"integration_debt": int(debt), "human_repair_minutes": float(repair)}
    return arms


def merge_records(arm_a: dict, arm_b: dict, metrics: dict[str, dict]) -> tuple[dict, dict]:
    a = dict(arm_a)
    a.update(metrics["arm_A"])
    b = dict(arm_b)
    b.update(metrics["arm_B"])
    return a, b


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("human_json")
    parser.add_argument("--arm-a", default="runs/armA-20261226.json")
    parser.add_argument("--arm-b", default="runs/armB-20261226.json")
    parser.add_argument("--out-dir", default="runs/human-merged")
    args = parser.parse_args(argv)

    metrics = validate_human_metrics(json.loads(Path(args.human_json).read_text()))
    a, b = merge_records(
        json.loads(Path(args.arm_a).read_text()),
        json.loads(Path(args.arm_b).read_text()),
        metrics,
    )
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "armA-human-merged.json").write_text(json.dumps(a, indent=2))
    (out / "armB-human-merged.json").write_text(json.dumps(b, indent=2))
    print(f"arm A: {score_arm(a)}")
    print(f"arm B: {score_arm(b)}")
    print(f"verdict: {flip_verdict(score_arm(a), score_arm(b))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
