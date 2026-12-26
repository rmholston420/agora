"""EXP REQ 08 replication scorer — aggregates replication_fire
records into per-arm verdicts. Pure computation over the JSON the
fire writes; no model calls.

A record carries `final_good` (from replication_fire) and a
`decomposition` dict (wrong_to_correct / correct_to_wrong /
destructive / net_corrected, per member). The scorer refuses
empty input and reports gate_failed_panel_only counts so a
gate-off fire can never masquerade as a debate result.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import sys

ARMS = ("independent_panel", "private_revision", "selective_debate")


def score_replication(records: list[dict]) -> dict:
    if not records:
        raise ValueError("no records to score")
    per_arm: dict[str, dict] = {}
    for arm in ARMS:
        rows = [r for r in records if r["arm"] == arm]
        if not rows:
            continue
        decomps = Counter()
        for r in rows:
            decomps.update(r["decomposition"])
        rounds = [r["debate_rounds"] for r in rows if r.get("debate_rounds") is not None]
        per_arm[arm] = {
            "n": len(rows),
            "good_rate": sum(1 for r in rows if r["final_good"]) / len(rows),
            "wrong_to_correct": decomps["wrong_to_correct"],
            "correct_to_wrong": decomps["correct_to_wrong"],
            "destructive": decomps["destructive"],
            "net_corrected": decomps["net_corrected"],
            "gate_failed_panel_only": sum(1 for r in rows if r.get("gate_failed_panel_only")),
            "debate_rounds": {"n_with_rounds": len(rounds),
                              "mean": sum(rounds) / len(rounds) if rounds else None},
        }
    return {
        "n_records": len(records),
        "queries": len({r["query_index"] for r in records}),
        "draws": len({r["draw"] for r in records}),
        "gate_pass": all(r["gate_pass"] for r in records),
        "per_arm": per_arm,
    }


def main(argv: list[str] | None = None) -> int:
    import argparse, json, sys
    from pathlib import Path
    parser = argparse.ArgumentParser()
    parser.add_argument("records", help="replication-*.json written by replication_fire")
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)
    report = score_replication(json.loads(Path(args.records).read_text()))
    text = json.dumps(report, indent=2)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
