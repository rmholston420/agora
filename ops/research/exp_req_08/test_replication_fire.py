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


def test_completion_window_17_queries_51_records_real_corpus():
    # Batch-6 #5: full completion window (queries 8..24) with the real
    # corpus/retrieval and a fake answer fn — 51 records, global
    # indices 8..24, non-empty evidence on every record.
    import sys, json
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from leg2_retrieval import load_corpus, one_shot, dedup_by_source
    from gold_materialize import materialize

    passages, vecs, ids, qvecs = load_corpus()
    by_id = {p["id"]: p for p in passages}
    root = Path(__file__).resolve().parents[3]
    all_queries = json.loads((root / "docs/research/exp-req-08-corpus/queries.json").read_text())["queries"]
    queries = all_queries[8:25]
    assert len(queries) == 17
    evidence = [[by_id[pid] for pid in dedup_by_source(one_shot(qvecs[8 + qi], vecs, ids), by_id)]
                for qi in range(len(queries))]
    records = run_replication(queries, evidence, materialize(),
                              lambda prompt: "cites [p-0002]",
                              draws=1, gate_pass=True, query_offset=8)
    assert len(records) == 51  # 17 queries x 3 arms x 1 draw
    assert sorted({r["query_index"] for r in records}) == list(range(8, 25))
    assert all(evidence)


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
