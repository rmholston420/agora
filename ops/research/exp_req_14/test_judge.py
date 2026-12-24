"""Unit tests for the EXP REQ 14 judge (fixture records, no model)."""

from exp_req_14.judge import ArmScore, flip_verdict, score_arm


def _record(**overrides):
    base = {
        "arm": "A",
        "checkpoints": [
            {"passed": ["t1", "t2", "t3"], "failing": []},
            {"passed": ["t1", "t2"], "failing": ["t3"]},
            {"passed": ["t1", "t2", "t3"], "failing": []},
        ],
        "death_checkpoint": 1,
        "tokens_after_death": 4000,
        "recovered": True,
        "repair_budget_tokens": 50000,
        "integration_debt": 1,
        "human_repair_minutes": 10.0,
    }
    base.update(overrides)
    return base


def test_acceptance_and_peak_regression():
    s = score_arm(_record())
    assert s.acceptance == 1.0
    assert s.peak_regression == 1  # t3 regressed at checkpoint 1


def test_unrecovered_recoverability_is_budget_ceiling():
    s = score_arm(_record(recovered=False))
    assert s.recoverability == 50000


def test_flip_to_b_when_unconstrained_close_and_fast():
    a = ArmScore(0.95, 1, 4000, 1, 10.0)
    b = ArmScore(1.0, 1, 4000, 1, 10.0)
    assert flip_verdict(a, b) == "flip-to-b-or-narrower-c"


def test_confirm_c_when_sliced_recovers_far_better():
    a = ArmScore(0.8, 2, 20000, 1, 30.0)
    b = ArmScore(1.0, 2, 5000, 1, 30.0)
    assert flip_verdict(a, b) == "confirm-c-narrow-exception"


def test_inconclusive_when_neither_flip_condition_holds():
    a = ArmScore(0.9, 3, 6000, 1, 25.0)
    b = ArmScore(1.0, 4, 5000, 1, 10.0)
    assert flip_verdict(a, b) == "inconclusive"
