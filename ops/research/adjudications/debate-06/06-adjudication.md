# Debate 06 — Adjudication (D3, draw #19)

**Motion 06** (local-AI agenda, retrieval section II.1): **BGE-M3 multilingual
hybrid retrieval (dense + sparse, RRF fusion, optional cross-encoder
rerank) vs. dense-only RAG** as the principal retrieval sub-architecture
for a single-operator local stack — and the comparator floor it sets for
the downstream retrieval sub-arc (05 → 06 → 07 → 08). **Run**
`01a26041-f571` / room `01a26041-f37d`. Seats: affirmative / opposition /
experimental-reviewer / synthesizer (AGORA_DEBATE_SEAT_ENFORCE=1).

## Metrics

| | |
|---|---|
| Wall | 2536.4 s ≈ **42.3 min** |
| Posts | 25 (21 seat-bearing, 21 self-classified) |
| Model calls | 54 |
| Tokens | 1,657,840 prompt + 117,756 completion = **~1.78M** |
| Seat discipline | **in_seat 21/21, crosstalk 0, drift 0** (driver) — CLI agrees (n=21, 1.0/0.0/0.0) |

**ADR-0083 draw #19 = 0/0. Streak 19/19 (D2×4 + D3×13 + D1×3).**

## Verdict: PASS (full, GATE)

> *PASS (full) = the gate verdict, not a motion settlement. The
> architecture is a **two-gate provisional default** gated to a pre-registered
> 150-query battery; the ADR status is explicitly **EXPERIMENT
> REQUIRED**.* (A-3 label-semantics note, 5th application.)

### G1–G5
- **G1 (motion string):** verbatim vs dossier (audit `86e7f75`); 06
  en-dash fixed in `5484314`.
- **G2 (seat discipline):** 21/21, 0/0 — both driver + CLI agree. PASS.
- **G3 (round structure):** 3 rounds + synthesizer closing (2 posts),
  per D3 house format.
- **G4 (convergence accounting):** the room converged on the **two-gate
  decision structure** and every knob/threshold; the residual is a single
  recorded interpretive difference (guaranteed vs probabilistic framing of
  the identifier-stratum gap) — the decision procedure is *identical*
  either way (F1a adjudicates), so it is not a dispute (synthesizer
  01a2605a-c664).
- **G5 (citations):** **0 fabricated.** Cited external sources: BGE-M3
  (arXiv:2402.03216) and MIRACL (arXiv:2210.09984) — both pre-verified
  primary sources; the BGE-M3 "sparse weights come without any additional
  cost when generating dense embeddings" model-card claim was **verified
  via search in-run** (post 01a26047). The opposition **self-retracted two
  over-claims** mid-run: "three co-equal artifacts" → two (inverted file
  tens of MB + reranker 1.1 GB); "ongoing maintenance tax" → "a rare
  re-tuning event for RRF k" (applies to the linear-combination variant,
  not RRF). Honest self-correction; 0 fabricated net.

## Decision artifact

**Settled (all seats):** a **two-gate** decision structure decouples the
lexical-stratum decision from the reranker decision — critical for 07
(GraphRAG) and 08 (autonomy-bounding) because they need a *stable,
measurable* baseline (a single-pass dense-only baseline conflates recall
and precision, so a downstream system could "win" on recall while
displayed precision is flat — undetectable):

- **Gate 1 (fusion vs dense-only):** **RRF fusion (k=60) is the
  *provisional* default** — cost is negligible (inverted file tens of MB,
  RRF zero per-corpus weight tuning) and the identifier/lexical-stratum
  gap is structurally present (bi-encoder pooling dilutes exact-token
  salience vs BM25 IDF-weighted TF). **Dense-only is the ablation floor**
  and automatic fallback in all cases. The default is *provisional* —
  the flip condition is stated in the same sentence (opposition's
  drafting requirement).
- **Gate 2 (reranker add-on, bge-reranker-v2-m3 ~568M params / ~1.1 GB
  FP16):** **no reranker is the default before measurement** — both
  affirmative and opposition assigned confidence **0.50** to whether it
  clears F1b/F2/F3 on this hardware.
- **Metrics:** F1a = exact-hit rate for S1 (exact-token) / S2
  (romanization) strata; Recall@50 for S3–S5. F1b/F2/F3 thresholds
  pre-registered. **Infeasibility fallback:** corpus <1000 docs or no
  S1/S2 in the query log → fallback activates (RRF fusion provisional,
  dense-only ablation, reranker deferred, production monitoring)
  *immediately without further debate*. Per-stratum win/tie/fail map
  required. Named re-tunable knobs: RRF k, reranker K, fusion method.
- **ADR status = EXPERIMENT REQUIRED** (150-query battery) → **CLOSED
  2026-12-13 via the pre-committed infeasibility fallback**: the §1
  10-minute feasibility gate NO-GO'd (0 S2/romanization queries in the
  entire historical local-retrieval log; corpus 2,407 passages / 496
  sources). Fallback activated immediately per protocol §9: RRF fusion
  stays provisional, dense-only is the operational ablation, reranker
  deferred, production monitoring continues. A measured production-FTS
  baseline over the real historical queries (S1 56%, S3 11% recall; the
  identifier-stratum gap is real and probabilistic, not guaranteed) is
  recorded in `ops/research/motion06-rrf-feasibility-and-fallback.md`.
  Re-fire conditions are enumerated there (embedder now live on :8095 —
  no longer a blocker).

**Genuine residual (recorded, non-blocking):** "guaranteed" vs
"probabilistic" framing of the identifier-stratum gap — affirmative:
strong structural prior (scoring-function property); opposition:
probabilistic (may not manifest given BGE-M3's training). Decision
procedure identical either way → not a dispute.

**Strongest surviving alternative (synthesizer):** the **infeasibility
fallback becomes the permanent state** — if the operator's corpus stays
<1000 docs or the query log lacks S1/S2 queries, the ADR's "EXPERIMENT
REQUIRED" is never resolved; the principal stays "provisional"
indefinitely. Operational risk, not a methodological flaw. This is the
single largest operational risk to the ADR's resolution.

**Candidate follow-up motions** (ordered by operational urgency):
1. **10-minute feasibility check** (corpus ≥1000 docs; ≥5 S1 + ≥5 S2
   queries in the historical log) — a binary go/no-go *before* the 150-query
   battery; if it fails, the fallback activates immediately. Cheapest
   candidate (minutes).
2. **Relevance-judgment rubric frozen per stratum BEFORE arm 1** (S1
   multi-doc token presence, S2 non-standard transliteration, S4
   no-relevant-doc exclusion), version-controlled so any post-hoc
   revision triggers a full re-run — the single-operator stack has no
   independent judge, so *the rubric IS the judge*. One afternoon.
3. **Comparator-floor reporting for 07/08** — the ADR must name the
   dense-only ablation (A2) as the *minimum comparator* for all
   downstream retrieval motions: 07 (GraphRAG) and 08 (autonomy-bounding)
   must report gain relative to **both** the 06 principal **and** the
   dense-only floor, so a weak-baseline artifact is detectable.
   One-sentence ADR addition binding the 05→06→07→08 sub-arc.

**Final synthesizer confidence in faithful consolidation: 0.92.**

## Bolt second opinion

Bolt-E4B (:8092 CPU) — `docs/research/second-opinion/06.md-bolt.json`:

- **agrees_with_primary_verdict: FALSE** (label-semantics, A-3 class, 5th application).
- Claims graded: **4/6 supported, 2 unverifiable** (the two "unverifiable" = the in-run feasibility claim and the model-card inference-cost claim — both operator-measurable, not citation errors).
- Dissent: "PASS (full)'s gate framing implies resolution of the motion, which contradicts the explicit EXPERIMENT REQUIRED status — the motion is provisionally accepted for testing, not settled."
- Adopted: the adjudication header already states "PASS (full) = the gate verdict, not a motion settlement … the ADR status is explicitly EXPERIMENT REQUIRED." The two-gate structure is a *provisional default* gated to the pre-registered 150-query battery. The gate verdict and the ADR status are recorded separately; the dissent is the same label-ambiguity class as A-3/18/19/20.


## Note for the operator

Cheapest first step (synthesizer's urgency ordering): **Candidate 2 —
the 10-minute feasibility check** — run it *before* anything else; it is
the design's own escape hatch and the single largest risk to the ADR's
resolution. If corpus ≥1000 + ≥5 S1 + ≥5 S2 queries hold, then freeze the
rubric (Candidate 1) and run the 150-query battery. If the check fails,
the fallback activates immediately (RRF fusion provisional, dense-only
ablation, reranker deferred) and the sub-arc's comparator floor is
**dense-only** — which Candidate 3 records as the minimum reporting
floor for 07/08 regardless. The sub-arc dependency (05→06→07→08) is now
explicit in the ADR: 07 (GraphRAG) and 08 (autonomy-bounding) will be
fired next in the pre-registered order and must report against both
floors.

## LFM3-1.7B second opinion (:8097, 2026-12-14)

- **verdict: PARTIAL** (finish=stop; independent family — LFM3 QAD-Q4 CPU lane, free-text mode per ops/research/second_opinion_lfm3.py)

> VERDICT: PARTIAL

Claims:
The adjudication asserts that RRF fusion (k=60) is the provisional default for Gate 1 and dense‑only as fallback floor; no reranker default before measurement with both sides at 0.50 confidence on F1b/F2/F3. It also claims ADR status EXPERIMENT REQUIRED was closed via a 10‑minute infeasibility fallback (corpus 2,407 docs, zero S2/romanization queries) and that BGE‑M3’s sparse‑weight cost claim was verified in‑run.

Dissent:
Bolt‑E4B explicitly disagrees with the primary verdict, saying “PASS (full)” implies resolution while ADR remains EXPERIMENT REQUIRED; it also flags two unverifiable claims (the feasibility check and the model‑card inference). The decision’s reliance on a provisional default and the risk that fallback becomes permanent if corpus <1,000 docs or query logs lack S1/S2 entries is not adequately addressed.

Alternative:
The strongest surviving alternative is to make the infeasibility fallback permanent — i.e., if the operator’s corpus stays under 1,000 documents or historical queries miss enough exact‑token/romanization matches, ADR never resolves and the principal remains “provisional” indefinitely. This operational risk was noted but treated as a candidate follow‑up rather than core methodological dispute.

Overall:
The primary verdict is partially supported by seat discipline, metrics, and decision structure, yet it leaves the experimental requirement unresolved and does not guarantee that fallback will stay permanent; therefore I dissent from full PASS support.
