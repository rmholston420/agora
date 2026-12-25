import numpy as np
import pytest

from exp_req_08.gold_materialize import materialize
from exp_req_08.leg2_retrieval import (
    dedup_by_source,
    follow_up_prompt,
    free_form,
    is_stop,
    load_corpus,
    mechanical,
    model_trigger,
    model_trigger_prompt,
    one_shot,
    score_retrieval,
    top_k,
)


def test_top_k_returns_k_ids():
    passages, vecs, ids, qvecs = load_corpus()
    assert len(top_k(qvecs[0], vecs, ids, 5)) == 5
    assert len(set(top_k(qvecs[0], vecs, ids, 5))) == 5


def test_one_shot_deterministic():
    passages, vecs, ids, qvecs = load_corpus()
    assert one_shot(qvecs[3], vecs, ids) == one_shot(qvecs[3], vecs, ids)


def test_mechanical_expands_and_stops_on_saturation():
    passages, vecs, ids, qvecs = load_corpus()
    by_id = {p["id"]: p for p in passages}
    result = mechanical(qvecs[0], vecs, ids, by_id)
    assert 1 <= result["rounds"] <= 3
    assert len(result["retrieved"]) >= 5
    assert result["retrieved"] == list(dict.fromkeys(result["retrieved"]))  # no dupes


def test_mechanical_with_zero_bar_runs_all_rounds():
    passages, vecs, ids, qvecs = load_corpus()
    by_id = {p["id"]: p for p in passages}
    result = mechanical(qvecs[0], vecs, ids, by_id, new_source_min=0)
    assert result["rounds"] == 3 and len(result["retrieved"]) == 15


def test_dedup_by_source_collapses_derivatives():
    passages, _, _, _ = load_corpus()
    by_id = {p["id"]: p for p in passages}
    gold = materialize()
    base = next(iter(gold["derivative_of"].values()))
    derivative = next(pid for pid, b in gold["derivative_of"].items() if b == base)
    assert dedup_by_source([base, derivative], by_id) == [base]


def test_score_retrieval_counts_both_sides():
    passages, vecs, ids, qvecs = load_corpus()
    by_id = {p["id"]: p for p in passages}
    gold = materialize()
    first_pair = next(iter(gold["corrected_pairs"].values()))
    score = score_retrieval(first_pair, gold, by_id)
    assert score["contradiction_pairs_both_sides"] == 1
    assert score["contradiction_pairs_total"] == 15


def test_free_form_stops_and_expands():
    passages, vecs, ids, qvecs = load_corpus()
    by_id = {p["id"]: p for p in passages}
    calls = {"n": 0}
    def decide(prompt):
        calls["n"] += 1
        return "STOP" if calls["n"] >= 2 else "surface code threshold"
    result = free_form("q", qvecs[0], vecs, ids, by_id,
                       decide_fn=decide, embed_fn=lambda text: qvecs[0])
    assert result["rounds"] == 2 and len(result["retrieved"]) == 5  # same vec -> no new ids


def test_model_trigger_continue_then_stop():
    passages, vecs, ids, qvecs = load_corpus()
    by_id = {p["id"]: p for p in passages}
    decisions = iter(["CONTINUE", "STOP"])
    result = model_trigger("q", qvecs[0], vecs, ids, by_id,
                           decide_fn=lambda prompt: next(decisions))
    assert result["rounds"] == 2 and len(result["retrieved"]) == 10


def test_model_trigger_stop_first_round():
    passages, vecs, ids, qvecs = load_corpus()
    by_id = {p["id"]: p for p in passages}
    result = model_trigger("q", qvecs[0], vecs, ids, by_id,
                           decide_fn=lambda prompt: "STOP")
    assert result["rounds"] == 1 and len(result["retrieved"]) == 5


def test_prompt_builders_name_round_and_budget():
    p = [{"id": "p-0001", "year": 2015}]
    assert "round 2" in follow_up_prompt("q", p, 2)
    assert "Budget remaining: 1000" in model_trigger_prompt("q", p, 1, 1000)


def test_free_form_prompt_offers_stop():
    # Regression: the pre-fix prompt never mentioned STOP, so the
    # free_form arm hit the round cap on every query by construction.
    prompt = follow_up_prompt("q", [{"id": "p-0001", "year": 2015}], 1)
    assert "STOP" in prompt
    assert "Prefer STOP" in prompt


@pytest.mark.parametrize("reply,expected", [
    ("STOP", True), ("stop.", True), ("STOP — evidence sufficient", True),
    ("No more searches needed", True), ("Sufficient evidence", True),
    ("What about 2019+ studies?", False), ("STOPPED clock", True),  # first-word rule, documented
    ("", False),
])
def test_is_stop_tolerant_parse(reply, expected):
    assert is_stop(reply) == expected
