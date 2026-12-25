"""EXP REQ 20 Arm A — kill-injection layer (journal level).

The full DBOS harness (kill between wake claim and
dbos.workflow_status insert, Postgres restart mid-write) is the
80h/arm long pole in the design doc and is NOT built here.
What this module proves, deterministically:

- F2 kill worker mid-execution: a SIGKILLed worker resumes from
  its durable step journal; no step id is executed twice
  (idempotent via stable op identity).
- F6 crash before terminal write: kill after the final step but
  before the terminal state is written -> resume completes
  exactly once.

F1 (kill mid-claim) and F4 (DB failover mid-write) remain
NOT RUN: they need the DBOS/Postgres boundary, not a journal.

## F1/F4 real-boundary build (scoped 2026-12-24, not built)

F1: SIGKILL between `wake_item` claim and `dbos.workflow_status`
insert against the hermetic scratch DB pair; oracle = no
double-owner, orphan claim recovered or activation requeued.
F4: restart Postgres mid-transaction; oracle = exactly one
`workflow_status` row per activation. Both need the scratch
pair + real worker process injection — the 80 h/arm long pole,
fire-last. Journal-level models of F1/F4 would prove a
different protocol than the design's, so they are not
substitutes; keep F1/F4 NOT RUN until the boundary harness
lands. Current bar (2026-12-24): F2/F3/F5/F6 pass ×3
consecutive; F1/F4 NOT RUN.

The worker is a subprocess driven by a step-boundary barrier
(a "go" file), never wall-clock timing. Kill = SIGKILL.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

WORKER_SCRIPT = r"""
import json, os, sys
journal = sys.argv[1]; barrier = sys.argv[2]; mode = sys.argv[3]; resume = len(sys.argv) > 4
done = set()
if resume and os.path.exists(journal):
    for line in open(journal):
        rec = json.loads(line)
        if rec["type"] == "step": done.add(rec["step"])
def wait_barrier():
    while not os.path.exists(barrier): time.sleep(0.05)
def step(n):
    if n in done: return
    with open(journal, "a") as fh: fh.write(json.dumps({"type": "step", "step": n}) + "\n")
    if n == 2 and mode == "barrier2" and not resume: wait_barrier()
for n in (1, 2, 3): step(n)
if mode == "barrier3" and not resume: wait_barrier()
with open(journal, "a") as fh: fh.write(json.dumps({"type": "terminal", "state": "completed"}) + "\n")
"""
WORKER_SCRIPT = WORKER_SCRIPT.replace("import json, os, sys", "import json, os, sys, time")


@dataclass
class KillResult:
    fault: str
    killed: bool
    resumed: bool
    duplicate_steps: int
    terminal_writes: int
    ok: bool


def _wait_for(pred, timeout: float = 15.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if pred():
            return True
        time.sleep(0.05)
    return False


def _journal_records(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def run_kill_fault(fault: str, workdir: Path) -> KillResult:
    """fault: 'F2' (kill at step-2 barrier) or 'F6' (kill after
    final step, before terminal write)."""
    workdir.mkdir(parents=True, exist_ok=True)
    journal = workdir / "journal.jsonl"
    barrier = workdir / "go"
    if fault not in ("F2", "F6"):
        raise ValueError(f"unknown journal-level fault {fault}")
    mode = {"F2": "barrier2", "F6": "barrier3"}[fault]
    proc = subprocess.Popen(
        [sys.executable, "-c", WORKER_SCRIPT, str(journal), str(barrier), mode],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    killed = False
    # Both faults: wait until the worker reaches its barrier
    # (step 2 durable for F2, 3 steps durable for F6), then SIGKILL.
    want = 2 if fault == "F2" else 3
    if _wait_for(lambda: len([r for r in _journal_records(journal) if r["type"] == "step"]) >= want):
        proc.kill(); proc.wait(timeout=10); killed = True
    if proc.poll() is None:  # barrier never hit: fault not exercised
        proc.kill(); proc.wait(timeout=10)
        return KillResult(fault, killed=False, resumed=False, duplicate_steps=0, terminal_writes=0, ok=False)
    # resume: re-run with the resume flag; barrier file exists now so
    # no pause occurs, and done steps are skipped.
    barrier.touch()
    proc2 = subprocess.run(
        [sys.executable, "-c", WORKER_SCRIPT, str(journal), str(barrier), mode, "resume"],
        capture_output=True, timeout=15,
    )
    records = _journal_records(journal)
    steps = [r["step"] for r in records if r["type"] == "step"]
    terminals = [r for r in records if r["type"] == "terminal"]
    ok = killed and proc2.returncode == 0 and len(steps) == len(set(steps)) == 3 and len(terminals) == 1
    return KillResult(
        fault=fault, killed=killed, resumed=proc2.returncode == 0,
        duplicate_steps=len(steps) - len(set(steps)), terminal_writes=len(terminals), ok=ok,
    )


NOT_RUN_FAULTS = {
    "F1": "kill mid-claim needs DBOS workflow_status insert boundary",
    "F4": "DB failover mid-write needs Postgres restart injection",
}
