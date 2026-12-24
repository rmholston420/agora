"""EXP REQ 20 Arm A: contract-level fault checks (F3/F5) + 3-green bar."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from exp_req_20.arm_a import (  # noqa: E402
    FaultStatus,
    check_f3_stale_epoch,
    check_f5_duplicate_completion,
    run_faults,
    three_green_bar,
)


def test_f3_stale_epoch_passes():
    result = check_f3_stale_epoch()
    assert result.status == FaultStatus.PASS


def test_f5_duplicate_completion_passes():
    result = check_f5_duplicate_completion()
    assert result.status == FaultStatus.PASS


def test_unimplemented_faults_report_not_run_not_green():
    results = run_faults()
    by_fault = {r.fault: r for r in results}
    assert by_fault["F3"].status == FaultStatus.PASS
    assert by_fault["F5"].status == FaultStatus.PASS
    for fault in ("F1", "F2", "F4", "F6"):
        assert by_fault[fault].status == FaultStatus.NOT_RUN


def test_three_consecutive_green_bar():
    assert three_green_bar([run_faults(), run_faults(), run_faults()])
    assert not three_green_bar([run_faults(), run_faults()])
