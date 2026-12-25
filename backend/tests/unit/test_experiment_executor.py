"""ADR-0090 phase 3: sandboxed executor unit tests (no DB, no :8090)."""

from agora.core.experiments import Arm, ExperimentKind, ExperimentPlan
from agora.runtime import experiment_executor
from agora.runtime.experiment_executor import (
    ArmOutcome,
    aggregate_measurements,
    execute_plan,
    run_arm,
)
from agora.runtime.gpu_lock import GPU_LOCK


def _plan(kind=ExperimentKind.simulation, arms=None, metrics=("pairs_detected", "stale_cited"), **kw):
    base = dict(
        kind=kind,
        claim_id="c1",
        hypothesis="h" * 20,
        prediction="p" * 20,
        null="n" * 20,
        arms=arms or (Arm("A", {"rounds": 5}), Arm("B", {"rounds": 1})),
        metrics=metrics,
        threshold=2.0,
        seeds=(1, 2, 3),
        budget_tokens=1000,
        max_wall_seconds=60,
        egress_allowlist=(),
    )
    base.update(kw)
    return ExperimentPlan(**base)


def test_simulation_is_deterministic_per_seed():
    plan = _plan()
    first = run_arm(plan, plan.arms[0], 1)
    second = run_arm(plan, plan.arms[0], 1)
    assert first.status == "completed" and first.measurements == second.measurements
    assert set(first.measurements) == {"pairs_detected", "stale_cited"}


def test_execute_plan_and_ratio_aggregation():
    plan = _plan()
    per_arm = execute_plan(plan)
    assert per_arm is not None and set(per_arm) == {"A", "B"}
    agg = aggregate_measurements(plan, per_arm)
    # Ratio A/B: pairs_detected for A (5 rounds) >= B (1 round) in expectation;
    # only assert shape + non-negativity here (distribution is seeded).
    assert set(agg) == {"pairs_detected", "stale_cited"}
    assert agg["pairs_detected"] >= 0


def test_code_arm_executes_and_returns_declared_metrics():
    script = "import json\nprint(json.dumps({'pairs_detected': 4.0, 'stale_cited': 1.0}))"
    plan = _plan(
        kind=ExperimentKind.code,
        arms=(Arm("A", {"script": script}),),
        seeds=(7,),
    )
    outcome = run_arm(plan, plan.arms[0], 7)
    assert outcome.status == "completed"
    assert outcome.measurements == {"pairs_detected": 4.0, "stale_cited": 1.0}


def test_code_arm_bad_exit_is_infra_failure_not_measurement():
    plan = _plan(
        kind=ExperimentKind.code,
        arms=(Arm("A", {"script": "raise SystemExit(3)"}),),
        seeds=(1,),
    )
    outcome = run_arm(plan, plan.arms[0], 1)
    assert outcome.status == "infra_failure" and outcome.measurements == {}


def test_code_arm_socket_blocked_unless_allowlisted():
    plan = _plan(
        kind=ExperimentKind.code,
        arms=(Arm("A", {"script": "import socket\nsocket.socket().connect(('8.8.8.8', 53))"}),),
        seeds=(1,),
    )
    outcome = run_arm(plan, plan.arms[0], 1)
    assert outcome.status == "infra_failure"


def test_code_arm_missing_script_is_infra_failure():
    plan = _plan(kind=ExperimentKind.code, arms=(Arm("A", {}),), seeds=(1,))
    outcome = run_arm(plan, plan.arms[0], 1)
    assert outcome.status == "infra_failure"


def test_analysis_arm_computes_declared_metrics():
    plan = _plan(
        kind=ExperimentKind.analysis,
        arms=(Arm("A", {"values": [1.0, 2.0, 3.0, 4.0]}),),
        metrics=("mean", "median", "min", "max", "count"),
        seeds=(1,),
    )
    outcome = run_arm(plan, plan.arms[0], 1)
    assert outcome.status == "completed"
    assert outcome.measurements["mean"] == 2.5
    assert outcome.measurements["median"] == 2.5
    assert outcome.measurements["count"] == 4.0


def test_timeout_is_infra_failure():
    plan = _plan(
        kind=ExperimentKind.code,
        arms=(Arm("A", {"script": "import time\ntime.sleep(30)"}),),
        seeds=(1,),
    )
    outcome = run_arm(plan, plan.arms[0], 1, timeout_s=1)
    assert outcome.status == "infra_failure" and "timeout" in (outcome.error or "")


def test_gpu_exclusive_holds_gpu_lock_for_whole_plan(monkeypatch):
    seen_locked: list[bool] = []

    def fake_run_arm(plan, arm, seed, **_kw):
        seen_locked.append(GPU_LOCK.locked())
        return ArmOutcome(arm.name, seed, "completed", measurements={m: 1.0 for m in plan.metrics})

    monkeypatch.setattr(experiment_executor, "run_arm", fake_run_arm)
    plan = _plan(gpu_exclusive=True, seeds=(1, 2))
    assert execute_plan(plan) is not None
    assert seen_locked and all(seen_locked)  # lock held during every arm-seed
    assert not GPU_LOCK.locked()


def test_non_gpu_plan_does_not_take_gpu_lock(monkeypatch):
    seen_locked: list[bool] = []

    def fake_run_arm(plan, arm, seed, **_kw):
        seen_locked.append(GPU_LOCK.locked())
        return ArmOutcome(arm.name, seed, "completed", measurements={m: 1.0 for m in plan.metrics})

    monkeypatch.setattr(experiment_executor, "run_arm", fake_run_arm)
    plan = _plan(seeds=(1,))
    assert execute_plan(plan) is not None
    assert seen_locked and not any(seen_locked)
