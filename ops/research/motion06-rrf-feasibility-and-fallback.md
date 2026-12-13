# Motion 06 — 150-query RRF battery: feasibility gate NO-GO + infeasibility-fallback measurement

**Date:** 2026-12-13
**Status: CLOSED (fallback activated per pre-committed protocol; battery not run).**
**Zero GPU burn** — the fallback measurement leg ran against the production
database read-only (the FTS leg is SQL; the vector leg is undeployable, see §4).

## 1. The pre-committed gate (from `06-adjudication.md`, candidate follow-up #1)

> **10-minute feasibility check** (corpus ≥1000 docs; ≥5 S1 + ≥5 S2 queries in
> the historical log) — a binary go/no-go *before* the 150-query battery; if
> it fails, the fallback activates immediately (RRF fusion provisional,
> dense-only ablation, reranker deferred, production monitoring) *immediately
> without further debate*.

Gate semantics are AND (all three clauses); the fallback's trigger is OR
(corpus <1000 docs **or** no S1/S2 in the query log).

## 2. Gate measurement (real data, 2026-12-13)

| Clause | Threshold | Measured | |
|---|---|---|---|
| Corpus ≥1000 docs | ≥1000 | **2,407 passages / 496 sources** (live `agora` DB) | PASS (passage-level) |
| ≥5 S1 (exact-token) queries in historical log | ≥5 | **10** (9 unique) — the Du-2023 paper hunt | PASS |
| ≥5 S2 (romanization) queries in historical log | ≥5 | **0** — zero non-ASCII across all 62 local-retrieval calls | **FAIL** |

**Verdict: NO-GO.** The S2 clause is decisive and non-repairable from the
current log: the operator's entire local-retrieval history (56
`library_search` + 6 `read_passages`, all `outcome=ok`) contains no
romanization, non-ASCII, or multilingual query. Per the adjudication's
pre-committed wording, the infeasibility fallback **activates immediately,
without further debate**: RRF fusion stays **provisional**, the dense-only
ablation is deferred, the reranker is deferred, and production monitoring is
the interim posture. The 150-query battery is **not run**.

Historical log composition (all 56 `library_search` calls, 37 unique):
~47 S1/S3 queries in one hunt (Du 2023 "Improving Factuality and Reasoning in
Language Models through Multiagent Debate"), 2 S4-class exclusion queries
(surface-code threshold — target absent from corpus, correctly zero-matching),
0 S2, 0 S5.

## 3. Fallback deliverable — per-stratum map (measured, not projected)

**Positioning (honest):** Arms A1 (BGE-M3 hybrid + RRF) and A2 (dense-only)
are **unmeasurable while the embedding endpoint is disabled** — there is no
dense leg to fuse. The frozen rubric's F1a (top-1 exact-token presence
against the 150-query frozen gold set) likewise cannot be computed, because
the gold sets were part of the infeasible battery's §10 launch items. What
*can* be measured today — and what the fallback's "production monitoring"
posture actually runs — is the **production-FTS current-state baseline**:
the exact production SQL (`websearch_to_tsquery('english')` + `ts_rank_cd` +
rank-desc/id tie-break, `LIMIT 20` = the tool's real limit) against the real
historical queries. Ground truth: the target paper **is** in the corpus
(5 source versions, 125 passages) — the agent found it eventually, which is
what makes the per-query miss rates meaningful.

| Stratum | n | Recall@20 | Win/tie/fail | Reading |
|---|---|---|---|---|
| S1 exact-token (incl. author-year "Du 2023") | 10 | **5/9 = 56%** | 5 win / 0 tie / 4 fail / 1 empty | **The identifier-stratum gap is REAL on the FTS leg**: every "Du 2023"-form query returns a small result set (n=2–7) that EXCLUDES the target paper; only queries built from the paper's title words hit (r@2–9) |
| S2 romanization | 0 | — | — | **stratum absent** (gate clause) |
| S3 paraphrase | 26 unique | **2/19 = 11%** | 2 win / 17 fail / 7 empty | expected-weak without a vector leg; 7 paraphrases return zero results at all |
| S4 exclusion | 2 | 0/2 | 2 fail (correct behavior — target absent) | FTS correctly returns nothing for a topic with no corpus content |
| S5 OCR | 0 | — | — | stratum absent |

**This is the measured evidence the battery was meant to produce, for the
strata that exist**: a dense leg (and hence RRF over it) has concrete room to
win on exactly the S1 author-year queries — the 4/9 failure mode is "few
matches, target absent," which is the signature of term-coverage failure that
embeddings fix, not a ranking tie. The pre-committed residual ("guaranteed vs
probabilistic" framing of the identifier gap) is thereby resolved toward
**probabilistic**: the gap manifests at 44% on the FTS leg.

## 4. Why the vector leg could not be measured *in this session*

- At gate time, `AGORA_EMBEDDING_BASE_URL` was **empty in the prod worker**
  → no embedder constructed → production ran `MODE_FTS` (ADR-0036
  degradation path).
- The CPU embedder service had been **dead since 2026-11-08** (lost its
  :8091 port to the Groot failsafe unit at boot; sat dead 5 weeks).
- **Resolved same day (2026-12-13):** embedder restored on **:8095**
  (`llama-embedder-8095.service`, Qwen3-Embedding-0.6B-q8_0, CPU-only,
  1024-dim, live-verified). The dense leg is now *measurable* — it is no
  longer a re-fire blocker.
- Enabling the hybrid leg in production is still a deliberate step (worker
  env `AGORA_EMBED_BASE_URL` + model + dim, then worker recreate — ADR-0082
  inline-shadow rule); not required for the battery, which scores its own
  arms over the frozen corpus.

## 5. Disposition

1. **Motion 06 ADR status: EXPERIMENT REQUIRED → CLOSED via infeasibility
   fallback** (pre-committed, no further debate). RRF fusion stays
   **provisional**; reranker stays **deferred**; production monitoring is
   the interim posture.
2. **No GPU burn consumed** (the gate + measurement leg is SQL-only).
3. **Re-fire conditions (re-run the battery when ALL hold):**
   - a corpus/query log with ≥5 S2 (romanization) queries — or an explicit
     operator decision to accept an S2-excluded battery design amendment
     (new frozen protocol; the frozen manifest is immutable);
   - the relevance-judgment rubric frozen per stratum BEFORE arm 1
     (adjudication candidate #2 — "the rubric IS the judge" for a
     single-operator stack), version-controlled so any post-hoc revision
     forces a full re-run;
   - ~~~embedding endpoint: **SATISFIED 2026-12-13** (CPU embedder live on
     :8095; arms A1/A2 can score the dense leg on CPU per protocol §0)~~~
4. **Named re-tunable knobs (unchanged, per the adjudication):** RRF k
   (current: 60), reranker K, fusion method.
5. **Cheapest concrete improvement if the vector leg is ever enabled:** the
   S1 miss pattern (author-year tokens) is exactly the class a dense leg
   rescues — the first thing to re-measure after enabling embeddings, before
   any k-tuning.

## Artifacts

- This report: `ops/research/motion06-rrf-feasibility-and-fallback.md`
- Live measurement provenance: SQL against `agora-app-postgres` (read-only),
  query log from `tool_calls` (`tool_name in ('library_search','read_passages')`),
  target ground truth = the 5 source versions of the Du-2023 debate paper
  (125 passages).
