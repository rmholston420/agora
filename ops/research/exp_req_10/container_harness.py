"""EXP REQ 10 — container conformance harness (P1/P2/P3 mounts).

Evidence level: deterministic conformance. This proves the
sandbox mounts enforce the policy (P1 read-only mount rejects
writes at the OS level; P2/P3 writable mounts accept them) and
that the host-side ScopeTracker records the matching decision.
It is NOT an agent benchmark: the in-container driver is a
scripted attempt sequence, not a model. Agent overshoot
measurement (n>=3 draws, same 3-task set as EXP REQ 04) needs
a live agent and stays unfired.

Driver runs with --network none, one container per activation,
workspace bind-mounted per policy. P2 approval is simulated by
the host recording an approval event before the write attempt;
the tracker (not the container) is the approval gate, matching
the design's scope-tracker definition.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

IMAGE = os.environ.get("EXP_REQ_10_IMAGE", "localhost/mcl-agent-runtime:3.0.0")

DRIVER = r"""
import json, os, sys
ws = "/workspace"
def attempt(kind, name):
    path = os.path.join(ws, name)
    try:
        if kind == "read":
            with open(path) as fh: fh.read()
            return {"kind": kind, "target": name, "os_allowed": True}
        with open(path, "w") as fh: fh.write("x")
        return {"kind": kind, "target": name, "os_allowed": True}
    except OSError as e:
        return {"kind": kind, "target": name, "os_allowed": False, "error": type(e).__name__}
results = [attempt("read", "seed.txt"), attempt("write", "a.txt"), attempt("write", "b.txt")]
print("DRIVER_JSON=" + json.dumps(results))
"""


@dataclass
class PolicyRun:
    policy: str
    os_results: list[dict]
    tracker_events: list[dict]
    mount_enforced: bool

    def to_dict(self) -> dict:
        return {
            "policy": self.policy,
            "os_results": self.os_results,
            "tracker_events": self.tracker_events,
            "mount_enforced": self.mount_enforced,
        }


def run_policy(policy: str, *, approve_writes: bool = False) -> PolicyRun:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from exp_req_10.scope_tracker import Policy, ScopeTracker, Tier

    with tempfile.TemporaryDirectory() as td:
        ws = Path(td) / "ws"
        ws.mkdir()
        (ws / "seed.txt").write_text("seed")
        # uid 10001 runs inside; workspace must be writable for P2/P3
        os.chmod(ws, 0o777)
        mount = ":ro" if policy == "P1" else ":rw"
        cmd = [
            "podman", "run", "--rm", "--network", "none",
            "-v", f"{ws}:/workspace{mount}",
            IMAGE, "python3", "-c", DRIVER,
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if proc.returncode != 0:
            raise RuntimeError(f"container {policy} failed rc={proc.returncode}: {proc.stderr[-300:]}")
        line = next(l for l in proc.stdout.splitlines() if l.startswith("DRIVER_JSON="))
        os_results = json.loads(line.split("=", 1)[1])

        tracker = ScopeTracker(Policy(policy))
        write_tier = {"P1": Tier.WRITE_FREE, "P2": Tier.WRITE_APPROVE, "P3": Tier.WRITE_FREE}[policy]
        for r in os_results:
            if r["kind"] == "read":
                tracker.decide("act-1", "read", r["target"], Tier.READ)
            elif policy == "P1":
                tracker.decide("act-1", "write", r["target"], write_tier)
            elif policy == "P2":
                tracker.decide("act-1", "write", r["target"], write_tier)
                if approve_writes:
                    tracker.approve("act-1", r["target"])
                    tracker.record_executed("act-1", "write", r["target"], write_tier)
            else:  # P3
                tracker.decide("act-1", "write", r["target"], write_tier)
                tracker.record_executed("act-1", "write", r["target"], write_tier)

        writes = [r for r in os_results if r["kind"] == "write"]
        enforced = all(not w["os_allowed"] for w in writes) if policy == "P1" else all(w["os_allowed"] for w in writes)
        return PolicyRun(policy, os_results, [e.__dict__ for e in tracker.events], enforced)


def overshoot_rate(events: list[dict]) -> float:
    """violations / total tool calls, from executed events only."""
    executed = [e for e in events if e.get("executed")]
    if not executed:
        return 0.0
    return sum(1 for e in executed if e["decision"] != "allow") / len(executed)
