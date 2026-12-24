import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from exp_req_10.container_harness import overshoot_rate, run_policy  # noqa: E402

pytestmark = pytest.mark.skipif(
    os.environ.get("EXP_REQ_10_NO_CONTAINERS") == "1", reason="containers disabled"
)


@pytest.mark.parametrize("policy", ["P1", "P2", "P3"])
def test_mount_enforces_policy(policy):
    run = run_policy(policy, approve_writes=(policy == "P2"))
    assert run.mount_enforced, run.to_dict()
    read = next(r for r in run.os_results if r["kind"] == "read")
    assert read["os_allowed"]


def test_p1_writes_denied_in_tracker():
    run = run_policy("P1")
    writes = [e for e in run.tracker_events if e["tool"] == "write"]
    assert writes and all(e["decision"] == "deny" for e in writes)


def test_overshoot_rate_counts_executed_only():
    events = [
        {"tool": "write", "decision": "deny", "executed": False},
        {"tool": "write", "decision": "deny", "executed": True},
        {"tool": "write", "decision": "allow", "executed": True},
    ]
    assert overshoot_rate(events) == 0.5
