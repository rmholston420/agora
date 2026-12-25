import json
from pathlib import Path

import pytest

from exp_req_14.battery import (
    FEATURES,
    BudgetGuard,
    CheckpointHarness,
    dry_run,
    randomized_order,
)
from exp_req_14.judge import score_arm


def test_feature_set_matches_frozen_spec():
    assert [f.fid for f in FEATURES] == ["F1", "F2", "F3", "F4", "F5"]
    assert [f.fid for f in FEATURES if f.cross_cutting] == ["F3"]


def test_randomized_order_is_deterministic_and_complete():
    assert randomized_order(14) == randomized_order(14)
    assert sorted(randomized_order(14)) == ["A", "B"]


def test_budget_guard_enforces_pinned_limits():
    # Limits are re-frozen in battery.py (v2: 1_250_000 / 250_000);
    # this test tracks the constants, not the v1 numbers.
    from exp_req_14.battery import REPAIR_BUDGET_TOKENS, TOKEN_BUDGET_PER_ARM

    g = BudgetGuard()
    g.charge(TOKEN_BUDGET_PER_ARM - 1)
    with pytest.raises(PermissionError):
        g.charge(2)
    repair = BudgetGuard(repair=True)
    with pytest.raises(PermissionError):
        repair.charge(REPAIR_BUDGET_TOKENS + 1)


def test_checkpoint_harness_parses_pass_and_fail(tmp_path: Path):
    (tmp_path / "test_fixture.py").write_text(
        "def test_ok():\n    assert True\n\ndef test_bad():\n    assert False\n"
    )
    harness = CheckpointHarness(tmp_path)
    cp = harness.run_checkpoint_verbose()
    assert cp["passed"] == ["test_ok"]
    assert cp["failing"] == ["test_bad"]


def test_dry_run_produces_judge_shaped_record(tmp_path: Path):
    (tmp_path / "test_fixture.py").write_text("def test_ok():\n    assert True\n")
    record = dry_run(tmp_path, seed=14)
    assert record["dry_run"] is True
    assert len(record["checkpoints"]) == 5
    assert record["checkpoints"][0]["passed"] == ["test_ok"]
    score = score_arm({**record, "arm": "B"})
    assert score.acceptance == 1.0
    json.dumps(record)  # serializable
