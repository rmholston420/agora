import json

from exp_req_08.replication_fire import gate_pass_from_probe, run_replication

GOLD = {"stale_ids": {"p-0001"}, "corrected_pairs": {}, "derivative_of": {}}
EVIDENCE = [
    {"id": "p-0001", "title": "Old", "year": 2016, "abstract": "improves outcomes"},
    {"id": "p-0002", "title": "New", "year": 2022, "abstract": "improves outcomes"},
]


def _cyclic(*answers):
    it = iter(answers * 20)
    return lambda prompt: next(it)


def test_gate_pass_fail_closed_on_missing_or_bad_file(tmp_path):
    assert gate_pass_from_probe(tmp_path / "nope.json") is False
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"scores": {"gate_pass": False}}))
    assert gate_pass_from_probe(bad) is False
    good = tmp_path / "good.json"
    good.write_text(json.dumps({"scores": {"gate_pass": True}}))
    assert gate_pass_from_probe(good) is True


def test_run_replication_three_arms_per_query_draw():
    records = run_replication(["q"], [EVIDENCE], GOLD,
                              _cyclic("cites [p-0002]", "cites [p-0001]"),
                              draws=2, gate_pass=True)
    assert len(records) == 6  # 3 arms x 2 draws
    assert {r["arm"] for r in records} == {"independent_panel", "private_revision", "selective_debate"}
    assert all("decomposition" in r for r in records)
    assert all(r["gate_pass"] is True for r in records)


def test_run_replication_query_offset_stamps_global_index():
    # Completion fires (queries 8..24 after the 2026-12-25 prefix fire) must
    # record global query_index, not window-local 0..n-1.
    records = run_replication(["q8", "q9"], [EVIDENCE, EVIDENCE], GOLD,
                              (lambda prompt: "cites [p-0002]"), draws=1, gate_pass=True,
                              query_offset=8)
    assert len(records) == 6  # 2 queries x 3 arms x 1 draw
    assert {r["query_index"] for r in records} == {8, 9}
    assert {r["query"] for r in records if r["query_index"] == 9} == {"q9"}


def test_run_replication_gate_failed_flags_selective_debate():
    records = run_replication(["q"], [EVIDENCE], GOLD,
                              _cyclic("cites [p-0002]"), draws=1, gate_pass=False)
    sd = next(r for r in records if r["arm"] == "selective_debate")
    assert sd["gate_failed_panel_only"] is True
    assert sd["debate_rounds"] is None
