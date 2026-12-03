#!/usr/bin/env python3
"""§23.3 forum-round after-column diff — compare two attempt CSVs arm-by-arm.

Pure + GPU-free: reads the `evaluate` verb's combined CSV (one row per arm),
prints the before/after invalid-rate table plus the absolute call counts
(the rate alone hides denominator drift — attempt-7 panel had FEWER calls
than attempt-5 at a HIGHER rate). Also flags truncation if the CSV carries
a `finish=length`-derived column (it does not today; the per-invalid
decomposition is a separate DB pass, see ADR-SDX-027).

Usage:
  python3 r7_invalids_diff.py <before.csv> <after.csv>
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path


def _load(csv_path: Path) -> dict[str, dict[str, str]]:
    arms: dict[str, dict[str, str]] = {}
    with csv_path.open() as fh:
        for row in csv.DictReader(fh):
            arm = (row.get("arm") or "").strip()
            if arm:
                arms[arm] = row
    return arms


def _f(row: dict[str, str], key: str) -> float:
    v = (row.get(key) or "").strip()
    try:
        return float(v)
    except ValueError:
        return float("nan")


def _i(row: dict[str, str], key: str) -> int:
    """NaN-safe int: a mid-flight/empty cell ('', 'NaN') is 0, not a crash."""
    v = (row.get(key) or "").strip()
    try:
        return int(float(v))
    except ValueError:
        return 0


def main(before_csv: str, after_csv: str) -> int:
    before_path, after_path = Path(before_csv), Path(after_csv)
    if not before_path.exists() or not after_path.exists():
        print(f"missing CSV: {before_path} / {after_path}")
        return 2
    before, after = _load(before_path), _load(after_path)
    if not before or not after:
        print("no arm rows found in one of the CSVs")
        return 2
    arms = sorted(set(before) | set(after))
    print(f"before = {before_path.name}")
    print(f"after  = {after_path.name}")
    print(f"{'arm':<8} {'rate_b':>8} {'rate_a':>8} {'delta_pt':>9} "
          f"{'calls_b':>8} {'calls_a':>8} {'inv_b':>6} {'inv_a':>6}")
    rc = 0
    for arm in arms:
        b, a = before.get(arm), after.get(arm)
        rb, ra = _f(b or {}, "invalid_output_rate"), _f(a or {}, "invalid_output_rate")
        cb = _i(b or {}, "model_calls_total")
        ca = _i(a or {}, "model_calls_total")
        ib = _i(b or {}, "model_calls_invalid_output")
        ia = _i(a or {}, "model_calls_invalid_output")
        if b is None:
            print(f"{arm:<8} {'<absent>':>8} {ra * 100:7.1f}%  {'n/a':>9} {'0':>8} {ca:>8} {'0':>6} {ia:>6}")
            continue
        if a is None:
            print(f"{arm:<8} {rb * 100:7.1f}% {'<absent>':>8} {'n/a':>9} {cb:>8} {'0':>8} {ib:>6} {'0':>6}")
            continue
        delta = (ra - rb) * 100
        flag = ""
        if delta > 2.0:
            flag = "  <-- REGRESSION (check class decomposition before blaming model)"
            rc = 0  # informational, not a failure
        elif delta < -2.0:
            flag = "  <-- improvement"
        print(f"{arm:<8} {rb * 100:7.1f}% {ra * 100:7.1f}% {delta:>+8.1f} "
              f"{cb:>8} {ca:>8} {ib:>6} {ia:>6}{flag}")
    print("\nn=1 per arm per attempt — deltas are directional, not statistical (§23.3).")
    return rc


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__.strip().splitlines()[0])
        sys.exit(2)
    sys.exit(main(sys.argv[1], sys.argv[2]))
