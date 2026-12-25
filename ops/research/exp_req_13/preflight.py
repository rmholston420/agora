"""EXP REQ 13 live-burn pre-flight. Fail-closed: any red check
blocks the burn. Read-only; safe to run while another burn rides
:8090 (it will report the slot busy, which is the point).

Checks: :8090 health, no other live burn on the slot, harness and
trace-import present, judge wired into burn_driver, git tree
clean, no leaked AGORA_LIVE flags, global_social day budget reset
(best-effort, read-only via the dev DB container; fail-closed on
unreadable state).
"""
from __future__ import annotations

import json
import subprocess
import urllib.request
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


@dataclass
class Check:
    name: str
    ok: bool
    detail: str = ""


def _http_ok(url: str, timeout: float = 10.0) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return resp.status == 200
    except Exception:
        return False


def _process_running(pattern: str) -> bool:
    try:
        out = subprocess.run(["pgrep", "-f", pattern], capture_output=True, text=True,
                             timeout=10).stdout.strip()
        return bool(out)
    except Exception:
        return True  # fail-closed on probe failure


def _day_budget_reset() -> tuple[bool, str]:
    try:
        proc = subprocess.run(
            ["podman", "exec", "agora-postgres", "psql", "-U", "agora", "-d", "agora",
             "-tAc",
             "SELECT coalesce(sum((spent::jsonb->>'tokens')::bigint), 0) FROM "
             "resource_budget_scopes WHERE scope_type='global_social' "
             "AND window_start::date = CURRENT_DATE"],
            capture_output=True, text=True, timeout=15)
        if proc.returncode != 0 or not proc.stdout.strip().isdigit():
            return False, "budget unreadable (fail-closed)"
        spent = int(proc.stdout.strip())
        return spent == 0, f"global_social spent today={spent}"
    except Exception as exc:
        return False, f"budget probe failed: {exc}"


def preflight() -> list[Check]:
    checks = [
        Check(":8090 healthy", _http_ok("http://127.0.0.1:8090/health"), "mu_d router"),
        Check("no replication_fire running", not _process_running("exp_req_08.replication_fire"),
              "slot exclusive"),
        Check("no launch_debate burn running", not _process_running("launch_debate"),
              "no live debate"),
        Check("hermes_harness present", (ROOT / "ops/research/exp_req_13/hermes_harness.py").exists()),
        Check("trace_import present", (ROOT / "ops/research/exp_req_13/trace_import.py").exists()),
    ]
    driver = ROOT / "ops/research/exp_req_13/burn_driver.py"
    checks.append(Check("judge wired into burn_driver",
                        driver.exists() and "build_task_records(events)" in driver.read_text()
                        and "judge_report.json" in driver.read_text(),
                        "wired 2026-12-25"))
    try:
        dirty = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain"],
                               capture_output=True, text=True, timeout=10).stdout.strip()
        checks.append(Check("git tree clean", dirty == "", "no dirty files"))
    except Exception:
        checks.append(Check("git tree clean", False, "git probe failed"))
    import os
    checks.append(Check("no AGORA_LIVE flags leaked",
                        not (os.environ.get("AGORA_LIVE") or os.environ.get("AGORA_LIVE_DISPATCH")
                             or os.environ.get("AGORA_LIVE_AUTH")), "live flags unset"))
    ok, detail = _day_budget_reset()
    checks.append(Check("global_social day budget reset", ok, detail))
    return checks


def main(argv: list[str] | None = None) -> int:
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    checks = preflight()
    if args.json:
        print(json.dumps([{"name": c.name, "ok": c.ok, "detail": c.detail} for c in checks], indent=2))
    else:
        for c in checks:
            print(f"{'GREEN' if c.ok else 'RED   '}  {c.name} — {c.detail}")
    return 0 if all(c.ok for c in checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
