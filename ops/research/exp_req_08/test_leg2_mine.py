from pathlib import Path

from exp_req_08.leg2_mine import mine


def _p(pid, paper, abstract):
    return {"id": pid, "paper_id": paper, "abstract": abstract}


def test_mine_finds_same_paper_pair_unverified(tmp_path):
    batch = tmp_path / "batch.jsonl"
    batch.write_text("\n".join([
        _json(_p("p-1", "W1", "Our method improves accuracy substantially.")),
        _json(_p("p-2", "W1", "The treatment shows no significant improvement.")),
        _json(_p("p-3", "W2", "Our method improves accuracy substantially.")),
    ]) + "\n", encoding="utf-8")
    result = mine(batch)
    assert result["n_passages"] == 3 and result["n_papers"] == 2
    assert result["n_candidates"] == 1
    assert result["candidates"][0]["paper_id"] == "W1"
    assert result["candidates"][0]["verified"] is False


def test_mine_frozen_corpus_zero():
    root = Path(__file__).resolve().parents[3]
    result = mine(root / "docs/research/exp-req-08-corpus/passages.jsonl")
    assert result["n_passages"] == 477
    assert result["n_candidates"] == 0


def _json(obj):
    import json
    return json.dumps(obj)
