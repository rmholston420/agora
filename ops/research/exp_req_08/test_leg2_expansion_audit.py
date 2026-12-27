import json

from exp_req_08.leg2_expansion_audit import audit


def _p(paper_id, abstract):
    return {"id": f"{paper_id}-1", "paper_id": paper_id, "abstract": abstract}


def test_audit_detects_paper_with_both_polarities():
    passages = [
        _p("p1", "Our method improves accuracy."),
        _p("p1", "The treatment shows no significant improvement."),
        _p("p2", "Neutral description only."),
    ]
    result = audit(passages)
    assert result["papers_with_both_posonly_and_neg"] == 1
    assert result["both_paper_ids"] == ["p1"]
    assert result["n_same_paper_conflicts"] == 1
    assert result["n_multi_passage_papers"] == 1
    assert "re-run label_packet" in result["conclusion"]


def test_audit_zero_when_no_shared_paper():
    passages = [
        _p("p1", "Our method improves accuracy."),
        _p("p2", "The treatment shows no significant improvement."),
    ]
    result = audit(passages)
    assert result["papers_with_both_posonly_and_neg"] == 0
    assert result["n_same_paper_conflicts"] == 0
    assert "NEW papers" in result["conclusion"]
    # both-marker passages (POS+NEG in one abstract) do not count as pairs
    both = audit([_p("p9", "It improves accuracy but shows no significant improvement.")])
    assert both["both_marker_passages"] == 1
    assert both["papers_with_both_posonly_and_neg"] == 0


def test_audit_banked_real_corpus():
    # The banked 2026-12-27 audit is a checked-in fact: frozen corpus = 0 pairs.
    import pathlib
    path = pathlib.Path(__file__).resolve().parents[1] / "exp_req_08" / "runs" / "leg2-expansion-audit-20261227.json"
    if path.exists():
        data = json.loads(path.read_text())
        assert data["papers_with_both_posonly_and_neg"] == 0
        assert data["n_same_paper_conflicts"] == 0
        assert data["n_passages"] == 477
