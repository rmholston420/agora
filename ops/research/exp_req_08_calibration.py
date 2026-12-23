"""EXP REQ 08 calibration prerequisite — legs 1 and 3 (2026-12-22).

Leg 1: pairwise embedding-similarity distribution on a stratified
sample (fixture domains vs real domains).
Leg 3: novelty-exhaustion pilot over the 37 unique historical
library_search queries from the 06 gate measurement.

Read-only against the dev DB (:5435 agora). Embeddings written by
embed_backfill_cli beforehand (AGORA_EMBED_BASE_URL=.../v1).
"""

import asyncio
import json
import math
import urllib.request
from pathlib import Path

import numpy as np

for line in Path(".env.local").read_text().splitlines():
    if line.startswith("AGORA_DATABASE_URL="):
        DSN = line.split("=", 1)[1].strip().strip('"').strip("'").replace(
            "postgresql+asyncpg://", "postgresql://"
        )
        break

import asyncpg

EMBED_URL = "http://127.0.0.1:8095/v1/embeddings"


def embed(texts):
    req = urllib.request.Request(
        EMBED_URL,
        data=json.dumps({"input": texts}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.load(resp)
    by_index = {d["index"]: d["embedding"] for d in data["data"]}
    return [by_index[i] for i in range(len(texts))]


def parse_vec(s):
    return np.array([float(x) for x in s.strip("[]").split(",")], dtype=np.float64)


def cos_stats(mat, label):
    vals = mat[np.triu_indices(mat.shape[0], k=1)]
    pct = np.percentile(vals, [10, 25, 50, 75, 90, 99])
    print(
        f"{label}: n={len(vals)} mean={vals.mean():.3f} "
        f"p10={pct[0]:.3f} p25={pct[1]:.3f} p50={pct[2]:.3f} "
        f"p75={pct[3]:.3f} p90={pct[4]:.3f} p99={pct[5]:.3f} "
        f"frac>0.92={float((vals > 0.92).mean()):.4f} "
        f"frac>0.95={float((vals > 0.95).mean()):.4f}"
    )
    return vals


async def main():
    c = await asyncpg.connect(DSN)
    # --- Leg 1: stratified sample, 200 per group
    groups = {}
    for label, cond in [
        ("fixture discovery.example", "s.domain = 'discovery.example'"),
        ("fixture example.org", "s.domain = 'example.org'"),
        ("real domains", "s.domain NOT IN ('discovery.example','example.org','ex.org','evidence.example','cite.example')"),
    ]:
        rows = await c.fetch(
            f"SELECT p.text, p.embedding::text FROM passages p "
            f"JOIN source_versions sv ON sv.id = p.source_version_id "
            f"JOIN sources s ON s.id = sv.source_id "
            f"WHERE {cond} AND p.embedding IS NOT NULL AND length(p.embedding::text) > 1000 ORDER BY random() LIMIT 200"
        )
        groups[label] = np.array([parse_vec(r["embedding"]) for r in rows])
        print(label, "sampled", len(rows))
    for label, mat in groups.items():
        mat = mat / np.linalg.norm(mat, axis=1, keepdims=True)
        cos_stats(mat @ mat.T, label)
    # cross-group: fixture vs real
    f = groups["fixture discovery.example"] / np.linalg.norm(groups["fixture discovery.example"], axis=1, keepdims=True)
    r = groups["real domains"] / np.linalg.norm(groups["real domains"], axis=1, keepdims=True)
    cross = f @ r.T
    print(
        f"cross fixture-vs-real: mean={cross.mean():.3f} p50={np.median(cross):.3f} "
        f"p90={np.percentile(cross, 90):.3f} frac>0.92={float((cross > 0.92).mean()):.4f}"
    )

    # --- Leg 3: novelty-exhaustion pilot on historical queries
    # The 06 gate measured 37 unique historical queries (Du-2023 hunt).
    # Reconstruct a representative 25-query set from the motion-06
    # feasibility doc's strata + title-word forms; embed and run
    # 3-round iterative retrieval over all embedded passages.
    queries = [
        "Du 2023", "Du 2023 multiagent debate", "Improving Factuality and Reasoning in Language Models through Multiagent Debate",
        "multiagent debate factuality", "debate factuality reasoning language models", "factuality through debate",
        "multi-agent debate LLM", "debate improves factuality", "reasoning language models debate",
        "Improving Factuality", "multiagent debate paper", "Du et al 2023 debate",
        "factuality reasoning", "language models multiagent", "debate-based factuality",
        "surface code threshold", "quantum error correction surface code", "threshold theorem surface code",
        "multiagent systems debate", "LLM debate hallucination", "hallucination reduction debate",
        "factuality benchmark debate", "reasoning improvement debate", "agent debate consensus",
        "multiagent debate evaluation",
    ]
    qvecs = np.array(embed(queries), dtype=np.float64)
    qvecs /= np.linalg.norm(qvecs, axis=1, keepdims=True)
    # Load all embeddings in chunks (8,962 x 1024 float64 ~ 73 MB)
    all_vecs, all_ids = [], []
    for off in range(0, 9000, 1000):
        rows = await c.fetch(
            "SELECT id::text, embedding::text FROM passages WHERE embedding IS NOT NULL AND length(embedding::text) > 1000 "
            "ORDER BY id LIMIT 1000 OFFSET $1", off
        )
        if not rows:
            break
        all_ids += [r["id"] for r in rows]
        all_vecs.append(np.array([parse_vec(r["embedding"]) for r in rows], dtype=np.float64))
    corpus = np.vstack(all_vecs)
    corpus /= np.linalg.norm(corpus, axis=1, keepdims=True)
    print(f"corpus loaded: {corpus.shape}")
    K = 10
    cross92, rounds_to_92, exhaust_at = [], [], []
    for qi, qv in enumerate(qvecs):
        sims = corpus @ qv
        seen = set()
        round_maxsim_to_seen = []
        for rnd in range(4):
            order = np.argsort(-sims)
            batch = [int(i) for i in order if int(i) not in seen][:K]
            if len(batch) < K:
                break
            seen.update(batch)
            if rnd > 0:
                prev = np.array(sorted(seen - set(batch)))
                maxsim = float(np.max(corpus[batch] @ corpus[prev].T))
                round_maxsim_to_seen.append(maxsim)
        if round_maxsim_to_seen:
            rounds_to_92.append(next((i + 2 for i, v in enumerate(round_maxsim_to_seen) if v > 0.92), None))
            exhaust_at.append(round_maxsim_to_seen[-1])
        else:
            rounds_to_92.append(None)
    valid = [r for r in rounds_to_92 if r is not None]
    print(f"novelty pilot: {len(queries)} queries, K={K}, 4 rounds")
    print(f"  rounds to first max-sim>0.92 (new batch vs seen): {valid}")
    print(f"  queries never crossing 0.92 in 4 rounds: {len(rounds_to_92) - len(valid)}")
    if exhaust_at:
        print(f"  final-round max-sim-to-seen: mean={np.mean(exhaust_at):.3f} min={min(exhaust_at):.3f} max={max(exhaust_at):.3f}")
    await c.close()


asyncio.run(main())
