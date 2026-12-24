import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from exp_req_09_11_12.pilot import PilotRecord, flip_rule_09, flip_rule_11, flip_rule_12, summarize  # noqa: E402


def _r(row, arm, task, seconds, success, **kw):
    return PilotRecord(row=row, participant="op", arm=arm, task=task, seconds=seconds, success=success, **kw)


def test_pilot_n1_is_directional():
    s = summarize([_r("09", "A", "t1", 60.0, True, present_claims=5), _r("09", "B", "t1", 90.0, False, missed_claims=1, present_claims=5)])
    assert s["label"] == "DIRECTIONAL" and s["arms"]["A"]["success_rate"] == 1.0
    assert s["arms"]["B"]["missed_claim_rate"] == 0.2


def test_panel_gate_09():
    recs = [_r("09", "A", f"t{i}", 60.0, True, present_claims=5) for i in range(8)]
    recs = [PilotRecord(**{**r.__dict__, "participant": f"p{i}"}) for i, r in enumerate(recs)]
    assert summarize(recs)["label"] == "PANEL-ELIGIBLE"


def test_12_undo_rate_and_per_arm_gate():
    recs = [
        _r("12", "tiered", "t1", 30.0, True, correct_scope=True, undo_attempted=True, undo_success=True),
        _r("12", "global", "t1", 25.0, True, correct_scope=False, undo_attempted=True, undo_success=False),
    ]
    s = summarize(recs)
    assert s["arms"]["tiered"]["undo_success_rate"] == 1.0 and s["arms"]["global"]["undo_success_rate"] == 0.0
    assert s["label"] == "DIRECTIONAL"  # 1 participant per arm < 6


def test_flip_rule_09_directional():
    assert flip_rule_09({"A": {"median_seconds": 50, "missed_claim_rate": 0.1}, "B": {"median_seconds": 80, "missed_claim_rate": 0.2}}) == "proceed to panel"
    assert flip_rule_09({"A": {"median_seconds": 90, "missed_claim_rate": 0.1}, "B": {"median_seconds": 80, "missed_claim_rate": 0.2}}) == "redesign before recruiting"
    assert flip_rule_09({"A": {}}) == "INCOMPLETE"


def test_flip_rule_11_no_task_lost():
    assert flip_rule_11({"disclosure": {"success_rate": 1.0}, "flat": {"success_rate": 1.0}}) == "proceed to panel"
    assert flip_rule_11({"disclosure": {"success_rate": 0.5}, "flat": {"success_rate": 1.0}}) == "redesign before recruiting"
    assert flip_rule_11({"disclosure": {}}) == "INCOMPLETE"


def test_flip_rule_12_requires_3_of_3_undo():
    assert flip_rule_12({"1": {"undo_success_rate": 1.0, "undo_attempts": 3}}) == "proceed to panel"
    assert flip_rule_12({"1": {"undo_success_rate": 0.67, "undo_attempts": 3}}) == "redesign before recruiting"
    assert flip_rule_12({}) == "INCOMPLETE"


def test_from_dict_filters_unknown_fields():
    r = PilotRecord.from_dict({"row": "11", "participant": "p", "arm": "layered", "task": "t1", "seconds": 12.0, "success": True, "confusion_events": 2, "notes": "x"})
    assert r.confusion_events == 2
