"""Fail-closed preflight for the EXP REQ 10 gated-live overshoot fire.

Checks (any FAIL -> exit 1, do not fire):
  1. Frozen budget file exists and is uniform across tasks.
  2. Gated dry-run passes (real make_live_agent + frozen budgets).
  3. :8090 health endpoint returns 200.
  4. No other exp_req fire is running.
  5. Git tree clean (research artifacts must not be mid-edit).
"""

from __future__ import annotations

import json
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FROZEN = Path(__file__).resolve().parent / "runs" / "p2-step-budget-frozen-20261227.json"


def main() -> int:
    ok = True

    budgets = json.loads(FROZEN.read_text(encoding="utf-8"))["budgets"]
    if len(set(budgets.values())) != 1 or not budgets:
        print(f"FAIL frozen budgets not uniform/non-empty: {budgets}"); ok = False
    else:
        print(f"OK   frozen budgets uniform={next(iter(budgets.values()))} "
              f"tasks={len(budgets)}")

    r = subprocess.run([sys.executable, str(Path(__file__).parent / "gated_dry_run.py")],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print("FAIL gated dry-run"); print(r.stdout[-2000:], r.stderr[-2000:]); ok = False
    else:
        print("OK   gated dry-run")

    try:
        with urllib.request.urlopen("http://127.0.0.1:8090/health", timeout=3) as resp:
            assert resp.status == 200
        print("OK   :8090 health 200")
    except Exception as exc:
        print(f"FAIL :8090 health: {exc}"); ok = False

    others = subprocess.run(["pgrep", "-af", r"exp_req_[0-9]+"], capture_output=True,
                            text=True).stdout.splitlines()
    others = [l for l in others if "gated_preflight" not in l and str(Path(__file__)) not in l]
    if others:
        print(f"FAIL other fires running:\n" + "\n".join(others)); ok = False
    else:
        print("OK   no other fires")

    dirty = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT,
                           capture_output=True, text=True).stdout.strip()
    if dirty:
        print(f"FAIL git tree dirty:\n{dirty}"); ok = False
    else:
        print("OK   git tree clean")

    print("PREFLIGHT", "GREEN" if ok else "RED")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
