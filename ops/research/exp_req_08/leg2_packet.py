"""EXP REQ 08 Leg 2 human-verification packet (batch-12 #4).

Renders the 10 frozen new-paper polarity candidates
(``leg2-newpapers-candidates-20261227.json``) into a blinded,
human-verifiable packet: each candidate shows the POS passage and the
NEG passage verbatim (shuffled polarity labels), the paper title/URL,
and the matched POS/NEG markers. The human verifier records
``verdict`` (true_conflict / not_a_conflict / unclear) + rationale in
the packet's ``verdicts`` section; scoring reads only that field.

No model calls, no network. Frozen inputs only.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from exp_req_08.gold_materialize import NEG, POS

CANDIDATES = Path(__file__).parent / "runs" / "leg2-newpapers-candidates-20261227.json"
PASSAGES = Path(__file__).parent / "runs" / "leg2-newpapers-20261227.jsonl"


def _hits(pattern: re.Pattern, text: str) -> list[str]:
    return sorted({m.group(0).lower() for m in pattern.finditer(text)})


def build(candidates_path: Path = CANDIDATES, passages_path: Path = PASSAGES) -> dict:
    passages = {json.loads(line)["id"]: json.loads(line)
                for line in passages_path.read_text(encoding="utf-8").splitlines() if line.strip()}
    cands = json.loads(candidates_path.read_text(encoding="utf-8"))["candidates"]
    items = []
    for i, c in enumerate(cands):
        pos = passages[c["pos_passage_id"]]
        neg = passages[c["neg_passage_id"]]
        # Blind: present passages in passage-id order, hide which is
        # POS/NEG by marker rule. The human judges from text alone.
        ordered = sorted([pos, neg], key=lambda p: p["id"])
        items.append({
            "candidate": i + 1,
            "paper_id": c["paper_id"],
            "title": pos["title"],
            "year": pos["year"],
            "venue": pos["venue"],
            "url": pos["url"],
            "passages": [
                {"passage_id": p["id"], "text": p["abstract"],
                 "pos_markers": _hits(POS, p["abstract"]),
                 "neg_markers": _hits(NEG, p["abstract"])}
                for p in ordered
            ],
            "verdict": "",          # human fills: true_conflict | not_a_conflict | unclear
            "rationale": "",        # human fills
        })
    return {
        "packet": "EXP REQ 08 Leg 2 human verification",
        "source_candidates": str(candidates_path),
        "source_passages": str(passages_path),
        "n_candidates": len(items),
        "instructions": (
            "For each candidate, read both passages from the same paper. "
            "Mark true_conflict if the two passages genuinely assert "
            "opposite claims about the same effect; not_a_conflict if "
            "they are compatible (different measures, populations, or "
            "one is not actually a claim); unclear if you cannot tell. "
            "Do not use the marker lists as the verdict — markers only "
            "explain why the candidate was selected."),
        "items": items,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path,
                        default=Path(__file__).parent / "runs" / "leg2-human-verification-packet-20261227.json")
    args = parser.parse_args(argv)
    packet = build()
    args.out.write_text(json.dumps(packet, indent=2), encoding="utf-8")
    print(f"wrote {args.out}: {packet['n_candidates']} candidates")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
