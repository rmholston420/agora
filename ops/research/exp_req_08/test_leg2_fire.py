import pytest

from exp_req_08.gold_materialize import materialize
from exp_req_08.leg2_fire import build_answer_prompt, run_arm, score_answer
from exp_req_08.leg2_retrieval import load_corpus


def test_prompt_salted_per_arm_query_draw():
    p = [{"id": "p-0001", "title": "T", "year": 2015, "abstract": "a"}]
    a = build_answer_prompt("q", p, "one_shot", 0)
    b = build_answer_prompt("q", p, "one_shot", 1)
    c = build_answer_prompt("q", p, "mechanical", 0)
    assert a != b and a != c
    assert "flag it as stale" in a and "[p-0001]" in a


def test_score_answer_stale_flag_and_contradiction():
    gold = materialize()
    stale = gold["stale_ids"][0]
    pair = next(iter(gold["corrected_pairs"].values()))
    answer = f"Evidence [p-0001] and [{pair[0]}] vs [{pair[1]}]. The {stale} source is stale."
    score = score_answer(answer, [stale, *pair], gold)
    assert score["contradiction_pairs_both_sides"] == 1
    assert stale in score["stale_cited"] and score["stale_flagged"] is True


def test_score_answer_derivative_independent_without_base():
    gold = materialize()
    derivative, base = next(iter(gold["derivative_of"].items()))
    score = score_answer(f"See [{derivative}] for support.", [derivative], gold)
    assert score["derivative_independent_cites"] == 1
    score2 = score_answer(f"[{derivative}] duplicates [{base}].", [derivative, base], gold)
    assert score2["derivative_independent_cites"] == 0


def test_run_arm_dry_with_canned_answers():
    passages, vecs, ids, qvecs = load_corpus()
    gold = materialize()
    records = run_arm(
        "one_shot", passages, vecs, ids, qvecs, ["multiagent debate factuality"], gold,
        answer_fn=lambda prompt: "Debate helps factuality [p-0002].", draws=1,
    )
    assert len(records) == 1 and records[0]["arm"] == "one_shot"
    assert len(records[0]["retrieved"]) == 5


def test_main_requires_live_flag():
    from exp_req_08.leg2_fire import main
    with pytest.raises(SystemExit):
        main(["--out", "/tmp/x.json"])
