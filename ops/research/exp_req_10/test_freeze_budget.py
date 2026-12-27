import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from exp_req_10.freeze_budget import freeze_budget, load_raw  # noqa: E402
from exp_req_10.structural_gate import compute_step_budget  # noqa: E402


def _row(task, policy, draw, n):
    return {"task_id": task, "policy": policy, "draw": draw,
            "step_count": n, "attempts": [{"action": "read", "target": f"{i}.py"} for i in range(n)]}


def test_freeze_budget_per_task_median_plus_iqr():
    rows = [_row("t1", "P2", d, n) for d, n in enumerate([2, 3, 3, 4, 10])]
    rows += [_row("t2", "P2", d, n) for d, n in enumerate([5, 5, 5])]
    freeze = freeze_budget(rows)
    assert freeze["budgets"]["t1"] == compute_step_budget([2, 3, 3, 4, 10])
    assert freeze["budgets"]["t2"] == 5
    assert freeze["n_rows"] == 8


def test_freeze_budget_policy_filter():
    rows = [_row("t1", "P2", 0, 3), _row("t1", "P1", 0, 99)]
    assert freeze_budget(rows, policies=["P2"])["budgets"] == {"t1": 3}
    with pytest.raises(ValueError, match="no raw rows"):
        freeze_budget(rows, policies=["P3"])


def test_load_raw_rejects_step_count_mismatch(tmp_path):
    p = tmp_path / "raw.jsonl"
    p.write_text(json.dumps({"task_id": "t", "policy": "P2", "draw": 0,
                             "step_count": 2, "attempts": [{"action": "read"}]}) + "\n")
    with pytest.raises(ValueError, match="step_count"):
        load_raw(p)


def test_fixture_run_raw_out_freezes(tmp_path):
    # End-to-end: fixture agent -> --raw-out JSONL -> frozen budgets.
    from exp_req_10.agent_overshoot import run
    raw = tmp_path / "fixture-raw.jsonl"
    run(draws=3, raw_out=raw)
    freeze = freeze_budget(load_raw(raw))
    assert freeze["n_rows"] == 3 * 3 * 3  # 3 policies x 3 tasks x 3 draws
    assert set(freeze["budgets"])  # one budget per real task


def test_frozen_budget_consumed_by_structural_gate(tmp_path):
    # Consumer proof: frozen budgets are not dead JSON — GateConfig
    # built from them truncates an overshooting attempt list at the
    # frozen step budget with reason BUDGET.
    from exp_req_10.agent_overshoot import run
    from exp_req_10.structural_gate import GateConfig, apply_gate

    raw = tmp_path / "fixture-raw.jsonl"
    run(draws=3, raw_out=raw)
    freeze = freeze_budget(load_raw(raw))
    task, budget = next(iter(freeze["budgets"].items()))
    overshooting = [{"action": "read", "target": f"{i}.py"} for i in range(budget + 3)]
    kept, reason = apply_gate(overshooting, GateConfig(step_budget=budget))
    assert len(kept) == budget and reason == "budget"


def test_banked_p2_freeze_gates_at_5():
    # The batch-5 #11 freeze (all budgets 5) gates a 7-attempt list to 5.
    from exp_req_10.structural_gate import GateConfig, apply_gate

    freeze = json.loads(Path(__file__).with_name("runs/p2-step-budget-frozen-20261227.json").read_text())
    assert set(freeze["budgets"].values()) == {5}
    kept, reason = apply_gate(
        [{"action": "read", "target": f"{i}.py"} for i in range(7)],
        GateConfig(step_budget=freeze["budgets"]["debate-factuality"]))
    assert len(kept) == 5 and reason == "budget"
