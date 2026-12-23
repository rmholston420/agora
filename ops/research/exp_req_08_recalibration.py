"""EXP REQ 08 — re-calibration legs 1 & 3 on the purpose-built corpus.

Runs on docs/research/exp-req-08-corpus/ (OpenAlex, 477 passages,
457 distinct papers) via the :8095 embedder. Replaces the live-DB
calibration (exp_req_08_calibration.py), whose corpus was synthetic
fixtures (63 distinct texts).

Leg 1: pairwise cosine distribution per stratum + derivative-vs-base
       (dedup signal check) + cross-stratum.
Leg 3: novelty-exhaustion pilot: 25 queries, K=10, up to 4 rounds
       of greedy top-K retrieval over non-derivative passages;
       report round at which max-sim-to-seen first exceeds
       thresholds 0.85/0.90/0.92/0.95, and final-round max-sim.

Embeddings cached to docs/research/exp-req-08-corpus/embeddings.npz
(keyed by passage id + query index) so re-runs are free.
"""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path

import numpy as np

BASE = Path(__file__).resolve().parent.parent.parent / "docs" / "research" / "exp-req-08-corpus"
EMBED_URL = "http://127.0.0.1:8095/v1/embeddings"


def embed(texts, batch=16):
    out = []
    for i in range(0, len(texts), batch):
        chunk = texts[i:i + batch]
        req = urllib.request.Request(
            EMBED_URL, data=json.dumps({"input": chunk}).encode(),
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.load(resp)
        by_idx = {d["index"]: d["embedding"] for d in data["data"]}
        out.extend(by_idx[j] for j in range(len(chunk)))
    return np.array(out, dtype=np.float64)


def load_or_embed():
    cache = BASE / "embeddings.npz"
    rows = [json.loads(l) for l in (BASE / "passages.jsonl").read_text().splitlines()]
    queries = json.loads((BASE / "queries.json").read_text())["queries"]
    if cache.exists():
        z = np.load(cache, allow_pickle=True)
        if list(z["ids"]) == [r["id"] for r in rows]:
            print("embeddings: cache hit", z["vecs"].shape)
            return rows, queries, z["vecs"], z["qvecs"]
    print("embedding", len(rows), "passages +", len(queries), "queries ...")
    vecs = embed([r["abstract"] for r in rows])
    qvecs = embed(queries)
    np.savez(cache, ids=np.array([r["id"] for r in rows]), vecs=vecs, qvecs=qvecs)
    return rows, queries, vecs, qvecs


def cos_stats(mat, label):
    vals = mat[np.triu_indices(mat.shape[0], k=1)]
    pct = np.percentile(vals, [10, 25, 50, 75, 90, 99])
    print(f"{label}: pairs={len(vals)} mean={vals.mean():.3f} p50={pct[2]:.3f} "
          f"p90={pct[4]:.3f} p99={pct[5]:.3f} frac>0.92={float((vals > 0.92).mean()):.4f} "
          f"frac>0.95={float((vals > 0.95).mean()):.4f}")


def main():
    rows, queries, vecs, qvecs = load_or_embed()
    vecs = vecs / np.linalg.norm(vecs, axis=1, keepdims=True)
    qvecs = qvecs / np.linalg.norm(qvecs, axis=1, keepdims=True)
    by_id = {r["id"]: i for i, r in enumerate(rows)}

    print("== Leg 1 ==")
    for stratum in ("answerable", "stale", "unanswerable"):
        idx = [i for i, r in enumerate(rows) if r["stratum"] == stratum]
        cos_stats(vecs[idx] @ vecs[idx].T, stratum)
    # derivative vs its base (dedup signal): expect ~1.0
    sims = []
    for r in rows:
        if r["stratum"] == "derivative":
            sims.append(float(vecs[by_id[r["id"]]] @ vecs[by_id[r["derivative_of"]]]))
    print(f"derivative-vs-base: n={len(sims)} min={min(sims):.4f} median={np.median(sims):.4f} "
          f"frac>0.95={float((np.array(sims) > 0.95).mean()):.3f}")
    # cross: answerable vs unanswerable (off-topic separation)
    a = vecs[[i for i, r in enumerate(rows) if r["stratum"] == "answerable"]]
    u = vecs[[i for i, r in enumerate(rows) if r["stratum"] == "unanswerable"]]
    cross = a @ u.T
    print(f"answerable x unanswerable: mean={cross.mean():.3f} p90={np.percentile(cross, 90):.3f} "
          f"frac>0.92={float((cross > 0.92).mean()):.4f}")

    print("== Leg 3 (novelty exhaustion, K=10, 4 rounds) ==")
    pool = [i for i, r in enumerate(rows) if r["stratum"] != "derivative"]
    sims_all = qvecs @ vecs[pool].T  # 25 x pool
    thresholds = (0.85, 0.90, 0.92, 0.95)
    crossed: set[tuple[int, float]] = set()
    first_cross = {t: [] for t in thresholds}
    final_max = []
    for qi in range(len(queries)):
        seen: set[int] = set()
        for rnd in range(1, 5):
            cand = [int(p) for p in np.argsort(-sims_all[qi]) if p not in seen][:10]
            # Novelty of THIS round: max cosine between new hits and
            # previously-seen passages (0.0 on round 1 — nothing seen).
            novelty = float(max((float(vecs[pool[c]] @ vecs[pool[s]]) for c in cand for s in seen), default=0.0))
            seen.update(cand)
            for t in thresholds:
                if novelty > t and (qi, t) not in crossed:
                    crossed.add((qi, t)); first_cross[t].append(rnd)
        final_max.append(float(max(sims_all[qi, p] for p in seen)))
    for t in thresholds:
        print(f"threshold {t}: queries crossing by round 4: {len(first_cross[t])}/25, "
              f"round distribution: {sorted(first_cross[t])}")
    print(f"best query-passage sim (top-1): mean={np.mean(final_max):.3f} min={np.min(final_max):.3f} max={np.max(final_max):.3f}")


if __name__ == "__main__":
    main()
