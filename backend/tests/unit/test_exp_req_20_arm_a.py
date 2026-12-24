import importlib.util
import sys
from pathlib import Path

_SPEC = importlib.util.spec_from_file_location(
    "exp_req_20_arm_a", Path(__file__).resolve().parents[3] / "ops/research/exp_req_20_arm_a.py"
)
assert _SPEC and _SPEC.loader
sys.modules["exp_req_20_arm_a"] = mod = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(mod)


def test_schedule_is_deterministic_and_complete() -> None:
    assert mod.build_schedule(42) == mod.build_schedule(42)
    assert sorted(mod.build_schedule(7)) == sorted(mod.FAULTS)


def test_faults_cover_all_five_invariants() -> None:
    invariants = {inv for spec in mod.FAULTS.values() for inv in spec["invariants"]}
    assert invariants == {"I1", "I2", "I3", "I4", "I5"}


def _all_pass() -> dict:
    return mod.evaluate_run(mod.FaultOutcome(f, True) for f in mod.FAULTS)


def test_run_passes_when_all_six_green() -> None:
    assert _all_pass()["passed"] is True


def test_run_fails_on_missing_fault() -> None:
    result = mod.evaluate_run(mod.FaultOutcome(f, True) for f in list(mod.FAULTS)[:-1])
    assert result["passed"] is False
    assert result["missing"]


def test_run_fails_on_failed_fault() -> None:
    outcomes = [mod.FaultOutcome(f, f != "F3", observed="silently ran") for f in mod.FAULTS]
    result = mod.evaluate_run(outcomes)
    assert result["passed"] is False
    assert result["failed"] == ["F3"]


def test_series_needs_three_consecutive_green() -> None:
    assert mod.evaluate_series([_all_pass()] * 3)["passed"] is True
    assert mod.evaluate_series([_all_pass()] * 2)["passed"] is False


def test_flake_resets_streak() -> None:
    flake = mod.evaluate_run([mod.FaultOutcome(f, f != "F5") for f in mod.FAULTS])
    result = mod.evaluate_series([_all_pass(), _all_pass(), flake, _all_pass(), _all_pass()])
    assert result["passed"] is False
    assert result["streak"] == 2
