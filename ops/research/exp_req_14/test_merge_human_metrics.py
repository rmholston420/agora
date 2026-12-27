import json
from pathlib import Path

import pytest

from exp_req_14.merge_human_metrics import main, merge_records, validate_human_metrics

GOOD = {
    "reviewer": "Rob Holston",
    "date": "2026-12-26",
    "blinding": {"review-1": "A", "review-2": "B"},
    "arm_A": {"integration_debt": 0, "human_repair_minutes": 10.0},
    "arm_B": {"integration_debt": 9, "human_repair_minutes": 10.0},
}


def test_validate_accepts_template():
    m = validate_human_metrics(json.loads(json.dumps(GOOD)))
    assert m["arm_A"] == {"integration_debt": 0, "human_repair_minutes": 10.0}


def test_validate_rejects_partial():
    bad = json.loads(json.dumps(GOOD))
    bad["arm_B"]["human_repair_minutes"] = None
    with pytest.raises(ValueError, match="non-null"):
        validate_human_metrics(bad)


def test_validate_rejects_negative_and_bool():
    for field, value in [("integration_debt", -1), ("human_repair_minutes", True)]:
        bad = json.loads(json.dumps(GOOD))
        bad["arm_A"][field] = value
        with pytest.raises(ValueError):
            validate_human_metrics(bad)


def test_merge_does_not_mutate_inputs():
    a, b = {"arm": "A"}, {"arm": "B"}
    ma, mb = merge_records(a, b, validate_human_metrics(GOOD))
    assert "integration_debt" not in a and ma["integration_debt"] == 0
    assert mb["human_repair_minutes"] == 10.0


ROOT = Path(__file__).resolve().parents[3]  # ops/research/exp_req_14 -> repo root
ARM_A = ROOT / "ops/research/exp_req_14/runs/armA-20261226.json"
ARM_B = ROOT / "ops/research/exp_req_14/runs/armB-20261226.json"


def test_main_merges_copies_and_judges(tmp_path, capsys):
    arm_a = json.loads(ARM_A.read_text())
    arm_b = json.loads(ARM_B.read_text())
    human = tmp_path / "human.json"
    human.write_text(json.dumps(GOOD))
    rc = main([
        str(human),
        "--arm-a", str(ARM_A),
        "--arm-b", str(ARM_B),
        "--out-dir", str(tmp_path / "merged"),
    ])
    assert rc == 0
    out = capsys.readouterr().out
    assert "verdict: flip-to-b-or-narrower-c" in out  # tied repairs, both acceptance 1.0
    merged = json.loads((tmp_path / "merged" / "armA-human-merged.json").read_text())
    assert merged["integration_debt"] == 0
    # raw record untouched
    assert "integration_debt" not in json.loads(ARM_A.read_text())
