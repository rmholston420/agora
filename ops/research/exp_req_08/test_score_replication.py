import pytest

from exp_req_08.score_replication import score_replication

ARMS = ("independent_panel", "private_revision", "selective_debate")


def _rec(arm, qi, draw, good, w2c=0, c2w=0, rounds=None, gate_failed=False):
    return {"arm": arm, "query_index": qi, "query": "q", "draw": draw, "gate_pass": True,
            "decomposition": {"wrong_to_correct": w2c, "correct_to_wrong": c2w,
                              "destructive": c2w, "net_corrected": w2c - c2w},
            "final_good": good, "debate_rounds": rounds,
            "gate_failed_panel_only": gate_failed}


def test_empty_refused():
    with pytest.raises(ValueError, match="no records"):
        score_replication([])


def test_per_arm_rates_and_decomposition():
    records = []
    for draw in range(3):
        records.append(_rec("independent_panel", 0, draw, good=draw < 2))
        records.append(_rec("private_revision", 0, draw, good=True, w2c=1))
        records.append(_rec("selective_debate", 0, draw, good=True, w2c=2, c2w=1, rounds=1))
    report = score_replication(records)
    assert report["n_records"] == 9 and report["queries"] == 1 and report["draws"] == 3
    assert report["per_arm"]["independent_panel"]["good_rate"] == pytest.approx(2 / 3)
    assert report["per_arm"]["private_revision"]["wrong_to_correct"] == 3
    sd = report["per_arm"]["selective_debate"]
    assert sd["destructive"] == 3 and sd["net_corrected"] == 3
    assert sd["debate_rounds"] == {"n_with_rounds": 3, "mean": 1.0}


def test_gate_failed_counted_separately():
    records = [_rec("selective_debate", 0, 0, good=True, rounds=None, gate_failed=True),
               _rec("selective_debate", 0, 1, good=True, rounds=1)]
    report = score_replication(records)
    sd = report["per_arm"]["selective_debate"]
    assert sd["gate_failed_panel_only"] == 1
    assert sd["debate_rounds"] == {"n_with_rounds": 1, "mean": 1.0}
