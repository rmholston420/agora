#!/usr/bin/env python3
"""LFM3/Bolt second-opinion lane parity check (read-only).

Verifies, from existing committed outputs, that the two lanes keep
their documented contracts:

- Bolt (*-bolt.json): structured claim audit — ``claims`` list with
  per-claim grades (supported/unsupported/unverifiable) and an
  overall verdict. This is the JSON-audit lane.
- LFM3 (*-lfm3.json): free-text opinion — a ``verdict`` field in
  {SUPPORTED, PARTIAL, NOT SUPPORTED} plus recorded ``opinion``
  text. LFM3 is a thinking model and is NOT a structured-JSON
  auditor (see second_opinion_lfm3.py).

Exits 1 if any committed file breaks its lane's contract. No
model calls. Run: python3 ops/research/lane_parity_check.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DIR = REPO / "docs" / "research" / "second-opinion"


def check_bolt(path: Path) -> list[str]:
    try:
        d = json.loads(path.read_text())
    except Exception as exc:  # noqa: BLE001
        return [f"{path.name}: unreadable JSON ({exc})"]
    errs: list[str] = []
    claims = d.get("claims")
    if not isinstance(claims, list) or not claims:
        errs.append(f"{path.name}: missing/empty claims list")
    elif not all(isinstance(c, dict) and "grade" in c for c in claims):
        errs.append(f"{path.name}: claim entries without grade")
    if not d.get("overall_assessment"):
        errs.append(f"{path.name}: no overall_assessment field")
    return errs


def check_lfm3(path: Path) -> list[str]:
    try:
        d = json.loads(path.read_text())
    except Exception as exc:  # noqa: BLE001
        return [f"{path.name}: unreadable JSON ({exc})"]
    errs: list[str] = []
    if d.get("verdict") not in ("SUPPORTED", "PARTIAL", "NOT SUPPORTED"):
        errs.append(f"{path.name}: verdict {d.get('verdict')!r} not in documented labels")
    if not d.get("opinion"):
        errs.append(f"{path.name}: no recorded opinion text")
    return errs


def main() -> int:
    errs: list[str] = []
    bolt = sorted(DIR.glob("*-bolt.json"))
    lfm3 = sorted(DIR.glob("*-lfm3.json"))
    for p in bolt:
        errs += check_bolt(p)
    for p in lfm3:
        errs += check_lfm3(p)
    print(f"bolt={len(bolt)} lfm3={len(lfm3)} errors={len(errs)}")
    for e in errs:
        print("ERROR", e)
    print("PARITY", "PASS" if not errs else "FAIL")
    return 0 if not errs else 1


if __name__ == "__main__":
    sys.exit(main())
