"""EXP REQ 08 Leg 2: materialize per-query gold from frozen corpus labels.

Gold source = the builder's own stratum annotations in
`docs/research/exp-req-08-corpus/passages.jsonl` (frozen,
2026-12-22). No live DB, no similarity-only dedup.

Known defect (recorded, not silently repaired): the builder
paired every positive with the FIRST negative in its cluster,
so all 15 verbatim pairs share the NEG anchor `p-0001`.
`verbatim_pairs()` reproduces the frozen annotation exactly;
`corrected_pairs()` re-pairs deterministically (round-robin over
distinct negatives, same POS/NEG regexes and same-cluster rule)
so Leg 2 measures contradiction detection, not one anchor.
Leg 2 must state which pairing it scores against; default
reporting uses `corrected_pairs()` and discloses the defect.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

CORPUS = Path(__file__).resolve().parents[3] / "docs/research/exp-req-08-corpus"
POS = re.compile(r"\b(improves?|improved|increases?|reduces?|outperforms?|better|enhances?|boosts?)\b", re.IGNORECASE)
NEG = re.compile(r"\b(does not|do not|no significant|no improvement|fails? to|hurts?|degrades?|worse|limited|mixed results|no effect)\b", re.IGNORECASE)


def load_passages(corpus: Path = CORPUS) -> list[dict]:
    return [json.loads(line) for line in (corpus / "passages.jsonl").read_text().splitlines() if line.strip()]


def verbatim_pairs(passages: list[dict]) -> dict[str, list[str]]:
    """Frozen builder annotation: pair id -> [pos_id, neg_id] as recorded."""
    members: dict[str, list[str]] = {}
    for rec in passages:
        for pair_id in rec.get("contradiction_pairs", []):
            members.setdefault(pair_id, []).append(rec["id"])
    return {pid: sorted(ids) for pid, ids in sorted(members.items())}


def corrected_pairs(passages: list[dict], n_pairs: int = 15) -> dict[str, list[str]]:
    """Distinct-negative re-pairing under the builder's own rules.

    POS = polarity-positive, no NEG marker; NEG = NEG marker;
    same cluster; first 15 positives; negatives round-robin so
    no negative anchors more than one pair when avoidable.
    """
    pool = [p for p in passages if p["stratum"] in ("answerable", "stale")]
    pos = [p for p in pool if POS.search(p["abstract"]) and not NEG.search(p["abstract"])]
    negs_by_cluster: dict[str, list[dict]] = {}
    for p in pool:
        if NEG.search(p["abstract"]):
            negs_by_cluster.setdefault(p["cluster"], []).append(p)
    out: dict[str, list[str]] = {}
    cursor: dict[str, int] = {}
    used: set[str] = set()
    for i, a in enumerate(pos[:n_pairs]):
        negs = negs_by_cluster.get(a["cluster"], [])
        if not negs:
            continue
        start = cursor.get(a["cluster"], 0)
        for step in range(len(negs)):
            b = negs[(start + step) % len(negs)]
            if b["id"] != a["id"] and b["id"] not in used:
                break
        else:
            continue
        cursor[a["cluster"]] = (start + step + 1) % len(negs)
        used.add(b["id"])
        out[f"c-{len(out):02d}"] = [a["id"], b["id"]]
    return out


def materialize(corpus: Path = CORPUS) -> dict:
    passages = load_passages(corpus)
    queries = json.loads((corpus / "queries.json").read_text())["queries"]
    by_id = {p["id"]: p for p in passages}
    stale = sorted(p["id"] for p in passages if p["stratum"] == "stale")
    unanswerable = sorted(p["id"] for p in passages if p["stratum"] == "unanswerable")
    derivatives = {p["id"]: p["derivative_of"] for p in passages if p["stratum"] == "derivative"}
    verbatim = verbatim_pairs(passages)
    corrected = corrected_pairs(passages)
    anchors = set.intersection(*(set(v) for v in verbatim.values())) if verbatim else set()
    return {
        "source": "frozen corpus 2026-12-22 (builder stratum labels)",
        "queries": queries,
        "stale_ids": stale,
        "unanswerable_ids": unanswerable,
        "derivative_of": derivatives,
        "verbatim_pairs": verbatim,
        "corrected_pairs": corrected,
        "verbatim_anchor_defect": len(anchors) == 1 and len(verbatim) > 1,
        "verbatim_anchor_ids": sorted(anchors),
        "stratum_counts": {s: sum(1 for p in passages if p["stratum"] == s) for s in
                           ("answerable", "stale", "derivative", "unanswerable")},
    }


if __name__ == "__main__":
    print(json.dumps(materialize(), indent=2))
