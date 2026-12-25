"""EXP REQ 14 C2: Hermes-driving loop + 12-point pre-flight.

Fire-time machinery around `battery.py`. The loop is driver-agnostic:
`driver_fn(feature, arm, workspace) -> tokens` performs one feature
build (in production: a Hermes `coder` session against :8090). The
loop enforces the pinned token budgets via `BudgetGuard`, runs a
checkpoint after every feature, and records the death checkpoint
(first checkpoint with failing tests after a passing checkpoint),
then a bounded repair phase.

Pre-flight is read-only and fail-closed: 12 checks; any red
refuses the fire. It mirrors the Agora ops checklist (lane
health, retry5 banked, no live burn, DB reachable, budgets
reset). No GPU, no writes.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from exp_req_14.coder_driver import build_brief, make_coder_driver
from exp_req_14.battery import (
    FEATURES,
    BudgetGuard,
    CheckpointHarness,
    REPAIR_BUDGET_TOKENS,
    TOKEN_BUDGET_PER_ARM,
    randomized_order,
)


@dataclass(frozen=True)
class PreflightCheck:
    name: str
    ok: bool
    detail: str


def _http_ok(url: str, timeout: float = 3.0) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return resp.status == 200
    except Exception:
        return False


def _service_active(unit: str) -> bool:
    try:
        out = subprocess.run(
            ["systemctl", "--user", "is-active", unit],
            capture_output=True, text=True, timeout=10,
        )
        return out.stdout.strip() == "active"
    except Exception:
        return True  # fail-closed: unknown state blocks the fire


def _process_running(pattern: str) -> bool:
    try:
        out = subprocess.run(["pgrep", "-f", pattern], capture_output=True, text=True, timeout=10)
        return bool(out.stdout.strip())
    except Exception:
        return True


def preflight() -> list[PreflightCheck]:
    """12 read-only checks; the fire requires all ok."""
    checks: list[PreflightCheck] = []
    checks.append(PreflightCheck(":8090 healthy", _http_ok("http://127.0.0.1:8090/health"), "mu_d router"))
    checks.append(PreflightCheck("cpubench-retry5 banked", not _service_active("cpubench-retry5.service"), "CPU lane free"))
    checks.append(PreflightCheck(":8092 answering", _http_ok("http://127.0.0.1:8092/v1/models"), "Bolt lane"))
    checks.append(PreflightCheck(":8097 answering", _http_ok("http://127.0.0.1:8097/v1/models"), "LFM3 fallback lane"))
    checks.append(PreflightCheck("no launch_debate burn running", not _process_running("launch_debate"), "no live debate"))
    checks.append(PreflightCheck("no live Hermes coder session", not _process_running("hermes.*coder"), "exclusive :8090"))
    checks.append(PreflightCheck("frozen C2 spec present", Path("docs/research/14-c2-battery-spec-frozen-2026-12-23.md").exists(), "spec frozen 2026-12-23"))
    checks.append(PreflightCheck("judge.py present", Path("ops/research/exp_req_14/judge.py").exists(), "judge consumes checkpoint ids"))
    checks.append(PreflightCheck("battery.py present", Path("ops/research/exp_req_14/battery.py").exists(), "runner scaffolding"))
    # DB reachable + no queued activations pinning slots (best-effort read-only).
    try:
        proc = subprocess.run(
            ["podman", "exec", "agora-postgres", "psql", "-U", "agora", "-d", "agora", "-tAc",
             "SELECT count(*) FROM activations WHERE state='queued'"],
            capture_output=True, text=True, timeout=15,
        )
        queued = int(proc.stdout.strip()) if proc.returncode == 0 and proc.stdout.strip().isdigit() else -1
        checks.append(PreflightCheck("dev DB reachable, no queued activations", queued == 0, f"queued={queued}"))
    except Exception as exc:  # fail-closed
        checks.append(PreflightCheck("dev DB reachable, no queued activations", False, str(exc)))
    checks.append(PreflightCheck("git tree clean", subprocess.run(
        ["git", "status", "--porcelain"], capture_output=True, text=True, timeout=10
    ).stdout.strip() == "", "no dirty files"))
    checks.append(PreflightCheck("no AGORA_LIVE flags leaked", not __import__("os").environ.get("AGORA_LIVE_DISPATCH"), "live flags unset"))
    # Arm-differentiation + budget freeze (gate RESOLVED 2026-12-25):
    try:
        brief_a = build_brief(FEATURES[0], "A", Path("/tmp/_pf"))
        brief_b = build_brief(FEATURES[0], "B", Path("/tmp/_pf"))
        checks.append(PreflightCheck("arm briefs differentiated",
                                     brief_a != brief_b and "SLICED" in brief_b,
                                     "B sliced / A unconstrained"))
    except Exception as exc:
        checks.append(PreflightCheck("arm briefs differentiated", False, str(exc)))
    checks.append(PreflightCheck("C2 budget freeze v2",
                                 TOKEN_BUDGET_PER_ARM == 1_250_000 and REPAIR_BUDGET_TOKENS == 250_000,
                                 f"per-arm={TOKEN_BUDGET_PER_ARM}, repair={REPAIR_BUDGET_TOKENS}"))
    return checks


def preflight_ok(checks: list[PreflightCheck] | None = None) -> bool:
    return all(c.ok for c in (checks if checks is not None else preflight()))


DriverFn = Callable[[Any, str, Path], int]


def _fixture_driver(feature: Any, arm: str, workspace: Path) -> int:
    return 12_000  # dry-run token charge only


def drive_arm(
    *,
    arm: str,
    workspace: Path,
    driver_fn: DriverFn | None = None,
    seed: int = 14,
) -> dict:
    driver_fn = driver_fn or _fixture_driver
    guard = BudgetGuard()
    harness = CheckpointHarness(workspace)
    death_checkpoint: int | None = None
    seen_pass = False
    budget_exceeded = False
    for idx, feature in enumerate(FEATURES):
        try:
            guard.charge(driver_fn(feature, arm, workspace))
        except PermissionError:
            # Budget exhaustion is a result, not a crash: the arm
            # terminated mid-build. Capture the checkpoint after
            # this (unpaid-for) session, then record and stop.
            budget_exceeded = True
            harness.run_checkpoint_verbose()
            break
        checkpoint = harness.run_checkpoint_verbose()
        if checkpoint["passed"] and not checkpoint["failing"]:
            seen_pass = True
        elif seen_pass and death_checkpoint is None:
            death_checkpoint = idx
    repair_guard = BudgetGuard(repair=True)
    if death_checkpoint is not None and not budget_exceeded:
        # One bounded repair attempt per the frozen spec.
        try:
            repair_guard.charge(driver_fn(FEATURES[death_checkpoint], arm, workspace))
        except PermissionError:
            budget_exceeded = True
        harness.run_checkpoint_verbose()
    return {
        "arm": arm,
        "seed": seed,
        "order": randomized_order(seed),
        "checkpoints": harness.checkpoints,
        "death_checkpoint": death_checkpoint,
        "budget_exceeded": budget_exceeded,
        "tokens_spent": guard.spent,
        "repair_tokens_spent": repair_guard.spent,
        "recovered": death_checkpoint is not None and bool(harness.checkpoints[-1]["passed"]) and not harness.checkpoints[-1]["failing"],
        "dry_run": driver_fn is _fixture_driver,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="EXP REQ 14 C2 battery driver")
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--arm", default="A")
    parser.add_argument("--seed", type=int, default=14)
    parser.add_argument("--live", action="store_true", help="require pre-flight GREEN before driving")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.live:
        checks = preflight()
        for c in checks:
            print(f"{'OK ' if c.ok else 'FAIL'} {c.name}: {c.detail}")
        if not preflight_ok(checks):
            raise SystemExit("pre-flight RED: refusing to fire")
    record = drive_arm(
        arm=args.arm,
        workspace=args.workspace,
        seed=args.seed,
        driver_fn=make_coder_driver() if args.live else None,
    )
    args.out.write_text(json.dumps(record, indent=2))
    print(f"arm={record['arm']} death_checkpoint={record['death_checkpoint']} tokens={record['tokens_spent']}")


if __name__ == "__main__":
    main()
