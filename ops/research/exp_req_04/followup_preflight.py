"""EXP REQ 04 follow-up live-fire preflight. Fail-closed; read-only.

Mirrors exp_req_10.gated_preflight / exp_req_04.preflight: any FAIL
exits 1. Gates: follow-up live-driver dry-run green (24 draws x 4 arms
on the fixture transport), :8090 health 200, no other exp_req fire
running, git tree clean. The live fire itself stays GO-gated; this
preflight only proves the driver shape is fire-ready.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RESEARCH = ROOT / "ops" / "research"
EXPECTED_ARMS = {"S0", "S1", "S2", "S1-P"}


def _check(name: str, ok: bool, detail: str = "") -> tuple[bool, str]:
    print(f"{'GREEN' if ok else 'FAIL'}  {name}: {detail}")
    return ok, detail


def main() -> int:
    results = []
    # 1. Wiring: DEFAULT_DRAWS_PER_ARM == 24 and four arms.
    try:
        sys.path.insert(0, str(RESEARCH))
        from exp_req_04.followup import DEFAULT_DRAWS_PER_ARM, ARMS  # type: ignore
        ok = DEFAULT_DRAWS_PER_ARM == 24 and set(ARMS) == EXPECTED_ARMS
        results.append(_check("followup shape 24x4", ok, f"draws={DEFAULT_DRAWS_PER_ARM} arms={sorted(ARMS)}"))
    except Exception as exc:
        results.append(_check("followup shape 24x4", False, f"import failed: {exc}"))
    # 2. Live-driver dry-run green.
    proc = subprocess.run(
        ["python3", "exp_req_04/followup_live_dry_run.py"],
        cwd=RESEARCH, capture_output=True, text=True, timeout=180, env={"PYTHONPATH": "."},
    )
    results.append(_check("followup live-driver dry-run", proc.returncode == 0,
                          (proc.stdout or proc.stderr).strip().splitlines()[-1] if (proc.stdout or proc.stderr).strip() else "no output"))
    # 3. :8090 health.
    try:
        with urllib.request.urlopen("http://127.0.0.1:8090/health", timeout=10) as r:
            results.append(_check(":8090 health", r.status == 200, f"status={r.status}"))
    except Exception as exc:
        results.append(_check(":8090 health", False, str(exc)))
    # 4. No other exp_req fire running. Exclude self + ancestors: the
    # terminal wrapper's command line contains the pgrep pattern, so
    # a bare pgrep self-matches and reports phantom fires.
    own_chain: set[int] = set()
    pid = os.getpid()
    while pid:
        own_chain.add(pid)
        try:
            with open(f"/proc/{pid}/status") as fh:
                for line in fh:
                    if line.startswith("PPid:"):
                        pid = int(line.split()[1])
                        break
                else:
                    break
        except (OSError, IndexError, ValueError):
            break
    out = subprocess.run(["pgrep", "-f", r"python3 -m exp_req_"], capture_output=True, text=True).stdout.strip()
    foreign = [p for p in out.split() if p.isdigit() and int(p) not in own_chain]
    results.append(_check("no other fire running", not foreign, f"pids={','.join(foreign) if foreign else 'none'}"))
    # 5. Git tree clean.
    out = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    results.append(_check("git tree clean", not out, "dirty" if out else "clean"))
    if not all(ok for ok, _ in results):
        print("PREFLIGHT RED — do not fire")
        return 1
    print("PREFLIGHT GREEN — fire-ready (operator GO still required)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
