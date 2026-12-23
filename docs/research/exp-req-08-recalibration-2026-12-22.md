# EXP REQ 08 — re-calibration on the purpose-built corpus (2026-12-22)

Script: `ops/research/exp_req_08_recalibration.py`
Corpus: `docs/research/exp-req-08-corpus/` (OpenAlex, 477 passages /
457 distinct papers). Embedder: `:8095` Qwen3-Embedding-0.6B.
Embeddings cached in `docs/research/exp-req-08-corpus/embeddings.npz`
(untracked — regenerable via the script).

## Leg 1 — pairwise similarity (real corpus)

| Stratum | pairs | mean | p50 | p90 | p99 | frac>0.92 | frac>0.95 |
|---|---|---|---|---|---|---|---|
| answerable | 19,701 | 0.470 | 0.424 | 0.711 | 0.811 | 0.02% | 0.02% |
| stale | 11,781 | 0.437 | 0.399 | 0.641 | 0.767 | 0.06% | 0.06% |
| unanswerable | 5,356 | 0.428 | 0.343 | 0.729 | 0.852 | 0.07% | 0.02% |
| answerable × unanswerable | — | 0.271 | — | 0.353 | — | 0.00% | — |

vs. the live-DB calibration: real domains were 35.9% > 0.92.
The purpose-built corpus is genuinely distinct — the duplicate
artifact is gone.

**Embedder sensitivity finding (derivative-vs-base):** a single
terminal-punctuation change (`.` → `!`, title lowercased) scores
median cosine **0.934** (min 0.636, n=20; fresh re-embed of the
first three pairs: 0.938 / 0.909 / 0.913). Only **25% exceed 0.95**
and ~50% exceed 0.92. A 0.95 dedup threshold misses 75% of
near-duplicates on this embedder; the noise floor for
"same text, trivially edited" is ~0.91–0.94, not ~0.999.

## Leg 3 — novelty exhaustion (25 queries, K=10, 4 rounds)

Novelty = max cosine between *new* hits and *previously seen*
passages (round 1 = 0 by construction).

| Threshold | Queries crossing by round 4 | Round distribution |
|---|---|---|
| 0.85 | 25/25 | 19×round 2, 4×round 3, 2×round 4 |
| 0.90 | 22/25 | 10×round 2, 10×round 3, 2×round 4 |
| 0.92 | 20/25 | 9×round 2, 6×round 3, 5×round 4 |
| 0.95 | 20/25 | identical to 0.92 |

Best query–passage similarity (top-1): mean 0.549, min 0.306,
max 0.667 — a low ceiling; the embedder barely separates
on-topic from off-topic at the query level.

## Verdict — 0.92 is still not grounded, but for a different reason

On the fixture corpus 0.92 fired on *duplicates*; on the real
corpus it fires on *on-topic density*: the top-40 passages for a
query are all debate/QEC papers, so round-2 hits are similar to
round-1 hits regardless of information gain. Passage–passage
novelty similarity is not an exhaustion measure in a topically
dense corpus. The 0.92 and 0.95 distributions are identical —
the novelty distribution is bimodal (near-dupe or not), so
threshold choice in [0.92, 0.95] is immaterial; the *definition*
must change, not the constant.

Required before freezing trigger parameters:

1. **Redefine novelty** — e.g. decline in best query–passage
   similarity of new hits, or source/venue diversity of new hits,
   not passage–passage max-sim.
2. **Dedup threshold**: use ~0.90 (catches ~50% of near-dupes)
   or exact/near-exact text hashing for derivative detection;
   do not rely on embedding similarity alone at 0.95.
3. Re-run Leg 3 under the new definition; then freeze
   novelty threshold, effective-source definition, and N=3.

Do not build the 08 harness against either the live DB or the
0.92 constant.
