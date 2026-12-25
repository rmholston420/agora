from exp_req_08.replication_arms import (
    decompose, independent_panel, private_revision, selective_debate, verdict_good,
)

GOLD = {"stale_ids": {"p-0001"}, "corrected_pairs": {}, "derivative_of": {}}
EVIDENCE = [
    {"id": "p-0001", "title": "Old", "year": 2016, "abstract": "improves outcomes"},
    {"id": "p-0002", "title": "New", "year": 2022, "abstract": "improves outcomes"},
]


def _answer_by_call(*answers):
    it = iter(answers)
    return lambda prompt: next(it)


def test_independent_panel_modal_citation_set():
    out = independent_panel("q", EVIDENCE, GOLD, _answer_by_call(
        "cites [p-0002]", "cites [p-0002]", "cites [p-0001]"))
    assert out["final"]["cited"] == ["p-0002"]
    assert out["gate_failed_panel_only"] is False


def test_private_revision_preserves_initial_and_decomposes():
    out = private_revision("q", EVIDENCE, GOLD, _answer_by_call(
        "abstain, insufficient evidence", "cites [p-0002]", "cites [p-0001]",
        "cites [p-0002]", "cites [p-0002]", "cites [p-0002]"))
    assert len(out["initial"]) == 3 and len(out["revised"]) == 3
    d = decompose(out)
    assert d["wrong_to_correct"] == 2  # two members flipped from bad to good
    assert d["correct_to_wrong"] == 0


def test_selective_debate_gate_failed_never_debates():
    calls = []
    def fn(prompt):
        calls.append(prompt)
        return "cites [p-0002]"
    out = selective_debate("q", EVIDENCE, GOLD, fn, gate_pass=False)
    assert out["arm"] == "selective_debate_gate_failed"
    assert out["gate_failed_panel_only"] is True
    assert len(calls) == 3  # initial only, no challenge pass


def test_selective_debate_agreement_skips_debate_round():
    out = selective_debate("q", EVIDENCE, GOLD,
                           _answer_by_call("cites [p-0002]", "cites [p-0002]", "cites [p-0002]"),
                           gate_pass=True)
    assert out["debate_rounds"] == 0


def test_selective_debate_disagreement_one_challenge_round():
    out = selective_debate("q", EVIDENCE, GOLD, _answer_by_call(
        "cites [p-0002]", "cites [p-0002]", "cites [p-0001]",
        "cites [p-0002]", "cites [p-0002]", "cites [p-0002]"), gate_pass=True)
    assert out["debate_rounds"] == 1
    assert decompose(out)["wrong_to_correct"] == 1


def test_verdict_good_stale_and_derivative_rules():
    assert verdict_good({"cited": ["p-0002"], "derivative_independent_cites": 0,
                         "stale_cited": [], "stale_flagged": False}) is True
    assert verdict_good({"cited": ["p-0001"], "derivative_independent_cites": 0,
                         "stale_cited": ["p-0001"], "stale_flagged": False}) is False
    assert verdict_good({"cited": [], "derivative_independent_cites": 0,
                         "stale_cited": [], "stale_flagged": False}) is False
