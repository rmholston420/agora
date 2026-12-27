import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from exp_req_07.graphrag_arm import EntityGraph, run_comparison, summarize, sweep  # noqa: E402
from exp_req_04.corpus import load_corpus  # noqa: E402


def test_graph_builds_from_frozen_corpus():
    graph = EntityGraph.build(load_corpus())
    assert len(graph.entities_by_passage) == 477
    assert graph.entities_by_passage["p-0026"]  # multi-agent debate passage has entities


def test_comparison_deterministic_and_scored():
    first = run_comparison(k=5)
    second = run_comparison(k=5)
    assert [(r.arm, r.task_id, r.retrieved) for r in first] == [
        (r.arm, r.task_id, r.retrieved) for r in second
    ]
    summary = summarize(first)
    assert summary["dense"]["tasks_scored"] == 2
    assert summary["graph"]["tasks_scored"] == 2
    assert summary["dense"]["unanswerable"] == 1  # asteroid-mining-etf excluded from recall
    assert summary["graph"]["unanswerable"] == 1
    # Baseline finding (do not tune away): graph underperforms dense at k=5.
    assert summary["dense"]["mean_recall"] > summary["graph"]["mean_recall"]


def test_k_sweep_graph_plateaus_dense_wins_every_k():
    results = sweep()
    assert set(results) == {3, 5, 10, 20, 30, 50}
    for k, summary in results.items():
        assert summary["dense"]["mean_recall"] > summary["graph"]["mean_recall"], k
    # Graph saturates: recall@10 == recall@20 == recall@50 (entity-overlap ceiling).
    assert results[10]["graph"]["mean_recall"] == results[20]["graph"]["mean_recall"] == results[50]["graph"]["mean_recall"] == 0.25
