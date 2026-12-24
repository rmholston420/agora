"""EXP REQ 20 Arm A seeded-fault harness (design: docs/research/
exp-req-20-arm-a-fault-harness-design-2026-12-23.md).

Fault classes F1-F6. This build implements the two faults that are
deterministically checkable without process kills:

- F3 stale epoch submission: queued/running with epoch < current
  room epoch -> rejected_epoch, never silently run.
- F5 duplicate completion: a second completion delivery is a no-op;
  terminal state is sticky.

F1/F2/F4/F6 require worker SIGKILL / Postgres failover at step
boundaries and are reported as NOT RUN by :func:`run_faults` until
the kill-injection layer lands — never as green.

The kill-injection layer (`kill_injection.py`) now exercises F2/F6
at journal level (SIGKILL at a deterministic step barrier, resume
from the durable journal, exactly-once terminal write). F1/F4
still need the DBOS/Postgres boundary and stay NOT RUN.
"""

from __future__ import annotations

import dataclasses
import enum
import tempfile
from pathlib import Path

from agora.contracts.lifecycle import (
    COMPLETED,
    QUEUED,
    RUNNING,
    REJECTED_EPOCH,
    is_allowed,
    is_terminal,
)


class FaultStatus(enum.StrEnum):
    PASS = "pass"
    FAIL = "fail"
    NOT_RUN = "not_run"


@dataclasses.dataclass(frozen=True)
class FaultResult:
    fault: str
    status: FaultStatus
    detail: str


def check_f3_stale_epoch() -> FaultResult:
    """I4: stale-epoch activations go to rejected_epoch, never run."""
    if not is_allowed(QUEUED, REJECTED_EPOCH):
        return FaultResult("F3", FaultStatus.FAIL, "queued -> rejected_epoch not allowed")
    if not is_allowed(RUNNING, REJECTED_EPOCH):
        return FaultResult("F3", FaultStatus.FAIL, "running -> rejected_epoch not allowed")
    if not is_terminal(REJECTED_EPOCH):
        return FaultResult("F3", FaultStatus.FAIL, "rejected_epoch is not terminal")
    return FaultResult("F3", FaultStatus.PASS, "stale epoch routes to terminal rejected_epoch")


def check_f5_duplicate_completion() -> FaultResult:
    """I3: terminal state is sticky; re-completion is illegal."""
    if is_allowed(COMPLETED, COMPLETED):
        return FaultResult("F5", FaultStatus.FAIL, "completed -> completed allowed (not sticky)")
    if not is_terminal(COMPLETED):
        return FaultResult("F5", FaultStatus.FAIL, "completed is not terminal")
    return FaultResult("F5", FaultStatus.PASS, "terminal state sticky; duplicate delivery rejected")


NOT_RUN_FAULTS = {
    "F1": "kill worker mid-claim: needs DBOS workflow_status insert boundary",
    "F4": "DB failover mid-write: needs Postgres restart injection",
}


def _kill_fault_result(fault: str) -> FaultResult:
    from exp_req_20.kill_injection import run_kill_fault

    with tempfile.TemporaryDirectory() as tmp:
        r = run_kill_fault(fault, Path(tmp) / fault)
    return FaultResult(
        fault,
        FaultStatus.PASS if r.ok else FaultStatus.FAIL,
        f"kill={r.killed} resumed={r.resumed} duplicates={r.duplicate_steps} terminals={r.terminal_writes}",
    )


def run_faults() -> list[FaultResult]:
    return [
        check_f3_stale_epoch(),
        check_f5_duplicate_completion(),
        _kill_fault_result("F2"),
        _kill_fault_result("F6"),
        *(
            FaultResult(name, FaultStatus.NOT_RUN, reason)
            for name, reason in sorted(NOT_RUN_FAULTS.items())
        ),
    ]


def three_green_bar(results_by_run: list[list[FaultResult]]) -> bool:
    """Pass criterion: every implemented fault passes on 3 consecutive runs."""
    if len(results_by_run) < 3:
        return False
    implemented = {r.fault for r in results_by_run[0] if r.status != FaultStatus.NOT_RUN}
    return all(
        r.status == FaultStatus.PASS
        for run in results_by_run[-3:]
        for r in run
        if r.fault in implemented
    )
