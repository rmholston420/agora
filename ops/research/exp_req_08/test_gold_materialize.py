import json

from exp_req_08.gold_materialize import (
    corrected_pairs,
    load_passages,
    materialize,
    verbatim_pairs,
)


def test_verbatim_pairs_reproduce_frozen_annotation():
    pairs = verbatim_pairs(load_passages())
    assert len(pairs) == 15
    assert all(len(v) == 2 for v in pairs.values())
    assert pairs["c-00"] == ["p-0001", "p-0002"]


def test_verbatim_anchor_defect_detected():
    gold = materialize()
    assert gold["verbatim_anchor_defect"] is True
    assert gold["verbatim_anchor_ids"] == ["p-0001"]


def test_corrected_pairs_use_distinct_negatives():
    pairs = corrected_pairs(load_passages())
    assert len(pairs) == 15
    negatives = [v[1] for v in pairs.values()]
    assert len(set(negatives)) == len(negatives)  # no repeated anchor
    assert len({tuple(v) for v in pairs.values()}) == 15


def test_materialize_counts_match_manifest():
    gold = materialize()
    assert gold["stratum_counts"] == {
        "answerable": 199, "stale": 154, "derivative": 20, "unanswerable": 104,
    }
    assert len(gold["queries"]) == 25
    assert len(gold["derivative_of"]) == 20
    assert all(isinstance(v, str) and v.startswith("p-") for v in gold["derivative_of"].values())
