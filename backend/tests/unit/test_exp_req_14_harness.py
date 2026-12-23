"""Unit tests for ops/research/exp_req_14_harness.py (pure core, no GPU)."""

import importlib.util
import sys
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "exp_req_14_harness",
    Path(__file__).resolve().parents[3] / "ops" / "research" / "exp_req_14_harness.py",
)
assert _SPEC and _SPEC.loader
h = importlib.util.module_from_spec(_SPEC)
sys.modules["exp_req_14_harness"] = h
_SPEC.loader.exec_module(h)


def test_death_fires_once_at_50_percent():
    fired = []
    t = h.BudgetTracker("B", killer=lambda: fired.append(1))
    assert t.record(100_000, 20_000) is False  # 120k < 125k
    assert t.record(3_000, 2_000) is True  # crosses 125k
    assert t.record(1_000, 1_000) is False  # no second firing
    assert fired == [1] and t.death_injected


def test_repair_requires_death_and_enforces_budget():
    t = h.BudgetTracker("A")
    with pytest.raises(RuntimeError):
        t.enter_repair()
    t.record(200_000, 0)
    t.enter_repair()
    assert t.record(40_000, 9_000) is False
    with pytest.raises(h.BudgetExhausted):
        t.record(1_000, 1_000)  # 50_000 repair budget exceeded


def test_arm_budget_exhausted():
    with pytest.raises(h.BudgetExhausted):
        h.BudgetTracker("A").record(250_001, 0)


def test_kill_process_group_refuses_init():
    with pytest.raises(ValueError):
        h.kill_process_group(1)


def test_metrics():
    cps = [
        h.Checkpoint(frozenset({"t1", "t2", "t3"}), frozenset({"t1", "t2"}), 1, 4),
        h.Checkpoint(frozenset({"t1", "t2"}), frozenset({"t1", "t2", "t3", "t4"}), 4, 4),
    ]
    assert h.acceptance_rate(cps) == 1.0
    assert h.peak_regression(cps) == 1
    assert h.recoverability_tokens(125_000, 9_000) == 9_000
    assert h.recoverability_tokens(125_000, 99_999) == 50_000  # ceiling
    assert h.count_debt([("D1", True), ("D2", False), ("D3", True)]) == 2


def test_flip_rule_flip_branch():
    a = h.ArmResult("A", 0.95, 1, 8_000, 1, 20.0)
    b = h.ArmResult("B", 1.0, 1, 5_000, 0, 15.0)
    assert h.apply_flip_rule(a, b) == "flip-to-b-or-narrower-c"


def test_flip_rule_confirm_c_narrow_literal():
    # Literal frozen wording: sliced recoverability > 3x unconstrained.
    a = h.ArmResult("A", 0.80, 1, 2_000, 0, 30.0)
    b = h.ArmResult("B", 0.90, 1, 8_000, 0, 10.0)
    assert h.apply_flip_rule(a, b) == "confirm-c-narrow"


def test_flip_rule_no_flip_and_requires_metric5():
    a = h.ArmResult("A", 0.80, 1, 2_000, 0, 30.0)
    b = h.ArmResult("B", 0.90, 1, 2_500, 0, 10.0)
    assert h.apply_flip_rule(a, b) == "no-flip"
    with pytest.raises(ValueError):
        h.apply_flip_rule(h.ArmResult("A", 0.8, 1, 1, 0, None), b)


def test_slice_contract():
    good = h.SliceCheckpoint(
        "F1",
        True,
        True,
        True,
        True,
        {f: "x" for f in h.REQUIRED_PACKET_FIELDS},
        committed=True,
        status_updated=True,
    )
    assert h.contract_violations(good) == []
    bad = h.SliceCheckpoint("F2", True, False, True, True, {"what_was_done": "x"})
    v = h.contract_violations(bad)
    assert len(v) == 7  # new tests, 4 packet fields, commit, status


def test_scaffold_identical_and_bootable(tmp_path):
    d1, d2 = tmp_path / "a", tmp_path / "b"
    assert h.write_scaffold(d1) == h.write_scaffold(d2)
    assert (d1 / "app" / "main.py").exists() and (d1 / "tests" / "test_smoke.py").exists()
