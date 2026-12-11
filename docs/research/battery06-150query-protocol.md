# Motion 06 — 150-query retrieval battery (pre-registered protocol)

> **Provenance:** the *EXPERIMENT REQUIRED* resolution of motion **06**
> (`ops/research/adjudications/debate-06/06-adjudication.md`). The room
> converged on a **two-gate provisional default** for the retrieval
> sub-architecture (BGE-M3 multilingual hybrid dense+sparse, RRF fusion,
> optional cross-encoder rerank vs dense-only RAG) and gated it to THIS
> battery. The ADR stays **provisional** until the battery resolves it.
>
> **Downstream dependency (why the two-gate structure matters):** 07
> (GraphRAG) and 08 (autonomy-bounding) need a *stable, measurable*
> retrieval baseline. A single-pass dense-only baseline conflates recall
> and displayed precision (a downstream system can "win" on recall while
> precision is flat — undetectable). This battery therefore reports
> recall AND per-stratum precision separately, and names the dense-only
> ablation as the **minimum comparator floor** for 07/08.

---

## 0. Status + lane class

- **Pre-registered:** this file is frozen (sha256) BEFORE any arm runs.
  Any post-hoc revision to the rubric, strata, or thresholds triggers a
  **full re-run** (no re-baselining on a moved target).
- **Lane: essentially CPU.** This is a *retrieval* evaluation (BM25 +
  dense scoring over a frozen corpus), not an LLM burn. The dense scorer
  (BGE-M3) can run on CPU (small: 150 queries × corpus); it is **not** a
  :8090 LLM burn and does not need the exclusive-slot pre-flight. The
  10-min feasibility check (§1) is pure CPU.
- **The rubric IS the judge** — this is a single-operator stack with no
  independent human rater, so the frozen relevance rubric (§5) is the
  authority. This is the single largest validity risk; it is addressed by
  freezing the rubric BEFORE arm 1 and version-controlling it.

## 1. Step 0 — 10-minute feasibility pre-check (binary go/no-go)

Run FIRST. If it FAILS, the infeasibility fallback (§9) activates
immediately **without further debate** and the battery is not run.

- **GO** if: corpus ≥ **1000 docs** AND the frozen query log contains ≥ **5
  S1** (exact-token) + ≥ **5 S2** (romanization) queries.
- **NO-GO** otherwise → §9 fallback (RRF provisional, dense-only ablation,
  reranker deferred, production monitoring) — the ADR's "EXPERIMENT
  REQUIRED" is never resolved and the principal stays *provisional*
  (this is the adjudication's "strongest surviving alternative": the
  fallback becoming the permanent state).

## 2. Frozen corpus + query log

- **Corpus:** ≥1000 docs, frozen, `sha256` recorded in the manifest. Same
  corpus across all arms (the only variable is the retrieval pipeline).
- **Query log:** 150 queries, frozen, each **pre-classified into a stratum**
  (§3) with a **frozen gold set** of relevant docs per query (from the
  relevance rubric, §5). No query added/dropped mid-run.
- **Inverted file + index** built once, shared by all arms (fair
  comparison: same tokens, same corpus).

## 3. Query strata (S1–S5)

| Stratum | Type | Metric | Why it exists |
|---------|------|--------|---------------|
| **S1** | exact-token / identifier (exact-match salience) | **F1a** exact-hit rate | the lexical-stratum gap: bi-encoder pooling dilutes exact-token salience vs BM25 IDF-weighted TF — the structural prior RRF is meant to close |
| **S2** | romanization / non-standard transliteration | **F1a** exact-hit rate | identifier salience under transliteration variation |
| **S3** | semantic (concept match) | Recall@50 | where dense is expected to win |
| **S4** | no-relevant-doc (should return nothing / abstain) | exclusion rate | a retrieval system that *always returns 50* looks fine on recall but is wrong on S4 |
| **S5** | mixed / long-tail | Recall@50 | generalization |

Strata sizes fixed in the manifest (S1/S2 are the load-bearing gate-1
strata; S3–S5 are the dense-favorable + abstention controls).

## 4. Arms

| Arm | Pipeline | Role |
|-----|----------|------|
| **A1** | BGE-M3 hybrid (dense + sparse) + **RRF fusion, k=60** | the **provisional default** (Gate 1 candidate) |
| **A2** | **dense-only** (BGE-M3 dense, no fusion) | **ablation floor** + automatic fallback + the 07/08 comparator floor |
| **A3** | A1 + **bge-reranker-v2-m3** (~568M params, ~1.1 GB FP16) top-K | Gate 2 add-on (reranker) |

- **k** (Arm A3 rerank candidates) and **RRF k** and **fusion method** are
  the **named re-tunable knobs** (recorded in the manifest; changing one is
  a documented re-run, not silent tuning).
- Both the affirmative and the opposition assigned confidence **0.50** to
  whether the reranker clears F1b/F2/F3 on this hardware → Gate 2 is
  genuinely undetermined before measurement; the battery decides it.

## 5. Relevance-judgment rubric (FROZEN per stratum BEFORE arm 1)

The rubric is the judge. Pre-registered, version-controlled; any revision
→ full re-run.

- **S1 (exact-token):** relevant = the doc **contains the exact token**
  (multi-doc token presence). Exact-hit rate = fraction of S1 queries whose
  top-1 retrieved doc contains the exact token.
- **S2 (romanization):** relevant = the doc contains the **non-standard
  transliteration** variant (matched after the frozen normalization map).
- **S3–S5 (semantic):** relevant = doc judged relevant per the frozen
  semantic rubric (Recall@50 = fraction of gold-relevant docs in the top 50).
- **S4 (no-relevant-doc):** correct = the system **abstains / returns no
  doc above the frozen relevance floor** (exclusion rate).
- **F1a** = exact-hit rate on S1 ∪ S2. **F1b / F2 / F3** thresholds
  pre-registered in the manifest (the gate-1 and gate-2 pass bars).

## 6. Pre-registered pass criteria

- **Gate 1 (A1 RRF fusion vs A2 dense-only):** A1 is **confirmed as the
  default** if, on the load-bearing strata, A1 ≥ A2 with a **per-stratum
  win/tie/fail map** showing A1 wins-or-ties S1 **and** S2 (the exact-token
  strata) and does not lose Recall@50 on S3 beyond the frozen threshold.
  A **per-stratum win/tie/fail map is REQUIRED** (not a single aggregate
  score) — so 07/08 can see *where* the gain is.
  - **Flip condition** (stated in the same sentence, per the opposition's
    drafting requirement): if A2 (dense-only) matches or beats A1 on S1 AND
    S2 within the frozen threshold, the flip activates → **dense-only
    becomes the default**, RRF fusion demoted to the fallback.
- **Gate 2 (A3 reranker add-on):** A3 is **adopted** if it clears
  **F1b/F2/F3** (the frozen thresholds) relative to A1 on the strata where
  reranking is expected to help, AND does not degrade S4 (abstention).
  Otherwise **no reranker** remains the default (the current provisional).
- **Comparator floor for 07/08:** the ADR must name **A2 (dense-only) as
  the minimum comparator** — 07 (GraphRAG) and 08 (autonomy-bounding) must
  report gain relative to **both** the 06 principal (A1) **and** the A2
  floor, or their "win" is uninterpretable (the recall/precision
  conflation the two-gate structure exists to prevent).

## 7. Outputs (per arm)

- Per-stratum: F1a (S1/S2), Recall@50 (S3–S5), S4 exclusion rate.
- **Per-stratum win/tie/fail map** (A1 vs A2; A3 vs A1) — the required
  artifact, not a single number.
- Cost: index build (shared), per-query latency per arm, reranker FP16
  footprint (A3 only).
- Knobs used: RRF k, reranker K, fusion method.

## 8. Reproduction + freeze

- Manifest (`battery06-manifest.json`, frozen): corpus sha256, 150-query
  log sha256, stratum sizes + gold sets, F1a/F1b/F2/F3 thresholds, knob
  values, rubric version.
- Runner: `ops/research/battery06/run_retrieval_battery.py` (pure
  retrieval scoring; CPU).
- Verdict: `battery06-150query-results.md` — per-stratum map + gate-1 and
  gate-2 verdicts + flip-condition evaluation + the 07/08 comparator-floor
  note.

## 9. Infeasibility fallback (activates on §1 NO-GO, immediately)

Corpus <1000 docs OR no S1/S2 queries in the log → **no further debate**:
- RRF fusion stays *provisional* (not confirmed).
- Dense-only (A2) is the operational ablation.
- Reranker **deferred**.
- Production monitoring (query log) continues; re-run this battery if the
  corpus/query-log grows past the feasibility bar.
- The ADR remains **EXPERIMENT REQUIRED / provisional** — recorded, not
  silently "passed."

## 10. Open items to freeze at launch (lane-safe, zero GPU)

1. **Corpus selection + freeze** (pick the ≥1000-doc frozen corpus,
   sha256). — *the gating item; needs the operator's corpus named.*
2. **150-query log + stratum assignment + gold sets** (from the rubric).
3. **F1b/F2/F3 threshold values** (the exact pass bars).
4. **Knob defaults** (RRF k=60, reranker K, fusion method).
