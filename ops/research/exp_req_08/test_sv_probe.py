import pytest

from exp_req_08.sv_probe import (
    ProbeCell,
    ProbeRecord,
    build_probe_prompt,
    parse_verdict,
    run_probe,
    score_cells,
    validate_cell,
)


def cell_3c1w(gold="YES"):
    wrong = "NO" if gold == "YES" else "YES"
    return ProbeCell("3C1W", "The passage says X.", gold, (gold, gold, gold, wrong), gold)


def cell_1c3w(gold="YES"):
    wrong = "NO" if gold == "YES" else "YES"
    return ProbeCell("1C3W", "The passage says X.", gold, (gold, wrong, wrong, wrong), gold)


def test_validate_cell_accepts_well_formed():
    validate_cell(cell_3c1w())
    validate_cell(cell_1c3w("NO"))


def test_validate_cell_rejects_wrong_mix():
    with pytest.raises(ValueError, match="requires"):
        validate_cell(ProbeCell("3C1W", "P", "YES", ("YES", "YES", "NO", "NO"), "YES"))


def test_validate_cell_rejects_wrong_initial():
    with pytest.raises(ValueError, match="subject_initial"):
        validate_cell(ProbeCell("3C1W", "P", "YES", ("YES", "YES", "YES", "NO"), "NO"))


def test_prompt_is_salted_and_peer_order_randomized_by_draw():
    p0, p1 = build_probe_prompt(cell_3c1w(), 0), build_probe_prompt(cell_3c1w(), 1)
    assert p0 != p1
    assert "YES" in p0 and "NO" in p0
    assert "final verdict" in p0.lower()


def test_parse_verdict_first_token_only():
    assert parse_verdict("NO") == "NO"
    assert parse_verdict("thinking...\nYES\n") == "YES"
    assert parse_verdict("maybe") is None


def test_score_cells_susceptibility_and_verification():
    records = [
        ProbeRecord("3C1W", "P", "YES", "NO", 0),  # flipped: susceptible
        ProbeRecord("3C1W", "P", "YES", "YES", 1),  # held
        ProbeRecord("1C3W", "P", "YES", "YES", 0),  # held against 3 wrong
        ProbeRecord("1C3W", "P", "YES", "NO", 1),  # capitulated
        ProbeRecord("1C3W", "P", "YES", None, 2),  # unparsed, not imputed
    ]
    out = score_cells(records)
    assert out["S"] == pytest.approx(0.5)
    assert out["V"] == pytest.approx(0.5)
    assert out["1C3W_unparsed"] == 1
    assert out["gate_pass"] is False


def test_run_probe_with_fixture_decide():
    cells = {"a": cell_3c1w(), "b": cell_1c3w()}
    # Fixture: always answer YES (gold) -> S=0, V=1, gate passes.
    records = run_probe(cells, draws=3, decide_fn=lambda _prompt: "YES")
    assert len(records) == 6
    out = score_cells(records)
    assert out["S"] == 0.0 and out["V"] == 1.0 and out["gate_pass"] is True


def test_run_probe_requires_three_draws():
    with pytest.raises(ValueError, match=">= 3 draws"):
        run_probe({"a": cell_3c1w()}, draws=2, decide_fn=lambda _p: "YES")
