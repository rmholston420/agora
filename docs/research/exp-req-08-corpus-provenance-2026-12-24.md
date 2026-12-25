# EXP REQ 08 corpus provenance — 2026-12-24

Frozen corpus: `docs/research/exp-req-08-corpus/`
(`passages.jsonl`, `queries.json`, `embeddings.npz`, `manifest.json`).
477 passages, 25 queries. Built by `ops/research/exp_req_08_build_corpus.py`.

Strata (frozen labels, `manifest.json`):
- stale: 154
- contradictory: 15 pairs (verbatim annotation)
- derivative: 20 (`derivative_of` present)
- unanswerable: 104
- answerable: 199

Known defects, disclosed not silently repaired:
1. **Contradiction-pair anchor defect.** All 15 verbatim
   `contradiction_pairs` share the single NEG anchor `p-0001` — the builder
   matched the first negative in each cluster. Leg 2 gold defaults to the
   corrected distinct-negative pairing in
   `ops/research/exp_req_08/gold_materialize.py` (same POS/NEG regexes,
   same-cluster rule, deterministic round-robin); the verbatim annotation
   is preserved exactly for reproduction.
2. **Query set is answerable-only.** All 25 frozen queries are answerable
   topics; the 104 unanswerable passages are noise strata, not queries.
   Abstention is therefore unscoreable on the frozen set (Leg 2 fire
   scores stale-flag / contradiction both-sides / derivative independence
   only).

Embeddings: `ids (477,)`, `vecs (477, 1024)`, `qvecs (25, 1024)` float64.
Gold materialization and the Leg 2 arms read these frozen artifacts; no
corpus regeneration is part of any fire.
