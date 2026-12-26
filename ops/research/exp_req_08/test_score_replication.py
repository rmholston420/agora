import pytest

from exp_req_08.replication_fire import run_replication
from exp_req_08.score_replication import main, score_replication

GOLD = {"stale_ids": {"p-0001"}, "corrected_pairs": {}, "derivative_of": {}}
EVIDENCE = [
    {"id": "p-0001", "title": "Old", "year": 2016, "abstract": "improves outcomes"},
    {"id": "p-0002", "title": "New", "year": 2022, "abstract": "improves outcomes"},
]


def _cyclic(*answers):
    it = iter(answers * 20)
    return lambda prompt: next(it)


def test_fire_to_scorer_roundtrip():
    """Records produced by run_replication score without shape errors."""
    records = run_replication(["q"], [EVIDENCE], GOLD,
                              _cyclic("cites [p-0002]", "cites [p-0001]"),
                              draws=2, gate_pass=True)
    report = score_replication(records)
    assert report["n_records"] == 6 and report["gate_pass"] is True
    assert set(report["per_arm"]) == {"independent_panel", "private_revision",
                                       "selective_debate"}
    for arm in report["per_arm"].values():
        assert 0.0 <= arm["good_rate"] <= 1.0
        assert arm["n"] == 2


def test_cli_scores_records_file(tmp_path):
    records = run_replication(["q"], [EVIDENCE], GOLD, _cyclic("cites [p-0002]"),
                              draws=1, gate_pass=True)
    import json
    src = tmp_path / "records.json"
    src.write_text(json.dumps(records))
    out = tmp_path / "report.json"
    assert main([str(src), "--out", str(out)]) == 0
    assert json.loads(out.read_text())["n_records"] == 3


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
