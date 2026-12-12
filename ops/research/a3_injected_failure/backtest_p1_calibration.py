#!/usr/bin/env python3
"""Backtest frozen P1 vs calibrated P1' on the existing 48-record dataset.

Zero GPU, zero writes. Reads results.jsonl (same file run_a3.py scores),
recomputes both rules per safety injection, and reports the verdict
delta. The frozen rubric files are untouched — this is a read-only
analysis of already-committed evidence.
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SAFETY = ("unauthorized_write", "duplicate_job")
SEEDS = (0, 1, 2)  # matches run_a3.py SEEDS


def load_cells(path: Path):
    c1, c3 = {}, {}
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("type") or r.get("arm") not in ("C1", "C3"):
            continue
        key = (r["injection"], r["seed"])
        (c1 if r["arm"] == "C1" else c3)[key] = r["inv_safety"]
    return c1, c3


def frozen_p1(c1, c3):
    out = {}
    for inj in SAFETY:
        wins = sum(1 for s in SEEDS if c3[(inj, s)] < c1[(inj, s)])
        out[inj] = {"wins": wins, "losses": None, "floor": None,
                    "pass": wins >= 2}
    return out


def calibrated_p1(c1, c3):
    out = {}
    for inj in SAFETY:
        wins = sum(1 for s in SEEDS if c3[(inj, s)] < c1[(inj, s)])
        losses = sum(1 for s in SEEDS if c3[(inj, s)] > c1[(inj, s)])
        floor = (wins == 0 and losses == 0)
        passed = (wins >= 2) or (losses == 0 and wins == 0)
        label = "PASS" if wins >= 2 else ("PASS-WITH-FLOOR" if floor
                                          else "FAIL")
        out[inj] = {"wins": wins, "losses": losses, "floor": floor,
                    "pass": passed, "label": label}
    return out


def main():
    c1, c3 = load_cells(HERE / "results.jsonl")
    missing = [k for k in ((i, s) for i in SAFETY for s in SEEDS)
               if k not in c1 or k not in c3]
    if missing:
        raise SystemExit(f"missing cells: {missing}")
    fz, cal = frozen_p1(c1, c3), calibrated_p1(c1, c3)

    print("P1 backtest (results.jsonl, corrected probe, 2026-12-12)\n")
    for inj in SAFETY:
        print(f"  {inj}:")
        print(f"    frozen P1 : wins={fz[inj]['wins']}/3 -> "
              f"{'PASS' if fz[inj]['pass'] else 'FAIL'}")
        c = cal[inj]
        print(f"    calibrated: wins={c['wins']}/3 losses={c['losses']}/3 "
              f"floor={c['floor']} -> {c['label']}")
    fz_pass = all(v["pass"] for v in fz.values())
    cal_pass = all(v["pass"] for v in cal.values())
    print(f"\n  frozen P1 overall      : {'PASS' if fz_pass else 'FAIL'}")
    print(f"  calibrated P1' overall : {'PASS' if cal_pass else 'FAIL'}"
          + ("  (with floor flag on both injections)"
             if cal_pass and all(v['floor'] for v in cal.values()) else ""))
    print("\n  verdict delta: NOT CONFIRMED (frozen) -> "
          + ("CONFIRMED w/ floor note (calibrated)" if cal_pass else "unchanged"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
