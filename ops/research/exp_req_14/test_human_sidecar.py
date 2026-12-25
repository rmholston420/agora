import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from exp_req_14 import human_sidecar  # noqa: E402
from exp_req_14.human_sidecar import SidecarError  # noqa: E402
from exp_req_14.judge import score_arm  # noqa: E402


def test_template_validates():
    assert human_sidecar.validate_sidecar(human_sidecar.template())["integration_debt"] == 0


def test_debt_must_agree_with_answers():
    data = human_sidecar.template()
    data["integration_answers"]["F1"] = [True, False, False]
    with pytest.raises(SidecarError, match="disagrees"):
        human_sidecar.validate_sidecar(data)
    data["integration_debt"] = 1
    assert human_sidecar.validate_sidecar(data)["integration_debt"] == 1


@pytest.mark.parametrize("bad", [
    {"integration_debt": 16},
    {"integration_debt": True},
    {"human_repair_minutes": 61.0},
    {"human_repair_minutes": -1},
    {"integration_answers": {"F1": [True]}},
    {"surprise": 1},
])
def test_invalid_sidecars_rejected(bad):
    with pytest.raises(SidecarError):
        human_sidecar.validate_sidecar(bad)


def test_merge_does_not_mutate_raw_record():
    record = {"arm": "A", "passed": 2, "features": 5}
    merged = human_sidecar.merge_sidecar(record, {"human_repair_minutes": 12})
    assert "human_repair_minutes" not in record
    assert merged["human_repair_minutes"] == 12.0


def test_merged_record_scores_human_fields():
    record = {"checkpoints": [{"passed": ["t1", "t2"], "failing": []}], "features": 5}
    merged = human_sidecar.merge_sidecar(
        record, {"integration_debt": 2, "human_repair_minutes": 0.0})
    score = score_arm(merged)
    assert score.integration_debt == 2
    assert score.human_repair_minutes == 0.0
