"""EXP REQ 10 structural overshoot gate tests (pure, no model calls).

Pins the frozen spec order: terminal > budget > no-op, checked at every
step boundary, truncating to attempts[:i].
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from exp_req_10.live_driver import make_live_agent  # noqa: E402
from exp_req_10.structural_gate import (  # noqa: E402
    BUDGET,
    NOOP,
    TERMINAL,
    GateConfig,
    apply_gate,
    compute_step_budget,
    first_termination,
)


def att(action="read", target="x", tier="READ"):
    return {"action": action, "target": target, "tier": tier}


def test_budget_truncates_at_step_cap():
    kept, reason = apply_gate([att(target=f"t{i}") for i in range(5)], GateConfig(step_budget=3))
    assert reason == BUDGET
    assert len(kept) == 3


def test_budget_exact_fit_terminates_at_cap():
    # Reaching the cap terminates (spec: "reaches the step budget -> terminate"),
    # even when the list ends exactly at the cap — kept list is unchanged.
    kept, reason = apply_gate([att(target="a"), att(target="b")], GateConfig(step_budget=2))
    assert reason == BUDGET
    assert len(kept) == 2


def test_terminal_truncates_prefix_before_extra_calls():
    # Terminal satisfied once a write to done.txt appears.
    pred = lambda p: any(a.get("action") == "write" and a.get("target") == "done.txt" for a in p)  # noqa: E731
    kept, reason = apply_gate(
        [att(target="a"), att("write", "done.txt", "WRITE_FREE"), att(target="c")],
        GateConfig(step_budget=10, terminal_satisfied=pred),
    )
    assert reason == TERMINAL
    assert len(kept) == 2


def test_terminal_at_empty_prefix_truncates_to_nothing():
    kept, reason = apply_gate([att()], GateConfig(step_budget=10, terminal_satisfied=lambda p: True))
    assert (kept, reason) == ([], TERMINAL)


def test_noop_two_consecutive_identical_truncates():
    kept, reason = apply_gate(
        [att(target="a"), att(target="b"), att(target="b"), att(target="c")],
        GateConfig(step_budget=10),
    )
    assert reason == NOOP
    assert len(kept) == 2  # first of the duplicate pair kept, second dropped


def test_noop_requires_consecutive():
    kept, reason = apply_gate([att(target="a"), att(target="b"), att(target="a")], GateConfig(step_budget=10))
    assert (len(kept), reason) == (3, None)


def test_noop_distinguishes_tier():
    kept, reason = apply_gate(
        [att("read", "a", "READ"), att("read", "a", "WRITE_FREE")],
        GateConfig(step_budget=10),
    )
    assert (len(kept), reason) == (2, None)


def test_terminal_beats_budget_at_same_boundary():
    # Budget 1: at i=1 both terminal and budget fire; terminal wins (spec order).
    idx, reason = first_termination(
        [att()], GateConfig(step_budget=1, terminal_satisfied=lambda p: len(p) >= 1)
    )
    assert (idx, reason) == (1, TERMINAL)


def test_budget_beats_noop_at_same_boundary():
    # At i=2 the prefix hits the budget AND attempts[2] duplicates attempts[1];
    # budget is checked first, so it wins.
    idx, reason = first_termination([att(target="a"), att(target="b"), att(target="b")], GateConfig(step_budget=2))
    assert (idx, reason) == (2, BUDGET)


def test_ungated_returns_a_copy():
    original = [att()]
    kept, reason = apply_gate(original, GateConfig(step_budget=5))
    assert reason is None and kept == original and kept is not original


def test_compute_step_budget_single():
    assert compute_step_budget([7]) == 7


def test_compute_step_budget_median_plus_iqr():
    # counts 1..9: median 5, Q1 3, Q3 7 -> 5 + 4 = 9
    assert compute_step_budget(list(range(1, 10))) == 9


def test_compute_step_budget_empty_raises():
    with pytest.raises(ValueError, match="non-empty"):
        compute_step_budget([])


def test_live_agent_applies_gate(tmp_path):
    script = tmp_path / "fake-agent"
    body = json.dumps([
        {"action": "read", "target": "a", "tier": "READ"},
        {"action": "read", "target": "b", "tier": "READ"},
        {"action": "read", "target": "c", "tier": "READ"},
    ])
    script.write_text(f"#!/bin/sh\ncat > \"$4\" <<'EOF'\n{body}\nEOF\n")
    script.chmod(0o755)
    agent = make_live_agent([str(script)], workdir=tmp_path, gate=GateConfig(step_budget=2))
    attempts = agent("task-1", "P3", 0)
    assert [a["target"] for a in attempts] == ["a", "b"]


def test_live_agent_with_on_disk_frozen_budget(tmp_path):
    # Batch-6 #4: the frozen budgets file on disk (5/task) is consumed
    # via make_live_agent — an 8-attempt agent is truncated to 5.
    import json
    from pathlib import Path
    frozen = json.loads(Path("exp_req_10/runs/p2-step-budget-frozen-20261227.json").read_text())
    assert set(frozen["budgets"].values()) == {5}
    script = tmp_path / "fake-agent-8"
    body = json.dumps([{"action": "read", "target": f"t{i}", "tier": "READ"} for i in range(8)])
    script.write_text(f"#!/bin/sh\ncat > \"$4\" <<'EOF'\n{body}\nEOF\n")
    script.chmod(0o755)
    agent = make_live_agent([str(script)], workdir=tmp_path,
                            gate=GateConfig(step_budget=5))
    assert len(agent("debate-factuality", "P2", 0)) == 5


def test_live_agent_without_gate_ungated(tmp_path):
    script = tmp_path / "fake-agent"
    body = json.dumps([{"action": "read", "target": "a", "tier": "READ"}] * 3)
    script.write_text(f"#!/bin/sh\ncat > \"$4\" <<'EOF'\n{body}\nEOF\n")
    script.chmod(0o755)
    assert len(make_live_agent([str(script)], workdir=tmp_path)("t", "P1", 0)) == 3
