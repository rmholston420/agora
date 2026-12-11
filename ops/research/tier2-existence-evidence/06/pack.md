# a-1 evidence pack — 06 (local/medium)

> Identical bounded input for arms A/B/C/D (protocol §3: matched
> source access). Source: the original charter (ops/research/motions/06.md),
> task-input sections only. Answer-encoding sections EXCLUDED:
> Roles (four Agora seats; claimed openly , Operating rules (D3 protocol, adapted to, Pre-committed adjudication checks (writt, Decision artifact shape, Sequencing note (why 06 after 05).
> Bounded pack; no live search at run time.

## Question
What retrieval architecture should be the default: long-context fill, retrieval-first, or a gated hybrid?

## Task input (charter sections, answer sections excluded)

### Motion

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

### The structural tension (hold this line all session)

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

### Evidence packet (verify independently; ADR-0080 search rule applies)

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
