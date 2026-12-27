"""EXP REQ 08 Leg 2 candidate-expansion audit (read-only, no model calls).

Re-proves, from the frozen corpus, why same_paper_conflicts yields 0:
counts POS-only / NEG / both-marker passages and papers, and the number
of papers carrying both a POS-only and a NEG passage. If that count is
0 the corpus genuinely lacks same-paper polarity pairs and the fix is
new papers (expansion), not a looser definition. Writes a JSON audit.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from exp_req_08.gold_materialize import NEG, POS, load_passages  # noqa: E402
from exp_req_08.polarity_conflict import same_paper_conflicts  # noqa: E402


def audit(passages: list[dict]) -> dict:
    def pos_only(p): return bool(POS.search(p["abstract"])) and not NEG.search(p["abstract"])
    def neg(p): return bool(NEG.search(p["abstract"]))
    by_paper: dict[str, list[dict]] = {}
    for p in passages:
        by_paper.setdefault(p["paper_id"], []).append(p)
    both_papers = sorted(
        pid for pid, g in by_paper.items() if any(pos_only(p) for p in g) and any(neg(p) for p in g)
    )
    return {
        "n_passages": len(passages),
        "n_papers": len(by_paper),
        "n_multi_passage_papers": sum(1 for g in by_paper.values() if len(g) > 1),
        "pos_only_passages": sum(1 for p in passages if pos_only(p)),
        "neg_passages": sum(1 for p in passages if neg(p)),
        "both_marker_passages": sum(1 for p in passages if POS.search(p["abstract"]) and NEG.search(p["abstract"])),
        "papers_with_both_posonly_and_neg": len(both_papers),
        "both_paper_ids": both_papers,
        "n_same_paper_conflicts": len(same_paper_conflicts(passages)),
        "conclusion": (
            "corpus lacks same-paper polarity pairs — expansion needs NEW papers, "
            "not a looser same_paper_conflicts definition"
            if not both_papers else "same-paper pairs exist; re-run label_packet"
        ),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()
    result = audit(load_passages())
    if args.out:
        args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
