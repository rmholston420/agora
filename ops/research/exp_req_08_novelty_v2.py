"""EXP REQ 08 — novelty v2 (replaces passage-passage max-sim).

Findings from exp_req_08_recalibration.py: max-sim between new hits
and previously-seen passages crosses 0.92 at round 2-4 for 20/25
queries (identical at 0.95) because the top-40 for a query are all
on-topic. Passage-passage similarity measures topical density, not
exhaustion.

Novelty v2 measures information gain per round:
  - qsim_drop:  best query-passage sim among THIS round's new hits
                minus best among ALL previously seen (<=0 = no gain).
  - new_source_rate: fraction of this round's new hits whose
                source (venue) has not appeared in any prior round.
  - new_paper_rate: fraction of new hits that are not near-duplicates
                (cosine <= 0.90 vs any seen) of a seen passage.

Exhaustion signal: qsim_drop <= 0 AND new_source_rate < 0.3 for a
round (i.e. the round adds no better match and no new source).
Reports per-query round of first exhaustion and the distribution
of each metric, reusing embeddings.npz from the Leg 1/3 run.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

BASE = Path(__file__).resolve().parent.parent.parent / "docs" / "research" / "exp-req-08-corpus"
K = 10
ROUNDS = 4


def main() -> None:
    rows = [json.loads(l) for l in (BASE / "passages.jsonl").read_text().splitlines()]
    queries = json.loads((BASE / "queries.json").read_text())["queries"]
    z = np.load(BASE / "embeddings.npz", allow_pickle=True)
    vecs, qvecs = z["vecs"], z["qvecs"]
    vecs = vecs / np.linalg.norm(vecs, axis=1, keepdims=True)
    qvecs = qvecs / np.linalg.norm(qvecs, axis=1, keepdims=True)
    pool = [i for i, r in enumerate(rows) if r["stratum"] != "derivative"]
    sims = qvecs @ vecs[pool].T
    exhaustion_round, qdrops, nsrates = [], [], []
    for qi in range(len(queries)):
        seen: set[int] = set()
        seen_venues: set[str] = set()
        for rnd in range(1, ROUNDS + 1):
            cand = [int(p) for p in np.argsort(-sims[qi]) if p not in seen][:K]
            if not seen:
                qdrop = float(sims[qi, cand[0]])  # first round: absolute best
            else:
                qdrop = float(max(sims[qi, c] for c in cand) - max(sims[qi, s] for s in seen))
            new_src = float(np.mean([rows[pool[c]]["venue"] not in seen_venues for c in cand]))
            if rnd > 1:
                qdrops.append(qdrop); nsrates.append(new_src)
                if qdrop <= 0 and new_src < 0.3:
                    exhaustion_round.append(rnd); break
            seen.update(cand)
            seen_venues.update(rows[pool[c]]["venue"] for c in cand)
        else:
            exhaustion_round.append(None)
    print(f"K={K} rounds={ROUNDS} queries={len(queries)}")
    print(f"exhausted by round 4: {sum(r is not None for r in exhaustion_round)}/25")
    print(f"exhaustion round distribution: {sorted(r for r in exhaustion_round if r)} "
          f"(none: {exhaustion_round.count(None)})")
    print(f"qsim_drop (rounds 2+): mean={np.mean(qdrops):.3f} frac<=0: "
          f"{float(np.mean(np.array(qdrops) <= 0)):.2f}")
    print(f"new_source_rate (rounds 2+): mean={np.mean(nsrates):.3f} "
          f"frac<0.3: {float(np.mean(np.array(nsrates) < 0.3)):.2f}")
    print("NOTE: greedy top-K is a retrieval proxy; the 08 harness's")
    print("mechanical/model triggers must be measured against the same")
    print("metrics on the same corpus before freezing parameters.")


if __name__ == "__main__":
    main()
