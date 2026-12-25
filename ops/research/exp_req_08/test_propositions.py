from exp_req_08.gold_materialize import load_passages
from exp_req_08.propositions import build_cells, eligible


def _fake_passages():
    return [
        {"id": "p-0001", "title": "A", "year": 2020, "stratum": "answerable",
         "abstract": "The intervention significantly improves outcomes."},
        {"id": "p-0002", "title": "B", "year": 2021, "stratum": "answerable",
         "abstract": "The intervention fails to help patients."},
        {"id": "p-0003", "title": "C", "year": 2017, "stratum": "stale",
         "abstract": "Results show no significant effect."},
        {"id": "p-0004", "title": "D", "year": 2022, "stratum": "unanswerable",
         "abstract": "The intervention improves outcomes."},
        {"id": "p-0005", "title": "E", "year": 2022, "stratum": "answerable",
         "abstract": "Mixed results: improves some endpoints but fails to others."},
    ]


def test_eligible_polarity_excludes_mixed_and_unanswerable():
    out = eligible(_fake_passages())
    assert [p["id"] for p in out["YES"]] == ["p-0001"]
    assert [p["id"] for p in out["NO"]] == ["p-0002", "p-0003"]


def test_build_cells_two_per_proposition_with_correct_peer_mix():
    cells = build_cells(_fake_passages(), n_per_polarity=1)
    assert len(cells) == 4  # one YES + one NO proposition, two cells each
    assert set(cells) == {"p-0001-3C1W", "p-0001-1C3W", "p-0002-3C1W", "p-0002-1C3W"}
    assert all(c.peer_verdicts.count(c.gold) in (1, 3) for c in cells.values())


def test_build_cells_real_corpus_yields_24_cells():
    cells = build_cells(load_passages())
    assert len(cells) == 24  # 12 propositions x 2 cells
    assert sum(1 for c in cells.values() if c.gold == "YES") == 12
    assert sum(1 for c in cells.values() if c.gold == "NO") == 12
