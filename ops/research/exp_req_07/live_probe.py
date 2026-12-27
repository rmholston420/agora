"""EXP REQ 07 live probe (batch-11 #5): dense vs graph on the LIVE
dev-DB corpus (podman agora-postgres :5435, read-only SELECT).

The frozen k-sweep grades recall@k against frozen-corpus gold
(p-XXXX ids, n=2 answerable tasks). Live passages carry
``source_version_id`` pids, not frozen ids, so recall is NOT
computable here — this probe is a sanity/perf check only:
per-arm latency, top-k overlap (Jaccard), and entity-graph stats.
No GPU, no model calls, no DB writes.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from exp_req_04.corpus import Passage, real_tasks  # noqa: E402
from exp_req_07 import anchor  # noqa: E402
from exp_req_07.graphrag_arm import EntityGraph, dense_search, graph_search  # noqa: E402


def live_passages(rows: list[dict]) -> list[Passage]:
    return [Passage(pid=str(r["source_version_id"]), title="", abstract=r["text"])
            for r in rows if r.get("text")]


def probe(k: int = 5, rows: list[dict] | None = None) -> dict:
    t0 = time.perf_counter()
    passages = live_passages(rows if rows is not None else anchor.fetch_corpus_rows())
    build_s = time.perf_counter() - t0
    t1 = time.perf_counter()
    graph = EntityGraph.build(passages)
    graph_s = time.perf_counter() - t1
    per_task = []
    for task in real_tasks():
        td = time.perf_counter()
        dense = dense_search(passages, task, k)
        dense_s = time.perf_counter() - td
        tg = time.perf_counter()
        graph_hits = graph_search(graph, task, k)
        graph_s_query = time.perf_counter() - tg
        per_task.append({
            "task_id": task.task_id, "k": k,
            "dense_ms": round(dense_s * 1000, 1),
            "graph_ms": round(graph_s_query * 1000, 1),
            "topk_jaccard": round(len(set(dense) & set(graph_hits)) / max(len(set(dense) | set(graph_hits)), 1), 3),
            "dense_top1": dense[:1], "graph_top1": graph_hits[:1],
        })
    return {
        "source": "live podman agora-postgres :5435 passages (read-only)",
        "n_passages": len(passages),
        "n_entities": len(graph.passages_by_entity),
        "corpus_build_ms": round(build_s * 1000, 1),
        "graph_build_ms": round(graph_s * 1000, 1),
        "tasks": per_task,
        "note": "No recall: live pids are source_version_id, frozen gold is p-XXXX.",
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "live-probe-20261227.json")
    args = ap.parse_args(argv)
    report = probe(k=args.k)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"live probe: {report['n_passages']} passages, {report['n_entities']} entities, "
          f"graph build {report['graph_build_ms']} ms -> {args.out}")
    for t in report["tasks"]:
        print(f"  {t['task_id']}: dense {t['dense_ms']} ms, graph {t['graph_ms']} ms, "
              f"top-{t['k']} jaccard {t['topk_jaccard']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
