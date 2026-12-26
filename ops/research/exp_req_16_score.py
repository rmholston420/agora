#!/usr/bin/env python3
"""Score EXP REQ 16 tuning batch outputs.

Accepts either the incremental --out JSON artifacts (new) or the
printed per-instance lines from a tuning_run log (current batch),
then reports per-config first-attempt / multi-attempt pass rates,
infra counts, and the config ranking the tuning set exists to
measure. Pure stdlib; CPU-only; never touches the sealed set.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

LINE_RE = re.compile(
    r"^\s*(\S+)\s+bucket=(infra|valid|task-failure)\s+passed=(True|False)\s+attempts=(\d+)\s*$"
)


def parse_log(text: str) -> list[dict]:
    out = []
    for line in text.splitlines():
        m = LINE_RE.match(line)
        if m:
            out.append({
                "instance_id": m.group(1),
                "bucket": m.group(2),
                "passed": m.group(3) == "True",
                "attempts": int(m.group(4)),
            })
    return out


def load_results(path: Path) -> tuple[str, list[dict]]:
    """Return (config, results). JSON artifact if valid, else parse as log."""
    text = path.read_text(encoding="utf-8")
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return path.stem, parse_log(text)
    return str(payload.get("config", path.stem)), list(payload.get("results", []))


def summarize(config: str, results: list[dict]) -> dict:
    n = len(results)
    first = sum(1 for r in results if r["attempts"] == 1 and r["passed"])
    multi = sum(1 for r in results if r["passed"])
    buckets = Counter(r["bucket"] for r in results)
    return {
        "config": config,
        "n": n,
        "first_attempt_rate": round(first / n, 4) if n else 0.0,
        "multi_attempt_rate": round(multi / n, 4) if n else 0.0,
        "infra": buckets.get("infra", 0),
        "task_failure": buckets.get("task-failure", 0),
    }


def first_attempt_pass(result: dict) -> bool:
    return bool(result["passed"] and result["attempts"] == 1)


def compute_rho(all_results: list[list[dict]]) -> tuple[float | None, int]:
    """Share of instances whose first-attempt outcome differs across
    any pair of configs. Instances infra in >= 2 configs are harness
    problems, not config signal — excluded (frozen criteria)."""
    by_id: dict[str, list[dict]] = {}
    for results in all_results:
        for r in results:
            by_id.setdefault(r["instance_id"], []).append(r)
    eligible = 0
    differing = 0
    for rows in by_id.values():
        if sum(1 for r in rows if r["bucket"] == "infra") >= 2:
            continue
        if len(rows) < 2:
            continue
        eligible += 1
        if len({first_attempt_pass(r) for r in rows}) > 1:
            differing += 1
    return (round(differing / eligible, 4) if eligible else None), eligible


def main(argv: list[str]) -> int:
    if not argv:
        print("usage: exp_req_16_score.py <config_a.log|json> [config_b ...]", file=sys.stderr)
        return 2
    summaries = []
    all_results = []
    for arg in argv:
        config, results = load_results(Path(arg))
        summaries.append(summarize(config, results))
        all_results.append(results)
    for s in summaries:
        print(
            f"{s['config']}: n={s['n']} first-attempt={s['first_attempt_rate']:.2f} "
            f"multi-attempt={s['multi_attempt_rate']:.2f} "
            f"infra={s['infra']} task-failure={s['task_failure']}"
        )
    if len(summaries) > 1:
        ranked = sorted(summaries, key=lambda s: (-s["multi_attempt_rate"], -s["first_attempt_rate"]))
        print("ranking (multi-attempt, then first-attempt): " + " > ".join(s["config"] for s in ranked))
        rho, eligible = compute_rho(all_results)
        print(f"rho (config sensitivity, first-attempt): {rho} over {eligible} eligible instances")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
