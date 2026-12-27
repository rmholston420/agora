"""EXP REQ 08 Leg 2 candidate mining: scan a passages JSONL (same schema
as docs/research/exp-req-08-corpus/passages.jsonl) for same-paper
POS-only / NEG passage pairs using the frozen polarity rules.

The frozen corpus yields 0 pairs (see runs/leg2-expansion-audit-*.json),
so Leg 2 expansion needs NEW papers. Mine any OpenAlex-sourced batch
with this script; candidates are UNVERIFIED until a human checks the
abstracts (verified: False on every candidate by construction).

Usage:
  PYTHONPATH=. python3 -m exp_req_08.leg2_mine --passages batch.jsonl --out candidates.json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from exp_req_08.polarity_conflict import same_paper_conflicts


def mine(path: Path) -> dict:
    passages = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    conflicts = same_paper_conflicts(passages)
    return {
        "source": str(path),
        "n_passages": len(passages),
        "n_papers": len({p.get("paper_id") for p in passages}),
        "n_candidates": len(conflicts),
        "candidates": [
            {
                "paper_id": c["paper_id"],
                "pos_passage_id": c["polarity"]["pos"],
                "neg_passage_id": c["polarity"]["neg"],
                "verified": False,
            }
            for c in conflicts
        ],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--passages", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    result = mine(args.passages)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"mined {result['n_passages']} passages from {result['n_papers']} papers: "
          f"{result['n_candidates']} UNVERIFIED candidates -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
