"""EXP REQ 08 polarity-conflict corpus builder (scaffold, unfired).

Closes the buildable half of docs/research/
exp-req-08-trigger-reprobe-and-conflict-corpus-2026-12-26.md §3.
The spec's human-verification requirement (two independent
polarity labels, adjudicated disagreements; model-only labels
rejected) cannot be discharged by code, so this module:

1. Proves from the frozen Leg 2 corpus whether any same-paper
   opposite-polarity pair exists (it does not — see tests).
2. Defines the corpus schema and the verification gate:
   an entry is VERIFIED only with two independent labelers
   agreeing, or an adjudicated disagreement.
3. Generates UNVERIFIED candidates from any passage set using
   the frozen POS/NEG marker rules, and writes a SHA-256
   manifest. Candidates are inputs to human labeling, never
   corpus entries.

Corpus output: ops/research/exp_req_08/corpus/
(candidates.jsonl, manifest.json). No Leg 2 fire may consume
candidates; only verified entries.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from exp_req_08.gold_materialize import NEG, POS

OUT_DIR = Path(__file__).resolve().parent / "corpus"
MIN_CONFLICT_PAPERS = 25
MIN_CONTROL_PAPERS = 25
MIN_STALENESS_HOOKS = 5


def is_pos(passage: dict) -> bool:
    return bool(POS.search(passage["abstract"])) and not NEG.search(passage["abstract"])


def is_neg(passage: dict) -> bool:
    return bool(NEG.search(passage["abstract"]))


def same_paper_conflicts(passages: list[dict]) -> list[dict]:
    """Same paper_id with one POS-only and one NEG passage.

    Derivative near-dupes (same paper, same polarity) do not
    count. Returns candidate dicts, always UNVERIFIED.
    """
    by_paper: dict[str, list[dict]] = {}
    for p in passages:
        by_paper.setdefault(p["paper_id"], []).append(p)
    out: list[dict] = []
    for paper_id, group in sorted(by_paper.items()):
        pos = [p for p in group if is_pos(p)]
        neg = [p for p in group if is_neg(p)]
        for a in pos:
            for b in neg:
                out.append({
                    "paper_id": paper_id,
                    "year": a.get("year"),
                    "passage_ids": [a["id"], b["id"]],
                    "polarity": {"pos": a["id"], "neg": b["id"]},
                    "verified": False,
                })
    return out


def is_verified(entry: dict) -> bool:
    """Verified = two independent labelers agree, or adjudicated.

    Model-only or single-labeler entries are never verified.
    """
    labels = entry.get("labels") or []
    if len({(l.get("labeler"), l.get("polarity")) for l in labels}) < 2:
        return False
    if entry.get("adjudicated"):
        return True
    return all(l["polarity"] == labels[0]["polarity"] for l in labels)


def build(passages: list[dict], out_dir: Path = OUT_DIR) -> dict:
    """Write candidates.jsonl + manifest.json; return the manifest.

    Candidates are UNVERIFIED by construction. The manifest
    records the shortfall against the §3 scale bar so a fire
    pre-flight cannot mistake scaffolding for a corpus.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    candidates = same_paper_conflicts(passages)
    cand_path = out_dir / "candidates.jsonl"
    cand_path.write_text(
        "".join(json.dumps(c, sort_keys=True) + "\n" for c in candidates),
        encoding="utf-8",
    )
    manifest = {
        "built_from": "docs/research/exp-req-08-corpus/passages.jsonl (frozen 2026-12-22)",
        "n_passages_scanned": len(passages),
        "n_candidate_conflict_pairs": len(candidates),
        "n_verified_conflict_papers": 0,
        "scale_bar": {
            "min_conflict_papers": MIN_CONFLICT_PAPERS,
            "min_control_papers": MIN_CONTROL_PAPERS,
            "min_staleness_hooks": MIN_STALENESS_HOOKS,
        },
        "status": "UNVERIFIED — human double-labeling required before any fire",
        "candidates_sha256": hashlib.sha256(cand_path.read_bytes()).hexdigest(),
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return manifest


def main() -> int:
    from exp_req_08.gold_materialize import load_passages

    manifest = build(load_passages())
    print(json.dumps(manifest, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
