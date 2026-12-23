"""EXP REQ 08 — novelty v3: query-expansion rounds.

Greedy top-K re-retrieval is degenerate (new hits are always
worse than the seen best, by construction). The 08 arms instead
re-query with an expanded query. This proxy simulates that:
round r's query vector = normalize(q + 0.5 * mean(top-3 seen
passage vectors)); retrieve K excluding seen; measure
new_source_rate (venue unseen before) and mean query-passage
sim of new hits vs round 1. Exhaustion candidate: new_source_rate
< 0.3 AND new-hit mean sim <= round-1 mean sim.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

BASE = Path(__file__).resolve().parent.parent.parent / "docs" / "research" / "exp-req-08-corpus"
K = 10
ROUNDS = 4
ALPHA = 0.5


def main() -> None:
    rows = [json.loads(l) for l in (BASE / "passages.jsonl").read_text().splitlines()]
    queries = json.loads((BASE / "queries.json").read_text())["queries"]
    z = np.load(BASE / "embeddings.npz", allow_pickle=True)
    vecs, qvecs = z["vecs"], z["qvecs"]
    vecs = vecs / np.linalg.norm(vecs, axis=1, keepdims=True)
    qvecs = qvecs / np.linalg.norm(qvecs, axis=1, keepdims=True)
    pool = [i for i, r in enumerate(rows) if r["stratum"] != "derivative"]
    venues = [rows[i]["venue"] for i in pool]
    print(f"venues: {len(set(venues))} distinct, empty={sum(v == '' for v in venues)}/{len(venues)}")
    exhausted, r2plus_sims, nsrates = [], [], [], []
    for qi in range(len(queries)):
        seen: set[int] = set()
        seen_venues: set[str] = set()
        q = qvecs[qi]
        base_mean = None
        for rnd in range(1, ROUNDS + 1):
            if rnd > 1:
                top3 = sorted(seen, key=lambda p: -float(vecs[pool[p]] @ qvecs[qi]))[:3]
                q = q + ALPHA * vecs[[pool[p] for p in top3]].mean(axis=0)
                q = q / np.linalg.norm(q)
            sims = vecs[pool] @ q
            cand = [int(p) for p in np.argsort(-sims) if p not in seen][:K]
            mean_sim = float(np.mean([sims[c] for c in cand]))
            if rnd == 1:
                base_mean = mean_sim
            else:
                r2plus_sims.append(mean_sim)
                ns = float(np.mean([venues[c] not in seen_venues for c in cand]))
                nsrates.append(ns)
                if ns < 0.3 and mean_sim <= base_mean:
                    exhausted.append(rnd); break
            seen.update(cand)
            seen_venues.update(venues[c] for c in cand)
        else:
            exhausted.append(None)
    print(f"exhausted by round 4: {sum(r is not None for r in exhausted)}/25, "
          f"rounds: {sorted(r for r in exhausted if r)} (none: {exhausted.count(None)})")
    print(f"rounds 2+ mean new-hit sim: {np.mean(r2plus_sims):.3f}  new_source_rate mean: {np.mean(nsrates):.3f} "
          f"frac<0.3: {float(np.mean(np.array(nsrates) < 0.3)):.2f}")


if __name__ == "__main__":
    main()
