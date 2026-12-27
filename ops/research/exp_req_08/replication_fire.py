"""EXP REQ 08 replication fire driver (B2/B4/B6).

Retrieves once per query via the frozen `one_shot` (top-k, dedup by
source), then runs independent_panel / private_revision /
selective_debate with the same evidence. The selective_debate gate
is read from the S/V probe result file (fail-closed: missing file
or gate_pass != true -> selective_debate degrades to panel-only,
never debates).

Usage (live, --live required):
    python3 -m exp_req_08.replication_fire --live --draws 3 \
        --probe-result exp_req_08/runs/sv-probe-2026-12-25.json \
        --out exp_req_08/runs/replication-2026-12-25.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from leg2_fire import live_answer  # noqa: E402
from leg2_retrieval import dedup_by_source, load_corpus, one_shot  # noqa: E402
from gold_materialize import materialize  # noqa: E402
from replication_arms import decompose, independent_panel, private_revision, selective_debate  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]


def gate_pass_from_probe(path: str | Path) -> bool:
    """Fail-closed: only an explicit gate_pass=true in the probe
    result file authorizes debate entry."""
    try:
        return json.loads(Path(path).read_text())["scores"]["gate_pass"] is True
    except Exception:
        return False


def run_replication(queries, evidence_by_query, gold, answer_fn, *, draws: int = 1,
                    draw_offset: int = 0, query_offset: int = 0, gate_pass: bool) -> list[dict]:
    records = []
    for qi, query in enumerate(queries):
        evidence = evidence_by_query[qi]
        for draw in range(draw_offset, draw_offset + draws):
            for name, outcome in (
                ("independent_panel", independent_panel(query, evidence, gold, answer_fn, draw=draw)),
                ("private_revision", private_revision(query, evidence, gold, answer_fn, draw=draw)),
                ("selective_debate", selective_debate(query, evidence, gold, answer_fn, draw=draw,
                                                      gate_pass=gate_pass)),
            ):
                records.append({
                    "arm": name, "query_index": qi + query_offset, "query": query, "draw": draw,
                    "gate_pass": gate_pass,
                    "decomposition": decompose(outcome),
                    "final_good": outcome["final"].get("cited") is not None and
                    bool(outcome["final"]["cited"]) and
                    not outcome["final"]["derivative_independent_cites"] and
                    (not outcome["final"]["stale_cited"] or outcome["final"]["stale_flagged"]),
                    "debate_rounds": outcome.get("debate_rounds"),
                    "gate_failed_panel_only": outcome.get("gate_failed_panel_only", False),
                })
    return records


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--draws", type=int, default=3)
    parser.add_argument("--draw-offset", type=int, default=0)
    parser.add_argument("--max-queries", type=int, default=25,
                        help="deterministic prefix subset (first N queries); "
                             "fire uses 8 to bound the burn while keeping >=3 draws/cell")
    parser.add_argument("--query-offset", type=int, default=0,
                        help="start at this global query index (completion fires use 8 "
                             "to fire only the 17 queries the 2026-12-25 fire missed)")
    parser.add_argument("--query-count", type=int, default=None,
                        help="number of queries from --query-offset (default: --max-queries "
                             "minus --query-offset, preserving the prefix behaviour)")
    parser.add_argument("--probe-result", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    passages, vecs, ids, qvecs = load_corpus()
    by_id = {p["id"]: p for p in passages}
    gold = materialize()
    queries = json.loads((ROOT / "docs/research/exp-req-08-corpus/queries.json").read_text())["queries"]
    count = args.query_count if args.query_count is not None else args.max_queries - args.query_offset
    if args.query_offset < 0 or count < 0 or args.query_offset + count > len(queries):
        raise SystemExit(f"query window [{args.query_offset}, {args.query_offset + count}) "
                         f"out of range for {len(queries)} queries")
    queries = queries[args.query_offset: args.query_offset + count]
    evidence_by_query = [[by_id[pid] for pid in dedup_by_source(one_shot(qvecs[qi + args.query_offset], vecs, ids), by_id)]
                         for qi in range(len(queries))]
    records = run_replication(queries, evidence_by_query, gold, live_answer,
                              draws=args.draws, draw_offset=args.draw_offset,
                              query_offset=args.query_offset,
                              gate_pass=gate_pass_from_probe(args.probe_result))
    Path(args.out).write_text(json.dumps(records, indent=2), encoding="utf-8")
    print(f"wrote {len(records)} records to {args.out} "
          f"(gate_pass={gate_pass_from_probe(args.probe_result)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
