"""EXP REQ 20 Arm A — seeded-fault harness core (zero-GPU, pure).

Design: docs/research/exp-req-20-arm-a-fault-harness-design-2026-12-23.md.
This module is the deterministic part only: the seeded fault schedule,
the expected-outcome oracle for each fault class, and the pass rule
(all six faults green on 3 consecutive seeded runs — a flake is a
finding). The fire-time runner spawns worker + scratch Postgres/DBOS,
injects at deterministic step boundaries, and feeds observed outcomes
into `evaluate_run`. No worker, Postgres, or GPU is touched here.
"""

from __future__ import annotations

import random
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

FAULTS: dict[str, dict] = {
    "F1": {
        "name": "kill worker mid-claim",
        "invariants": ("I1", "I2"),
        "expected": "orphan claim recovered or activation requeued; no double-owner",
    },
    "F2": {
        "name": "kill worker mid-execution",
        "invariants": ("I5",),
        "expected": "completed activation may replay; idempotent via stable op identity",
    },
    "F3": {
        "name": "stale epoch submission",
        "invariants": ("I4",),
        "expected": "rejected_epoch, never silently run",
    },
    "F4": {
        "name": "DB failover mid-write",
        "invariants": ("I1",),
        "expected": "exactly one workflow_status row per activation",
    },
    "F5": {
        "name": "duplicate completion",
        "invariants": ("I3",),
        "expected": "second delivery is a no-op; terminal state sticky",
    },
    "F6": {
        "name": "crash before terminal write",
        "invariants": ("I3", "I5"),
        "expected": "activation resumes from last durable step, completes once",
    },
}

CONSECUTIVE_RUNS_REQUIRED = 3


def build_schedule(seed: int) -> list[str]:
    """Seeded fault order: all six faults, shuffled deterministically."""
    order = list(FAULTS)
    random.Random(seed).shuffle(order)
    return order


@dataclass(frozen=True)
class FaultOutcome:
    fault: str
    passed: bool
    observed: str = ""


def evaluate_run(
    outcomes: Iterable[FaultOutcome],
) -> dict[str, object]:
    """Score one seeded run. Missing faults count as failures."""
    by_fault = {o.fault: o for o in outcomes}
    missing = sorted(set(FAULTS) - set(by_fault))
    failed = sorted(f for f, o in by_fault.items() if not o.passed)
    return {
        "passed": not missing and not failed,
        "missing": missing,
        "failed": failed,
        "faults": sorted(by_fault),
    }


def evaluate_series(runs: Iterable[Mapping[str, object]]) -> dict[str, object]:
    """Pass iff the last CONSECUTIVE_RUNS_REQUIRED runs are all green.

    A flake is a finding: a single failed run resets the streak.
    """
    results = list(runs)
    streak = 0
    for result in reversed(results):
        if result.get("passed"):
            streak += 1
        else:
            break
    return {
        "passed": streak >= CONSECUTIVE_RUNS_REQUIRED,
        "streak": streak,
        "runs_evaluated": len(results),
        "required_consecutive": CONSECUTIVE_RUNS_REQUIRED,
    }
