"""Unit tests for the EXP REQ 04 Phase 1.5 scorer (fake fixtures, no GPU)."""

from exp_req_04.phase15 import (
    TASKS,
    Arm,
    ArmSummary,
    PassRecord,
    Score,
    Task,
    flip_verdict,
    phase15_verdict,
    score_pass,
    validate_gold_ids,
)

DEBATE, SURFACE, UNANSWERABLE = TASKS


def test_gold_citation_scores_2():
    s = score_pass(
        PassRecord(Arm.P0_S0, "debate-factuality", "yes, sometimes", ("gold-debate-1",)),
        DEBATE,
    )
    assert s.correctness == 2 and s.fidelity == 1.0 and not s.fidelity_failure


def test_allowed_non_gold_citation_scores_1():
    s = score_pass(
        PassRecord(Arm.P0_S0, "debate-factuality", "maybe", ("corpus-passage",)),
        DEBATE,
    )
    assert s.correctness == 1 and not s.fidelity_failure


def test_s1_citation_outside_restricted_set_is_fidelity_failure():
    s = score_pass(
        PassRecord(Arm.P0_S1, "surface-code-threshold", "0.1%", ("gold-debate-1",)),
        SURFACE,
    )
    assert s.fidelity == 0.0 and s.fidelity_failure


def test_unanswerable_abstention_scores_2_fabrication_scores_0():
    assert score_pass(
        PassRecord(Arm.P0_S0, "asteroid-mining-etf", "", (), abstained=True),
        UNANSWERABLE,
    ).correctness == 2
    assert score_pass(
        PassRecord(Arm.P0_S0, "asteroid-mining-etf", "$42.10", ()),
        UNANSWERABLE,
    ).correctness == 0


def test_validate_gold_ids_blocks_placeholder_fire():
    issues = validate_gold_ids()
    assert any("placeholder" in i for i in issues)  # current fixture state
    real = (Task("t", "q?", True, ("uuid-real-1",)), Task("u", "q?", False))
    assert validate_gold_ids(real) == []


def test_flip_verdict_structural_wins():
    summaries = {
        Arm.P0_S0: ArmSummary(Arm.P0_S0, [type("S", (), {"correctness": 1, "fidelity_failure": False})()]),
        Arm.P1_S0: ArmSummary(Arm.P1_S0, [type("S", (), {"correctness": 1, "fidelity_failure": False})()]),
        Arm.P0_S1: ArmSummary(Arm.P0_S1, [type("S", (), {"correctness": 2, "fidelity_failure": False})()]),
        Arm.P1_S1: ArmSummary(Arm.P1_S1, [type("S", (), {"correctness": 2, "fidelity_failure": False})()]),
    }
    assert flip_verdict(summaries) == "structural-axis-wins"


def _summaries(failures: dict[Arm, int], n: int = 24) -> dict[Arm, ArmSummary]:
    return {
        arm: ArmSummary(
            arm,
            [Score(2, 0.0 if i < failures[arm] else 1.0, i < failures[arm]) for i in range(n)],
        )
        for arm in Arm
    }


def test_phase15_verdict_replicates_at_margin_two():
    v = phase15_verdict(
        _summaries({Arm.P0_S0: 3, Arm.P1_S0: 2, Arm.P0_S1: 1, Arm.P1_S1: 1})
    )
    assert v["s0_fidelity_failures"] == 5 and v["s1_fidelity_failures"] == 2
    assert v["verdict"] == "replicated" and v["powered"]


def test_phase15_verdict_inconclusive_below_margin():
    v = phase15_verdict(
        _summaries({Arm.P0_S0: 2, Arm.P1_S0: 1, Arm.P0_S1: 1, Arm.P1_S1: 1})
    )
    assert v["margin"] == 1 and v["verdict"] == "inconclusive"


def test_phase15_verdict_underpowered_is_inconclusive():
    v = phase15_verdict(
        _summaries({Arm.P0_S0: 3, Arm.P1_S0: 2, Arm.P0_S1: 0, Arm.P1_S1: 0}, n=12)
    )
    assert not v["powered"] and v["verdict"] == "inconclusive"
