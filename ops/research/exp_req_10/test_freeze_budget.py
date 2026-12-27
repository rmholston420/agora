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
