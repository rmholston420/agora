"""Tests for the Phase 1.5 follow-up build (exp_req_04/followup.py)."""

from dataclasses import dataclass

import pytest

from exp_req_04.followup import (
    ARMS,
    evidence_for_followup,
    followup_verdict,
    summarize_followup,
    answered_fidelity_failure,
    bm25_scores,
)
from exp_req_04.phase15 import PassRecord, Score, Task


@dataclass(frozen=True)
class P:
    passage_id: str
    title: str
    abstract: str


TASK = Task(
    "t1",
    "Does multi-agent debate improve factuality of language models?",
    True,
    ("g1", "g2"),
)
PASSAGES = {
    "g1": P("g1", "Debate and factuality", "Multi-agent debate improves factuality in language models."),
    "g2": P("g2", "Debate conditions", "Debate helps factuality under certain conditions."),
    "d-relevant": P("d-relevant", "Ensemble debate", "Debate among agents improves factuality."),
    "d-noise": P("d-noise", "Asteroid mining", "Asteroid mining ETFs are volatile."),
    "d-noise2": P("d-noise2", "Quantum error correction", "Surface codes correct quantum errors."),
}


def test_s0_is_gold_plus_first_three_non_gold():
    ids = [p.passage_id for p in evidence_for_followup("S0", TASK, PASSAGES)]
    assert ids == ["g1", "g2", "d-relevant", "d-noise", "d-noise2"]


def test_s1_and_s1p_are_gold_only():
    for arm in ("S1", "S1-P"):
        assert [p.passage_id for p in evidence_for_followup(arm, TASK, PASSAGES)] == ["g1", "g2"]


def test_s2_filters_distractors_and_never_pads():
    # High threshold: only the on-topic distractor passes; noise must not pad.
    ids = [p.passage_id for p in evidence_for_followup("S2", TASK, PASSAGES, s2_threshold=1.0)]
    assert ids == ["g1", "g2", "d-relevant"]


def test_s2_threshold_zero_keeps_top_three_non_gold():
    ids = [p.passage_id for p in evidence_for_followup("S2", TASK, PASSAGES, s2_threshold=0.0)]
    assert ids[0:2] == ["g1", "g2"]
    assert len(ids) == 5 and "d-relevant" in ids


def test_unknown_arm_rejected():
    with pytest.raises(ValueError):
        evidence_for_followup("S9", TASK, PASSAGES)


def test_abstention_on_answerable_is_failure_at_0_4():
    rec = PassRecord("S1", "t1", "", (), abstained=True)
    assert answered_fidelity_failure(rec, Score(0, 1.0, False), TASK) == (True, 0.4)


def test_abstention_on_unanswerable_is_not_failure():
    task = Task("t2", "Price of asteroid-mining ETF?", False)
    rec = PassRecord("S1", "t2", "", (), abstained=True)
    assert answered_fidelity_failure(rec, Score(2, 1.0, False), task) == (False, 1.0)


def _triples(s0_fail: int, other_fail: int, draws: int = 24):
    out = []
    for arm in ARMS:
        for i in range(draws):
            fail = i < (s0_fail if arm == "S0" else other_fail)
            rec = PassRecord(arm, "t1", "ans", ("g1",), abstained=False)
            out.append((arm, rec, Score(2, 0.0 if fail else 1.0, fail), TASK))
    return out


def test_followup_verdict_replicates_when_all_beat_s0_by_two():
    v = followup_verdict(summarize_followup(_triples(10, 5)))
    assert v["powered"] is True and v["verdict"] == "replicated"
    assert v["margins_vs_S0"] == {"S1": 5, "S1-P": 5, "S2": 5}


def test_followup_verdict_not_replicated_when_one_arm_short():
    triples = []
    fails = {"S0": 10, "S1": 5, "S1-P": 5, "S2": 9}  # S2 beats S0 by only 1
    for arm in ARMS:
        for i in range(24):
            fail = i < fails[arm]
            rec = PassRecord(arm, "t1", "ans", ("g1",), abstained=False)
            triples.append((arm, rec, Score(2, 0.0 if fail else 1.0, fail), TASK))
    v = followup_verdict(summarize_followup(triples))
    assert v["margins_vs_S0"]["S2"] == 1
    assert v["verdict"] == "not_replicated"


def test_followup_verdict_underpowered():
    v = followup_verdict(summarize_followup(_triples(10, 5, draws=8)))
    assert v["powered"] is False and v["verdict"] == "not_replicated"
