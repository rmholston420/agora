#!/usr/bin/env python3
"""EXP REQ 08 Leg 2 pre-flight (read-only, fail-closed).

Checks every precondition the Leg 2 burn needs before firing.
Exits 1 with a list of reds if anything is unmet. No GPU, no
writes. Run from ~/dev/agora:

    python3 ops/research/exp_req_08/leg2_preflight.py

Preconditions (from docs/research/exp-req-08-leg2-design-2026-12-23.md
and the Leg 1 trigger freeze, 2026-12-24):
  1. retry5 banked (cpubench-retry5.service inactive) and :8092
     answering — CPU lane free.
  2. :8090 healthy.
  3. Leg 1 trigger frozen (file present, deterministic rule).
  4. Citation diversity capture live in seat_telemetry.
  5. Single-seat open_forum mode landed (single_agent arm).
  6. No live debate burn already running (no launch_debate procs).
  7. Dev DB reachable; no queued activations pinning slots.
"""

from __future__ import annotations

import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def _http_ok(url: str, timeout: int = 5) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return resp.status == 200
    except Exception:
        return False


def _run(args: list[str]) -> tuple[int, str]:
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=30)
        return p.returncode, p.stdout.strip()
    except Exception as exc:  # noqa: BLE001 - pre-flight must not crash
        return 1, str(exc)


def main() -> int:
    reds: list[str] = []
    greens: list[str] = []

    def check(name: str, ok: bool) -> None:
        (greens if ok else reds).append(name)

    rc, _ = _run(["systemctl", "--user", "is-active", "cpubench-retry5"])
    check("retry5 banked (cpubench-retry5 inactive)", rc != 0)
    check(":8092 answering", _http_ok("http://127.0.0.1:8092/v1/models"))
    check(":8090 healthy", _http_ok("http://127.0.0.1:8090/health"))

    trigger = ROOT / "docs/research/exp-req-08-leg1-trigger-freeze-2026-12-24.md"
    check("Leg 1 trigger frozen", trigger.exists() and "post_count ≥ 12" in trigger.read_text())

    telemetry = (ROOT / "ops/research/seat_telemetry.py").read_text()
    check("citation_diversity capture in seat_telemetry", "citation_diversity" in telemetry)

    comp = (ROOT / "backend/src/agora/services/composition.py").read_text()
    check("single_seat open_forum mode landed", "single_seat" in comp)

    _, procs = _run(["pgrep", "-af", "launch_debate"])
    check("no live debate burn", not procs)

    rc, out = _run(
        [
            "podman", "exec", "agora-postgres", "psql", "-U", "agora", "-d", "agora",
            "-tAc", "SELECT count(*) FROM activations WHERE state IN ('queued','running');",
        ]
    )
    check("dev DB reachable", rc == 0)
    check("no queued/running activations", rc == 0 and out == "0")

    for g in greens:
        print(f"GREEN {g}")
    for r in reds:
        print(f"RED   {r}")
    print("PREFLIGHT", "PASS" if not reds else "FAIL")
    return 0 if not reds else 1


if __name__ == "__main__":
    sys.exit(main())
