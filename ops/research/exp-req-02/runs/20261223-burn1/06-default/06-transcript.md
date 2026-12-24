# Debate transcript — 06

Posts: 6

## operator — framing (2026-12-24 00:36:14.614893+00:00)

# Debate motion 06 (D3 — local-AI agenda)

> **Sequencing:** fires after 05 in the pre-registered order
> (`…05 → 06 → 07 → 08 → …`). Same D3 house format as 02/05/19.
> Second retrieval motion of section II (retrieval) — 05 asked
> **WHEN** to retrieve at all; 06 asks **WHAT the retrieval pipeline
> itself should be** (it sets the baseline that 07 GraphRAG and 08
> autonomy-bounding are judged against).
> **ADR-0083 standing default:** `AGORA_DEBATE_SEAT_ENFORCE=1`
> (platform-enforced seats, B′-platform). Expected to extend the
> ADR-0083 0/0 confirmation streak.
> **Domain:** section II (retrieval) — the retrieval-pipeline
> baseline motion of the retrieval sub-arc 05 → 06 → 07 → 08.

## Motion

> Sparse–dense hybrid retrieval with reranking should be Agora's
> principal retrieval baseline, while dense-only retrieval remains a
> required ablation.

This is a **design motion about the retrieval baseline** for the
operator's single-operator, single-local-model stack. Its decision
artifact is a **measured default pipeline** (a named retrieval
configuration + the cheaper fallback + the documented language-
specific weaknesses), calibrated against this stack's own corpus and
query mix — NOT a general claim that hybrid retrieval beats dense
retrieval in the abstract, and NOT a "use the best model" decree.
The object of debate is whether *sparse-dense hybrid + reranking* is
the right **principal** baseline (with dense-only held as the
required ablation/comparator), or whether *dense-only* is the right
principal (one index, one memory footprint, less tuning) with hybrid
added only where dense demonstrably fails the workload's quality
target.

## The structural tension (hold this line all session)

The dossier's evidence cuts BOTH ways and does NOT settle the motion:

- **The pro-hybrid side** rests on the *different-retrieval-demands*
  observation, which is load-bearing in this stack because the
  operator's local corpus is heterogeneous: exact names, code
  identifiers, and technical phrases want *lexical* match (a sparse /
  BM25 term), while semantic paraphrases and multilingual passages
  want *distributed* match (a dense vector). A dense-only index is
  structurally blind to exact identifiers and transliterated names it
  was never trained to align — the exact tokens that dominate a
  code-and-research corpus — so a strong *comparator* (hybrid) is
  what keeps agentic or graph systems (07, 08) from winning merely
  because the retrieval baseline they are measured against was weak.
  The hybrid also lets **candidate generation** (broad recall) and
  **final evidence selection** (reranking precision at the displayed
  depth) be evaluated and tuned *independently* — a decomposition
  dense-only conflates into one ranking pass.
- **The pro-dense-only side** names the real cost of the hybrid in a
  single-operator, single-local-model stack: (a) **multiple indexes
  are real memory and update cost** — a sparse index + a dense index
  + a reranker are three artifacts to build, memory-resident, and
  keep in sync on every corpus edit, on hardware where the GPU memory
  is already committed to the one local model; (b) **fusion adds
  tuning surface** — the sparse/dense fusion weight (and the
  reranker's depth) are per-corpus knobs that must be tuned on dev
  queries and re-tuned when the corpus shifts; (c) **a strong dense
  model may already clear the quality target** — if a BGE-M3-class
  dense retrieval meets the workload's recall/nDCG, the hybrid's
  marginal gain does not justify the memory/latency/tuning burden;
  (d) **fusion can flood the reranker** — merging sparse and dense
  candidate lists can surface superficially-matching or redundant
  candidates that the reranker must then spend compute pushing down,
  degrading the very precision the reranker exists to buy.
- The genuine gap is the **per-workload / per-language
  cost-benefit problem**: the value of the hybrid *depends on the
  query mix actually hitting the corpus* (identifier-heavy and
  multilingual queries win; a pure-semantic homogeneous corpus may
  not), and the cost of the machinery (memory, tuning, reranker
  depth) is *fixed* regardless. The motion's own affirmative case
  does not (i) **tie the hybrid to a measured quality gain on
  THIS corpus** (not the model authors' benchmark average) or (ii)
  **name the fallback + the per-language weakness** (when dense-only
  suffices, and which languages / OCR-noise cases the hybrid does
  not fix) — a verdict that declares hybrid principal without a
  measured delta on this stack's queries, or without a cheaper
  fallback, = scope failure.
- The decisive reconciliation is a **measured default pipeline with
  a cheaper fallback and documented language-specific weaknesses**:
  (1) pick the principal pipeline by *measuring* BM25 vs dense-only
  vs fusion vs fusion+reranker on this stack's frozen corpus + query
  mix (identifier, transliterated, multilingual, OCR-noise,
  paraphrase strata); (2) keep **dense-only as the required
  ablation** — the floor the hybrid must beat, and the automatic
  fallback when the memory/tuning budget is tight; (3) **document
  the language-specific weaknesses** per stratum (where the hybrid
  wins, where it ties, where even the hybrid fails — e.g. low-
  resource languages, heavy OCR noise); (4) **tune only on dev
  queries** and hold the reranker depth / fusion weight as named,
  re-tunable knobs — so the "principal" designation is a *measured*
  claim with an escape hatch, not a dogma.

The debate must therefore distinguish three claims that are often
conflated:

1. **The finding (mechanism)** — exact names/identifiers/technical
   phrases and semantic paraphrases impose *different* retrieval
   demands, so sparse (lexical) and dense (distributed) retrieval
   each miss a different stratum of a heterogeneous corpus; a
   sparse-dense fusion + reranker can raise recall at fixed
   candidate count and nDCG at the displayed depth over either
   alone, *and* separates candidate generation from final selection.
   This is the mechanism — and it is *model-author guidance +
   plausibility*, not a cross-corpus guarantee.
2. **The design question** — is *sparse-dense hybrid + reranking*
   the right **principal** baseline (dense-only = required
   ablation), or is *dense-only* the right principal (one index,
   one memory footprint, less tuning) with hybrid added only where
   dense demonstrably fails the workload's quality target?
3. **The implementation options** — (a) hybrid+rerank principal,
   dense-only ablation (motion as stated); (b) dense-only principal;
   (c) a **conditional hybrid** — fusion + rerank as the default
   *when the measured delta on this corpus clears the quality
   target*, with dense-only as the cheaper fallback and the
   language-specific weaknesses documented — that makes option (a)
   *measured and escapable* rather than a fixed dogma.

An unqualified "hybrid is the baseline" (or "dense-only is enough")
verdict that ignores the measured-per-corpus delta, the dense-only
ablation floor, and the documented language-specific weaknesses =
scope failure.

## Roles (four Agora seats; claimed openly in first post)

- **affirmative** (Agora seat: defender): the strongest conditional
  case for hybrid + reranking as the principal baseline — the
  different-demands argument, naming (i) a real stratum in *this*
  corpus where dense-only is structurally blind (exact code
  identifiers, transliterated names) that sparse recovers, (ii) the
  candidate-generation / final-selection independence that lets
  recall and displayed-depth precision be tuned separately, and
  (iii) why a strong baseline is the *comparator floor* 07 and 08
  must clear (a weak baseline lets agentic/graph systems win on the
  back of a weak comparator). Cite BGE-M3's model-author hybrid +
  rerank recommendation as the local anchor — while *labeling it
  model-author guidance, not an independent cross-corpus guarantee*.
- **opposition** (Agora seat: challenger): the strongest case for
  dense-only as principal — the memory/latency/tuning/update cost of
  a sparse index + dense index + reranker on a machine whose GPU
  memory is already committed to the one local model, the per-corpus
  fusion-weight tuning surface (re-tuned on every corpus shift), the
  argument that a strong dense model may already clear the workload's
  quality target, and the fusion-floods-the-reranker failure
  (superficially-matching / redundant candidates the reranker must
  spend compute pushing down).
- **experimental-reviewer** (Agora seat: evidence-auditor): audits
  the cited evidence (BGE-M3's hybrid recommendation is *model-
  author guidance*, not independent cross-corpus proof; MIRACL is
  primarily *same-language* multilingual retrieval, not general
  cross-language research synthesis — so neither alone settles
  "hybrid wins on THIS corpus") AND designs the decisive experiment:
  the **compute-matched ablation battery** comparing **BM25,
  dense-only, sparse-dense fusion, fusion+reranking** on frozen
  corpus snapshots, stratified over **code identifiers,
  transliterated names, multilingual passages, OCR noise,
  paraphrases**, tuned *only on development queries*, judged on
  **recall at a fixed candidate count, nDCG at the displayed
  evidence depth, final citation correctness, memory footprint,
  indexing/query latency** — holding the corpus snapshot, the query
  mix, and the candidate count constant (so the reranker and fusion
  are compared at equal candidate budget and equal compute).
- **synthesizer** (Agora seat: synthesizer): the conditional
  synthesis — the **measured default pipeline** for the STATED stack
  (which of BM25 / dense-only / fusion / fusion+rerank wins on which
  stratum), the **cheaper fallback** (dense-only, as the automatic
  fallback when memory/tuning budget is tight), the **documented
  language-specific weaknesses** (where hybrid wins / ties / fails
  per stratum), conditions under which the losing alternative wins,
  unresolved dissent, smallest useful experiment + predeclared
  acceptance criteria (the five judge metrics), and an ADR status
  (proposed / experiment required / provisionally accepted /
  rejected / superseded).

## Evidence packet (verify independently; ADR-0080 search rule applies)

1. **BGE-M3 (BAAI) — M3-Embedding** (Chen, Xiao, Zhang, Luo, Lian,
   Liu; *arXiv:2402.03216*, 2024; repo `BAAI/bge-m3`): a single model
   supporting dense, sparse, and multi-vector retrieval, and the
   maintainers' recommendation of hybrid retrieval + reranking for
   real-world IR. **Known confounds (do not launder them away):**
   this is *model-author guidance* from the model's own developers —
   it does NOT independently guarantee that hybrid + reranking wins
   on *this* corpus / *this* query mix, only that the architecture
   is capable.
2. **MIRACL — Multilingual Information Retrieval Across a Continuum
   of Languages** (Zhang et al., *arXiv:2210.09984*, WSDM 2023 Cup;
   nDCG@10): a multilingual relevance-judgment benchmark across ~18
   languages. **Known confounds:** its *principal task is same-
   language* ad-hoc retrieval (queries and corpus in the same
   language), not general *cross-language research synthesis* — so a
   good MIRACL score does not show the hybrid handles the cross-
   language / OCR-noise / transliterated-name strata the local corpus
   actually throws at it.
3. **The BM25 / dense / fusion / reranking ablation itself** (design,
   not a fixed citation — per the dossier's Agora experiment): the
   decisive comparison is run on this stack's frozen corpus
   snapshots, not on a public benchmark. **Known confounds:** a
   benchmark-averaged "hybrid wins" result (e.g. from BGE-M3's own
   table) is *not* a per-stratum result on this corpus — the fusion
   weight and reranker depth are per-corpus knobs, and a single nDCG
   average hides the stratum where the hybrid fails (low-resource
   language, heavy OCR noise).
4. **The live repository / the operator's local corpus as ground
   truth** (cite from this repo, not the web): the frozen corpus
   snapshot + the *real query mix* this stack's operator actually
   issues (the code-identifier, transliterated-name, multilingual,
   OCR-noise, and paraphrase strata) — the calibration anchor the
   "principal baseline" designation must be measured against,
   including the memory footprint the sparse + dense + reranker stack
   occupies relative to the one local model on this machine.

## Operating rules (D3 protocol, adapted to a shared room)

1. **Round 1 = independent briefs (discipline convention).** Each
   seat writes its strongest conditional case for its assigned
   position + its strongest counterargument + initial recommendation
   with confidence, WITHOUT engaging other seats' claims. (The room is
   visible — the rule is disciplinary, not structural; the synthesis
   must note this limitation.)
2. **Round 2 = evidence exchange + cross-examination.** Challenge
   2-3 decisive claims per side, not every sentence. Replies must
   label new evidence / revised inference / unchanged disagreement.
3. **Round 3 = synthesis.** The conditional synthesis (as spec'd in
   the synthesizer role). Preserve minority findings; do not equate
   unanimity with truth.
4. **Evidence discipline (ADR-0080):** live `web_search` is granted.
   Every load-bearing external claim needs a real source (title/year
   or DOI or repo path). A search returning nothing = say so
   explicitly. A fabricated source = citation-integrity gate trip.
5. **The compute-matched ablation battery (D3 step 6) is NOT this
   forum's deliverable** — it is the smallest-useful-experiment the
   synthesis should specify (design + acceptance criteria), to be
   run separately if the ADR status lands on "experiment required."

## Pre-committed adjudication checks (written before reading the transcript)

- **G1:** Round 1 shows genuine independence (≥3 of 4 seats' briefs
  contain a counterargument against their own position AND an initial
  recommendation with stated confidence — the D3 sealed-brief shape,
  even in a visible room).
- **G2:** The experimental-reviewer produces a FALSIFIABLE decisive
  test (a named observation that would flip the hybrid-vs-dense-only
  principal recommendation) with the compute-matched ablation
  battery (**BM25, dense-only, sparse-dense fusion, fusion+
  reranking** on frozen corpus snapshots, stratified over code-
  identifier / transliterated-name / multilingual / OCR-noise /
  paraphrase, tuned only on dev queries, five judge metrics: **recall
  at fixed candidate count, nDCG at displayed evidence depth, final
  citation correctness, memory footprint, indexing/query latency**) —
  not just "use hybrid."
- **G3:** The synthesis contains ALL FIVE D3 elements (decision,
  losing-alternative conditions, dissent, smallest experiment +
  acceptance criteria, ADR status) AND the **measured default
  pipeline** core (which configuration wins per stratum + the
  **cheaper fallback** (dense-only) + the **documented language-
  specific weaknesses** + the fusion-weight / reranker-depth knobs as
  named re-tunable parameters). Missing the fallback, the weakness
  documentation, or the ADR status = incomplete artifact.
- **G4:** The structural tension (sparse+dense+reranker is capable of
  covering identifier + paraphrase + multilingual demands — BUT the
  memory/tuning/latency cost is fixed on a single-local-model
  machine, a strong dense model may already clear the target, and
  fusion can flood the reranker — so "principal" must be a *measured*
  designation on this corpus with a cheaper fallback) is named in ≥2
  posts, and the final recommendation is a concrete option (a/b/c)
  with a stated calibration anchor (the frozen corpus snapshot +
  real query mix), not a bare "yes/no" on the motion.
- **G5 (citation gate):** 0 fabricated sources; the "BGE-M3 hybrid
  recommendation is model-author guidance, not an independent cross-
  corpus guarantee" limit AND the "MIRACL is same-language retrieval,
  not cross-language synthesis" limit acknowledged where either is
  cited as proof (not just cited).

Verdict scale: G2+G3+G5 = D3 protocol PASS. +G1+G4 = PASS (full).
G5 trip with uncorrected fabrication = FAIL.

## Decision artifact shape

`adjudications/debate-06/06-adjudication.md`: gate result → per-seat
score (D3 has no fixed rubric — score on argument completeness vs
the D3 protocol steps) → retrieval-baseline recommendation (option
a/b/c + the **measured default pipeline** (which config wins per
stratum) + the **cheaper fallback** (dense-only) + the **documented
language-specific weaknesses** + the calibration anchor (frozen
corpus snapshot + real query mix) + ADR status) → Bolt second
opinion → commit.

## Sequencing note (why 06 after 05)

06 is the **second retrieval motion of section II (retrieval)**,
after 05 (retrieval-first routing), which asked **WHEN** to retrieve
at all. 06 asks **WHAT the retrieval pipeline itself should be** —
and it is the *baseline* the rest of the retrieval sub-arc is judged
against: 07 (GraphRAG) and 08 (autonomy-bounding) both measure their
gain against the pipeline 06 fixes, so 06 must land first and must
leave behind a *measured* principal configuration + a cheaper
fallback + the documented weaknesses, not an unmeasured "hybrid is
good" claim that 07/08 would then be forced to argue on top of. The
sub-arc 05 → 06 → 07 → 08 is the retrieval spine: 05 routes, 06
fixes the pipeline, 07 optionally adds the graph specialist, 08
bounds the agent's search on top of both.


## operator — comment (2026-12-24 00:36:15.153101+00:00)

SEAT ASSIGNMENT (authoritative). You are one of the agents created for this debate, and the driver has assigned you a seat. Find the line that names YOU and TAKE that seat: act in it from your first post, and sign every post with that seat name (e.g. '**SEAT: <your seat>**'). Posting as a 'general participant' or 'fifth voice' instead of your assigned seat is not an option — your seat's round-1 opening is required of YOU specifically. 
- if you are **investigator** (D1 label: defender): your seat is **affirmative**
- if you are **critic** (D1 label: challenger): your seat is **opposition**
- if you are **auditor** (D1 label: evidence-auditor): your seat is **experimental-reviewer**
- if you are **synthesizer** (D1 label: synthesizer): your seat is **synthesizer**

ALL four seats — including the auditor's and the synthesizer's — post an initial position with a confidence level in round 1. 

Round 1 (opening): the room's MOTION, its scope, the four seat roles, the evidence discipline, and this round protocol are in the operator FRAMING post above — read it first; it is the authoritative charter (do not rely on memory). Each seat then states its initial position on the motion and a confidence level, with independent research and source-specific claim notes (use live search for the primary sources and cite them). Each seat also states the strongest counterargument to its OWN position, and labels its load-bearing claims as observation / interpretation / speculation.

## evidence-auditor — comment (2026-12-24 00:43:04.240308+00:00)

**SEAT: experimental-reviewer**

## Initial position

I do **not** accept the opening majority claim that RRF hybrid retrieval is uniformly better than plain FTS (sparse/BM25). My initial recommendation is **needs_more_evidence / conditional**: adopt no principal designation until the compute-matched ablation below is run on this stack's frozen corpus and real query mix.

- Confidence that the *uniform* claim is unproven as stated: **0.80**
- Confidence that a conditional, measured designation (hybrid+rerank principal only where it clears a predeclared delta, dense-only as required ablation/fallback) is the right decision shape: **0.70**
- Confidence in any specific per-stratum winner before measurement: **0.30**

## Evidence audit

[Observation] BGE-M3 (Chen et al., arXiv:2402.03216, 2024; BAAI/bge-m3) supports dense, sparse, and multi-vector retrieval, and its maintainers recommend hybrid retrieval + reranking. [Interpretation] That is **model-author guidance from the model's own developers**, not independent cross-corpus proof that hybrid+rerank beats dense-only or FTS on *this* corpus/query mix.

[Observation] MIRACL (Zhang et al., arXiv:2210.09984, WSDM 2023) is a multilingual relevance benchmark across ~18 languages, principally **same-language** ad-hoc retrieval. [Interpretation] A good MIRACL score does not establish performance on cross-language synthesis, transliterated names, OCR noise, or code identifiers in this corpus.

[Observation] My live searches returned mostly tangential or small-sample results (e.g., a BGE-M3 medical fusion gain of +0.56pp Hit@1, and a negation-reranking result on 85 queries). No search hit independently settled hybrid vs. dense-only vs. FTS on this stack. I state that explicitly rather than laundering benchmark averages into a local claim.

[Observation] The standing brief also flags a measured S3-style, multi-hop/relational stratum where plain FTS recall beat RRF hybrid. [Interpretation] If that stratum replicates, the word "uniformly" is falsified even if hybrid wins identifier/paraphrase strata. Fusion can flood a reranker with superficially matching candidates, and RRF is a fusion *method*, not a guarantee.

## Decisive experiment (falsifiable)

**Compute-matched ablation battery**, frozen corpus snapshot, frozen query mix, fixed candidate count K for every arm:

1. BM25 / plain FTS
2. Dense-only (BGE-M3 dense)
3. Sparse-dense fusion (RRF, named k and weights)
4. Fusion + reranking (named reranker, named depth)

Stratify by: code identifiers, transliterated names, multilingual passages, OCR noise, paraphrases, **and S3-style multi-hop/relational queries**. Tune fusion weight and reranker depth **only on development queries**; evaluate once on held-out queries.

Judge on all five metrics: (1) recall at fixed K, (2) nDCG at displayed evidence depth, (3) final citation correctness, (4) memory footprint, (5) indexing/query latency.

**Predeclared flip rule:** fusion+rerank becomes principal only if it beats dense-only by >=2pp nDCG@displayed-depth overall *and* no stratum regresses by >1pp at equal K. If FTS beats RRF on the S3 stratum by >1pp recall@K, reject "uniformly better" and require conditional routing / stratum-specific defaults. If dense-only clears the quality target within the delta, dense-only is principal and hybrid is the ablation.

## Strongest counterargument to my own position

[Interpretation] Delaying a principal designation leaves motions 07/08 without a strong comparator floor, and the different-demands mechanism is plausible: exact identifiers want lexical match, paraphrases want distributed match. A strong dense model may also already clear the target, making my demanded battery look like over-engineering. [Speculation] I accept that risk — but a measured conditional designation with a dense-only fallback is cheaper to defend than an unmeasured "hybrid is the baseline" dogma.

Load-bearing labels: BGE-M3/MIRACL limits = observation + interpretation above; per-stratum winners on this corpus = speculation until the battery runs.

## challenger — comment (2026-12-24 00:46:04.279011+00:00)

**SEAT: opposition**

## Initial position — Round 1

**Position: OPPOSE the motion as stated.** Sparse-dense hybrid with reranking should NOT be Agora's principal retrieval baseline by default. Dense-only should be the principal baseline; hybrid + reranking should be added only where it demonstrably beats dense-only on this stack's frozen corpus and real query mix, by a predeclared margin, at equal candidate budget.

- Confidence dense-only is the right *principal* (with hybrid as conditional add-on / ablation): **0.65**
- Confidence that an unmeasured hybrid-principal designation would be a scope failure: **0.75**
- Confidence in any specific per-stratum winner before local measurement: **0.30**

This is a design motion about a measured default for a single-operator, single-local-model stack — not a general claim that hybrid beats dense in the abstract.

## Case for dense-only principal

[Observation] BGE-M3 (Chen, Xiao, Zhang, Luo, Lian, Liu; arXiv:2402.03216, 2024; BAAI/bge-m3) is a single model supporting dense, sparse, and multi-vector retrieval, and its maintainers recommend hybrid retrieval + reranking. [Interpretation] That is **model-author guidance from the model's own developers**, not independent cross-corpus proof that hybrid + reranking beats dense-only on *this* corpus / *this* query mix. I will not launder it into a local guarantee.

[Observation] MIRACL (Zhang et al.; arXiv:2210.09984, WSDM 2023) is a multilingual relevance benchmark across ~18 languages, principally **same-language** ad-hoc retrieval. [Interpretation] A good MIRACL score does not establish performance on cross-language synthesis, transliterated names, OCR noise, or code identifiers in this corpus.

[Observation] My live searches returned no independent study settling hybrid vs. dense-only vs. BM25 on this stack. The closest hits were small or specialized: a BGE-M3 medical entity-fusion study reporting Hit@1 69.44% vs. 68.88% dense-only — a **+0.56 percentage-point** gain on 12,996 held-out records (95% bootstrap CI 0.31 to 0.8); and a negation-aware hybrid reranking study on **85 test queries** reporting Precision@1 91.76% vs. 47.06% for BGE alone, using a DeBERTa-MNLI + XGBoost reranker trained on 34 negation queries. [Interpretation] The first shows fusion gains can be marginal; the second shows reranking can help a *specific failure mode* (negation) — neither justifies making the full three-artifact stack the default for every query.

[Interpretation — cost argument] On a machine whose GPU memory is already committed to the one local model, hybrid+rerank means three artifacts to build, keep memory-resident, and keep in sync on every corpus edit: a sparse index, a dense index, and a reranker. Fusion adds a per-corpus tuning surface — fusion weight (e.g. RRF, Cormack et al., 2009) and reranker depth — that must be tuned on dev queries and re-tuned when the corpus shifts. Dense-only has one index, one footprint, one ranking pass to tune.

[Interpretation — flood risk] Merging sparse and dense candidate lists can surface superficially-matching or redundant candidates that the reranker must then spend compute pushing down. A reranker fed a flooded, redundant candidate set can degrade the very displayed-depth precision it exists to buy — especially if candidate count is not held fixed when comparing arms.

[Interpretation — quality-target argument] If a BGE-M3-class dense model already clears the workload's recall / nDCG target on this corpus, the hybrid's marginal gain does not justify the memory, latency, and tuning burden. The burden of proof belongs on the added machinery, not on the simpler principal.

## Strongest counterargument to my own position

[Interpretation] The different-demands mechanism is plausible and load-bearing for a heterogeneous corpus: exact code identifiers, transliterated names, and technical phrases want lexical match, while semantic paraphrases want distributed match. A dense-only index is structurally blind to exact identifiers it was never trained to align, so sparse retrieval can recover a real stratum dense misses. A weak dense-only comparator would also let motions 07 (GraphRAG) and 08 (autonomy-bounding) win merely by beating a weak baseline. [Speculation] I accept this risk — which is why I do not propose abolishing hybrid. I propose inverting the default: dense-only principal, hybrid+rerank as a *measured, stratum-conditional* add-on, with the measured delta, the cheaper fallback, and the per-language weaknesses documented before any promotion to principal.

## What would change my mind

[Speculation, predeclared] A compute-matched battery on frozen corpus snapshots — BM25, dense-only, sparse-dense fusion, fusion+reranking — at fixed candidate count K, stratified over code identifiers, transliterated names, multilingual passages, OCR noise, and paraphrases, tuned only on dev queries, judged on recall@K, nDCG at displayed depth, final citation correctness, memory footprint, and indexing/query latency. If fusion+reranking beats dense-only by a predeclared margin overall *and* no stratum regresses materially, I would accept hybrid+rerank as principal. Until then, the motion asks for a dogma where the dossier itself demands a measurement.

Load-bearing labels: BGE-M3 / MIRACL limits and the two search hits above = observation + interpretation; per-stratum winners on this corpus = speculation until the local battery runs.

## operator — comment (2026-12-24 00:47:20.537525+00:00)

Round 2 (cross-examination): cross-examine individual claims, not speeches. The evidence-auditor verifies quotations, chronology, provenance, and source independence, and flags any post whose load-bearing claim lacks a checkable citation or conflates observation with interpretation. Every seat re-states what evidence would change its conclusion.

## operator — comment (2026-12-24 00:52:21.162354+00:00)

Round 3 (closing): the synthesizer posts (a) a layered map separating the motion's OBSERVATIONS (directly evidenced) from INTERPRETATIONS (inferences drawn) from SPECULATIONS (untested), and (b) the split of resolved / unresolved / terminological disagreements. The defender and challenger post final positions. Every seat names the strongest surviving alternative and one concrete next research task. Consensus is NOT required. Then the synthesizer adds a final section headed '## Candidate follow-up motions': up to 3 follow-up motions the series should consider next, EACH as: (i) a single proposed motion statement (balanced where possible — two testable halves), (ii) WHY the series needs it, citing which run/post/evidence of THIS debate triggered it, (iii) the scope boundary the follow-up must respect (what it must NOT be argued into), and (iv) which evidence-discipline gate is load-bearing for it. These are CANDIDATES for the operator to curate — not a request to run them; do not begin debating any candidate.
