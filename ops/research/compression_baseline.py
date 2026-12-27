#!/usr/bin/env python3
"""Compression baseline snapshot (batch-6 #2, lane-safe).

Freezes a quiet-window baseline of `compression_attempt` telemetry
from ~/.hermes/logs/agent.log BEFORE the human-GO `reasoning_effort:
none` fast-lane A/B, so the trial has a frozen comparison and no
baseline can be reconstructed after the fact from memory.

Reads only the log (zero GPU). Selects successful `llm_summary`
attempts (method == "llm_summary", commit_status == "committed"),
takes the last N, and reports median total_duration_ms /
summary_generation_ms / aux_call_duration_ms / tokens_reclaimed.
Usage: python3 ops/research/compression_baseline.py [--last 5] [--out PATH]
"""
from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path

LOG = Path.home() / ".hermes" / "logs" / "agent.log"


def _median(values: list) -> float | None:
    nums = [v for v in values if isinstance(v, (int, float))]
    return float(statistics.median(nums)) if nums else None


def load_attempts(log_path: Path = LOG) -> list[dict]:
    out = []
    for line in log_path.read_text(encoding="utf-8", errors="replace").splitlines():
        marker = '"event":"compression_attempt"'
        if marker not in line:
            continue
        try:
            out.append(json.loads(line[line.index("{"):]))
        except (ValueError, json.JSONDecodeError):
            continue
    return out


def snapshot(attempts: list[dict], *, last: int = 5) -> dict:
    llm = [a for a in attempts
           if a.get("method") == "llm_summary" and a.get("commit_status") == "committed"]
    window = llm[-last:]
    return {
        "source": str(LOG),
        "selection": "method=llm_summary and commit_status=committed, last N",
        "n_total_llm_summary_committed": len(llm),
        "n_window": len(window),
        "window_attempt_ids": [a.get("attempt_id") for a in window],
        "median_total_duration_ms": _median([a.get("total_duration_ms") for a in window]),
        "median_summary_generation_ms": _median([a.get("summary_generation_ms") for a in window]),
        "median_aux_call_duration_ms": _median([a.get("aux_call_duration_ms") for a in window]),
        "median_tokens_reclaimed": _median([a.get("tokens_reclaimed") for a in window]),
        "median_tokens_before": _median([a.get("tokens_before") for a in window]),
        "median_tokens_after": _median([a.get("tokens_after") for a in window]),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--last", type=int, default=5)
    parser.add_argument("--out", type=Path,
                        default=Path(__file__).resolve().parent.parent.parent /
                        "docs" / "research" / "compression-baseline-2026-12-27.json")
    args = parser.parse_args(argv)
    snap = snapshot(load_attempts(), last=args.last)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(snap, indent=2), encoding="utf-8")
    print(json.dumps(snap, indent=2))
    return 0 if snap["n_window"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
