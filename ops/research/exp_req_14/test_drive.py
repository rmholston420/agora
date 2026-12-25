"""EXP REQ 14 drive tests: pre-flight shape + loop with fixture drivers."""

from __future__ import annotations

import pytest

from exp_req_14.drive import drive_arm, preflight, preflight_ok
from exp_req_14.battery import FEATURES


def _make_workspace(tmp_path):
    (tmp_path / "test_ok.py").write_text(
        "def test_passes():\n    assert True\n", encoding="utf-8"
    )
    return tmp_path


def test_preflight_has_fourteen_checks():
    checks = preflight()
    assert len(checks) == 14
    assert all(isinstance(c.ok, bool) for c in checks)
    by_name = {c.name: c for c in checks}
    assert by_name["arm briefs differentiated"].ok is True
    assert by_name["C2 budget freeze v2"].ok is True


def test_preflight_ok_requires_all(tmp_path):
    from exp_req_14.drive import PreflightCheck

    assert preflight_ok([PreflightCheck("a", True, ""), PreflightCheck("b", True, "")])
    assert not preflight_ok([PreflightCheck("a", True, ""), PreflightCheck("b", False, "")])


def test_drive_arm_fixture_no_death(tmp_path):
    record = drive_arm(arm="A", workspace=_make_workspace(tmp_path))
    assert record["death_checkpoint"] is None
    assert len(record["checkpoints"]) == len(FEATURES)
    assert record["tokens_spent"] == len(FEATURES) * 12_000
    assert record["dry_run"] is True


def test_drive_arm_detects_death_and_repairs(tmp_path):
    calls = {"n": 0}

    def driver(feature, arm, workspace):
        calls["n"] += 1
        # Break the workspace on the 3rd call, repair on the 4th.
        if calls["n"] == 3:
            (workspace / "test_ok.py").write_text(
                "def test_passes():\n    assert False\n", encoding="utf-8"
            )
        if calls["n"] == 6:
            (workspace / "test_ok.py").write_text(
                "def test_passes():\n    assert True\n", encoding="utf-8"
            )
        return 100

    record = drive_arm(arm="B", workspace=_make_workspace(tmp_path), driver_fn=driver)
    assert record["death_checkpoint"] == 2
    assert record["repair_tokens_spent"] == 100
    assert len(record["checkpoints"]) == len(FEATURES) + 1


def test_drive_arm_budget_guard_records_exhaustion(tmp_path):
    from exp_req_14.battery import TOKEN_BUDGET_PER_ARM

    def greedy(feature, arm, workspace):
        return TOKEN_BUDGET_PER_ARM + 1

    record = drive_arm(arm="A", workspace=_make_workspace(tmp_path), driver_fn=greedy)
    assert record["budget_exceeded"] is True
    assert record["checkpoints"]  # checkpoint after the unpaid session captured
    assert record["tokens_spent"] == 0


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
