import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from exp_req_20.kill_injection import NOT_RUN_FAULTS, run_kill_fault  # noqa: E402


@pytest.mark.parametrize("fault", ["F2", "F6"])
def test_kill_then_resume_is_idempotent(tmp_path, fault):
    r = run_kill_fault(fault, tmp_path / fault)
    assert r.killed and r.resumed
    assert r.duplicate_steps == 0
    assert r.terminal_writes == 1
    assert r.ok


def test_unknown_fault_rejected(tmp_path):
    with pytest.raises(ValueError):
        run_kill_fault("F1", tmp_path / "x")


def test_db_level_faults_stay_not_run():
    # F1/F4 need DBOS/Postgres boundaries; they must never be
    # reported as green from the journal layer.
    assert set(NOT_RUN_FAULTS) == {"F1", "F4"}
