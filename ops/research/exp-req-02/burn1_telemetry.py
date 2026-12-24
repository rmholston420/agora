#!/usr/bin/env python3
"""EXP REQ 08 Leg 1 telemetry summary for burn 20261223-burn1.

Recomputes the per-cell telemetry table from the run directories so the
trigger freeze in docs/research/exp-req-08-leg1-trigger-freeze-2026-12-24.md
is reproducible from committed evidence. Read-only.

Usage: python3 ops/research/exp-req-02/burn1_telemetry.py [run_dir]
"""

import glob
import json
import os
import statistics
import sys

DEFAULT_RUN = os.path.join(
    os.path.dirname(__file__), "runs", "20261223-burn1"
)


def main() -> int:
    run_dir = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_RUN
    rows = []
    for cell in sorted(glob.glob(os.path.join(run_dir, "*/"))):
        state_files = [f for f in os.listdir(cell) if f.endswith("-state.json")]
        metric_files = [f for f in os.listdir(cell) if f.endswith("-metrics.json")]
        if not state_files or not metric_files:
            continue
        with open(os.path.join(cell, state_files[0])) as fh:
            state = json.load(fh)
        with open(os.path.join(cell, metric_files[0])) as fh:
            metrics = json.load(fh)
        calls = metrics["model_calls"]
        rows.append(
            {
                "cell": os.path.basename(cell.rstrip("/")),
                "final_state": metrics.get("final_state"),
                "ceiling_tokens": state.get("ceiling_tokens"),
                "total_tokens": calls["total_tokens"],
                "model_calls": calls["count"],
                "posts": metrics.get("post_count"),
                "wall_minutes": metrics.get("wall_minutes"),
            }
        )
    for row in rows:
        print(
            f"{row['cell']:28s} {row['final_state']:10s} "
            f"posts={row['posts']:>2} calls={row['model_calls']:>2} "
            f"tok={row['total_tokens']:>7} wall={row['wall_minutes']}min"
        )
    if rows:
        print(
            f"\nn={len(rows)} cells; "
            f"posts median={statistics.median(r['posts'] for r in rows)}, "
            f"tokens median={statistics.median(r['total_tokens'] for r in rows)}, "
            f"tokens range={min(r['total_tokens'] for r in rows)}-"
            f"{max(r['total_tokens'] for r in rows)}, "
            f"ceilings={sorted({r['ceiling_tokens'] for r in rows})}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
