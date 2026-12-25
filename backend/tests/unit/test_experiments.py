"""ADR-0090 pure-core tests: feasibility, freeze, result validation."""

import pytest

from agora.core.experiments import (
    Arm,
    ExperimentKind,
    ExperimentPlan,
    ExperimentResult,
    ResultError,
    assess_feasibility,
    freeze_plan,
    result_decision,
    validate_result,
    verify_frozen,
)


def make_plan(**overrides) -> ExperimentPlan:
    base = dict(
        kind=ExperimentKind.simulation,
        claim_id="c1",
        hypothesis="Retrieval rounds raise contradiction detection.",
        prediction="Arm A detects >= 2x the pairs of Arm B.",
        null="Round count has no effect on pairs detected.",
        arms=(Arm("A", {"rounds": 5}), Arm("B", {"rounds": 1})),
        metrics=("pairs_detected", "stale_cited"),
        threshold=2.0,
        seeds=(1, 2, 3),
        budget_tokens=100_000,
        max_wall_seconds=3600,
        egress_allowlist=("127.0.0.1:8090",),
    )
    base.update(overrides)
    return ExperimentPlan(**base)


def test_feasible_plan_passes():
    f = assess_feasibility(make_plan())
    assert f.feasible and f.denials == ()


@pytest.mark.parametrize("overrides,code", [
    ({"prediction": ""}, "prediction_missing"),
    ({"null": ""}, "null_missing"),
    ({"metrics": ()}, "no_metrics_declared"),
    ({"arms": ()}, "need_two_arms_or_control"),
    ({"seeds": ()}, "no_seeds_declared"),
    ({"budget_tokens": 0}, "budget_not_positive"),
    ({"sandbox_only": False}, "sandbox_only_required"),
    ({"arms": (Arm("A"), Arm("A"))}, "duplicate_arm_names"),
    ({"kind": ExperimentKind.code, "egress_allowlist": ()}, "egress_allowlist_undeclared"),
])
def test_feasibility_denials(overrides, code):
    f = assess_feasibility(make_plan(**overrides))
    assert not f.feasible and code in f.denials


def test_single_arm_with_null_is_feasible():
    assert assess_feasibility(make_plan(arms=(Arm("only"),))).feasible


def test_code_arm_without_script_is_infeasible():
    plan = make_plan(kind=ExperimentKind.code, arms=(Arm("A", {}), Arm("B", {"script": "print(1)"})))
    f = assess_feasibility(plan)
    assert not f.feasible and "code_arm_script_missing:A" in f.denials


def test_code_arms_with_scripts_are_feasible():
    plan = make_plan(
        kind=ExperimentKind.code,
        arms=(Arm("A", {"script": "print('{}')"}), Arm("B", {"script": "print('{}')"})),
        metrics=("score",),
    )
    assert assess_feasibility(plan).feasible


def test_analysis_arm_without_values_is_infeasible():
    plan = make_plan(kind=ExperimentKind.analysis, arms=(Arm("A", {}), Arm("B", {"values": [1, 2]})))
    f = assess_feasibility(plan)
    assert not f.feasible and "analysis_arm_values_missing:A" in f.denials


def test_analysis_with_gpu_exclusive_is_infeasible():
    plan = make_plan(kind=ExperimentKind.analysis, gpu_exclusive=True)
    f = assess_feasibility(plan)
    assert not f.feasible and "gpu_exclusive_requires_gpu_kind" in f.denials


def test_guidance_is_single_source_in_action_schema():
    from agora.core.actions import action_schema_text
    from agora.core.experiments import experiment_guidance_text

    text = action_schema_text()
    assert experiment_guidance_text() in text
    for needle in ("sys.argv[1]", "sys.argv[2]", "gpu_exclusive", "infra_failure", "'values'", "'rounds'"):
        assert needle in experiment_guidance_text()


def test_freeze_detects_post_freeze_edit():
    plan = make_plan()
    h = freeze_plan(plan)
    assert verify_frozen(plan, h)
    assert not verify_frozen(make_plan(threshold=3.0), h)
    assert not verify_frozen(make_plan(arms=(Arm("A"), Arm("B"))), h)


def test_result_validation_rejects_undeclared_metric():
    plan = make_plan()
    r = ExperimentResult(freeze_plan(plan), "completed",
                         {"pairs_detected": 4.0, "invented": 1.0}, ("ev-1",))
    with pytest.raises(ResultError, match="undeclared_metrics"):
        validate_result(r, plan)


def test_result_validation_rejects_wrong_hash_and_missing_evidence():
    plan = make_plan()
    with pytest.raises(ResultError, match="plan_hash_mismatch"):
        validate_result(ExperimentResult("0" * 64, "completed",
                                         {"pairs_detected": 4.0}, ("ev-1",)), plan)
    with pytest.raises(ResultError, match="evidence_refs_required"):
        validate_result(ExperimentResult(freeze_plan(plan), "completed",
                                         {"pairs_detected": 4.0}, ()), plan)


def test_decision_uses_pre_registered_threshold():
    plan = make_plan()
    good = ExperimentResult(freeze_plan(plan), "completed",
                            {"pairs_detected": 3.0}, ("ev-1",))
    bad = ExperimentResult(freeze_plan(plan), "completed",
                           {"pairs_detected": 1.0}, ("ev-1",))
    assert result_decision(good, plan) == "supports"
    assert result_decision(bad, plan) == "refutes"


def test_infra_failure_is_inconclusive_never_a_verdict():
    plan = make_plan()
    r = ExperimentResult(freeze_plan(plan), "infra_failure", {}, ())
    assert result_decision(r, plan) == "inconclusive"
