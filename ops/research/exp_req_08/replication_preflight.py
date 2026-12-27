#!/usr/bin/env python3
"""EXP REQ 08 replication pre-flight (read-only, fail-closed).

Verifies every precondition for a `replication_fire.py --live`
slice except the :8090 calls themselves: corpus loads, gold
materializes, retrieval evidence resolves for every query in
the requested prefix, and the S/V probe gate is an explicit
`gate_pass=true`. No model calls, no writes. Run from
~/dev/agora/ops/research:

    python3 -m exp_req_08.replication_preflight --max-queries 25
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from gold_materialize import materialize  # noqa: E402
from leg2_retrieval import dedup_by_source, load_corpus, one_shot  # noqa: E402
from replication_fire import gate_pass_from_probe  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-queries", type=int, default=25)
    parser.add_argument("--probe-result", default="exp_req_08/runs/sv-probe-2026-12-25.json")
    args = parser.parse_args(argv)

    reds: list[str] = []
    greens: list[str] = []

    def check(name: str, ok: bool) -> None:
        (greens if ok else reds).append(name)

    try:
        passages, vecs, ids, qvecs = load_corpus()
        check(f"corpus loads ({len(passages)} passages)", len(passages) > 0 and len(vecs) == len(passages))
    except Exception as exc:  # noqa: BLE001
        print(f"RED corpus load failed: {exc}")
        return 1
    try:
        gold = materialize()
        check(f"gold materializes ({len(gold)} entries)", len(gold) > 0)
    except Exception as exc:  # noqa: BLE001
        reds.append(f"gold materialize failed: {exc}")
        gold = {}
    queries = json.loads((ROOT / "docs/research/exp-req-08-corpus/queries.json").read_text())["queries"]
    check(f"query prefix available ({args.max_queries} <= {len(queries)})", 0 < args.max_queries <= len(queries))
    by_id = {p["id"]: p for p in passages}
    unresolved = 0
    for qi in range(min(args.max_queries, len(queries))):
        evidence = [by_id[pid] for pid in dedup_by_source(one_shot(qvecs[qi], vecs, ids), by_id)]
        if not evidence:
            unresolved += 1
    check(f"retrieval resolves evidence for all {min(args.max_queries, len(queries))} queries",
          unresolved == 0)
    probe_path = ROOT / "ops/research" / args.probe_result
    check(f"probe gate pass ({args.probe_result})", gate_pass_from_probe(probe_path))

    for name in greens:
        print(f"GREEN {name}")
    for name in reds:
        print(f"RED {name}")
    return 1 if reds else 0


if __name__ == "__main__":
    raise SystemExit(main())
