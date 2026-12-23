"""EXP REQ 08 — freeze deduped real-domain evidence set (2026-12-22).

Greedy collapse: iterate real-domain embedded passages by id,
keep a passage iff its max cosine similarity to the kept set
is <= 0.95. Fixture domains excluded. Emits a manifest JSON
(passage ids + domain) and prints pre/post statistics. The
08 re-calibration (legs 1 and 3) runs on this manifest only.
"""

import asyncio
import json
from pathlib import Path

import numpy as np

for line in Path(".env.local").read_text().splitlines():
    if line.startswith("AGORA_DATABASE_URL="):
        DSN = line.split("=", 1)[1].strip().strip('"').strip("'").replace(
            "postgresql+asyncpg://", "postgresql://"
        )
        break

import asyncpg

FIXTURE_DOMAINS = (
    "discovery.example",
    "example.org",
    "ex.org",
    "evidence.example",
    "cite.example",
)


def parse_vec(s):
    return np.array([float(x) for x in s.strip("[]").split(",")], dtype=np.float64)


async def main():
    c = await asyncpg.connect(DSN)
    rows = await c.fetch(
        """
        SELECT p.id::text AS id, s.domain, p.embedding::text
        FROM passages p
        JOIN source_versions sv ON sv.id = p.source_version_id
        JOIN sources s ON s.id = sv.source_id
        WHERE p.embedding IS NOT NULL AND length(p.embedding::text) > 1000
          AND s.domain <> ALL($1::text[])
        ORDER BY p.id
        """,
        list(FIXTURE_DOMAINS),
    )
    ids = [r["id"] for r in rows]
    domains = [r["domain"] for r in rows]
    mat = np.array([parse_vec(r["embedding"]) for r in rows], dtype=np.float64)
    mat /= np.linalg.norm(mat, axis=1, keepdims=True)
    print(f"loaded {mat.shape[0]} real-domain passages, {len(set(domains))} domains")

    # Pre-dedup pairwise distribution on a 500-sample (full matrix is 100MB, fine too)
    sims = mat @ mat.T
    np.fill_diagonal(sims, 0.0)
    tri = sims[np.triu_indices(len(ids), k=1)]
    print(
        f"pre-dedup pairs: mean={tri.mean():.3f} p50={np.median(tri):.3f} "
        f"p90={np.percentile(tri, 90):.3f} frac>0.92={float((tri > 0.92).mean()):.4f} "
        f"frac>0.95={float((tri > 0.95).mean()):.4f}"
    )

    # Greedy dedup at >0.95
    kept = []
    kept_vecs = []
    for i in range(len(ids)):
        if kept_vecs and float(np.max(np.array(kept_vecs) @ mat[i])) > 0.95:
            continue
        kept.append(i)
        kept_vecs.append(mat[i])
    kept_ids = [ids[i] for i in kept]
    kept_domains = [domains[i] for i in kept]
    print(f"kept {len(kept_ids)}/{len(ids)} ({len(kept_ids) / len(ids):.1%}), "
          f"domains {len(set(kept_domains))} (was {len(set(domains))})")
    km = np.array(kept_vecs)
    ksim = km @ km.T
    np.fill_diagonal(ksim, 0.0)
    ktri = ksim[np.triu_indices(len(kept_ids), k=1)]
    print(
        f"post-dedup pairs: mean={ktri.mean():.3f} p50={np.median(ktri):.3f} "
        f"p90={np.percentile(ktri, 90):.3f} p99={np.percentile(ktri, 99):.3f} "
        f"frac>0.92={float((ktri > 0.92).mean()):.4f} frac>0.95={float((ktri > 0.95).mean()):.4f}"
    )

    out = Path("docs/research/exp-req-08-evidence-manifest.json")
    out.write_text(
        json.dumps(
            {
                "built": "2026-12-22",
                "source": "dev DB :5435 agora, real domains only",
                "excluded_fixture_domains": list(FIXTURE_DOMAINS),
                "embedding_model": "qwen3-embedding-0.6b via :8095",
                "dedup_rule": "greedy by passage id, collapse if max cos-sim to kept set > 0.95",
                "pre_dedup": len(ids),
                "kept": len(kept_ids),
                "kept_ids": kept_ids,
                "kept_domains": kept_domains,
            },
            indent=1,
        )
    )
    print("wrote", out)
    await c.close()


asyncio.run(main())
