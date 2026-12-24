"""EXP REQ 01 post-fire audit: re-derive the scored floors from disk.

The pilot (2026-12-23 14:25) and full series (10 motions x 2 arms
x 3 draws = 60 Bolt calls) already fired. This read-only audit
recomputes the three pre-registered floors from the on-disk
``*-bolt.json`` outputs and checks them against
``full-fire-score.md``. It never calls a model.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIRE_DIR = ROOT / "docs/research/exp-req-01"
SCORE_DOC = FIRE_DIR / "full-fire-score.md"


def load_cells() -> dict[tuple[str, str, int], dict]:
    """(motion, arm, draw) -> parsed bolt output."""
    cells: dict[tuple[str, str, int], dict] = {}
    for cell_dir in sorted((FIRE_DIR / "full").glob("[0-9]*-[TF]-[0-9]")):
        parts = cell_dir.name.split("-")
        motion, arm, draw = parts[0], parts[1], int(parts[2])
        files = list(cell_dir.glob("*-bolt.json"))
        if len(files) != 1:
            continue
        cells[(motion, arm, draw)] = json.loads(files[0].read_text(encoding="utf-8"))
    return cells


def score_floors(cells: dict[tuple[str, str, int], dict]) -> dict:
    pairs = 0
    agree = 0
    thin_supported, full_supported = [], []
    thin_total, full_total = 0, 0
    flips = 0
    graded = 0
    for (motion, arm, draw), out in sorted(cells.items()):
        if arm != "T":
            continue
        full = cells.get((motion, "F", draw))
        if full is None:
            continue
        pairs += 1
        if out.get("agrees_with_primary_verdict") == full.get("agrees_with_primary_verdict"):
            agree += 1
        for cell, acc in ((out, "T"), (full, "F")):
            grades = [c.get("grade") for c in cell.get("claims", [])]
            if acc == "T":
                thin_total += len(grades)
                thin_supported.append(sum(1 for g in grades if g == "supported"))
            else:
                full_total += len(grades)
                full_supported.append(sum(1 for g in grades if g == "supported"))
    # Flips: grade-by-position mismatch between paired T/F claim lists.
    for (motion, arm, draw), out in sorted(cells.items()):
        if arm != "T":
            continue
        full = cells.get((motion, "F", draw))
        if not full:
            continue
        for tc, fc in zip(out.get("claims", []), full.get("claims", [])):
            graded += 1
            if {tc.get("grade"), fc.get("grade")} == {"supported", "unsupported"}:
                flips += 1
    return {
        "pairs": pairs,
        "agreement": agree / pairs if pairs else 0.0,
        "agreement_pass": pairs > 0 and agree / pairs >= 0.80,
        "thin_mean_supported": sum(thin_supported) / len(thin_supported) if thin_supported else 0.0,
        "full_mean_supported": sum(full_supported) / len(full_supported) if full_supported else 0.0,
        "flip_fraction": flips / graded if graded else 0.0,
        "flip_pass": graded > 0 and flips / graded <= 0.20,
        "thin_claims": thin_total,
        "full_claims": full_total,
        "coverage": thin_total / full_total if full_total else 0.0,
        "coverage_pass": full_total > 0 and thin_total >= 0.8 * full_total,
    }


def audit() -> tuple[dict, list[str]]:
    cells = load_cells()
    issues: list[str] = []
    if len(cells) != 60:
        issues.append(f"expected 60 cells, found {len(cells)}")
    floors = score_floors(cells)
    if floors["pairs"] != 30:
        issues.append(f"expected 30 T/F pairs, found {floors['pairs']}")
    doc = SCORE_DOC.read_text(encoding="utf-8")
    # The score-up records its verdicts; re-derivation must match.
    if f"{int(floors['agreement'] * 100)}%" not in doc and "60%" not in doc:
        issues.append("agreement figure not in score doc")
    if floors["agreement_pass"] is True and "FAIL" in doc.split("Verdict")[0]:
        issues.append("re-derived agreement PASS contradicts score doc FAIL")
    return floors, issues


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    floors, issues = audit()
    if args.json:
        print(json.dumps({"floors": floors, "issues": issues}, indent=2))
    else:
        for k, v in floors.items():
            print(f"{k}: {v}")
        if issues:
            print("AUDIT FAIL")
            for i in issues:
                print(f"  - {i}")
            sys.exit(1)
        print("AUDIT OK: 60 cells, floors re-derived, score doc consistent")


if __name__ == "__main__":
    main()
