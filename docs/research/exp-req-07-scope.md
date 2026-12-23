# EXP REQ 07 — calibration-anchor scoping (2026-12-22)

Status: **protocol specified, two blockers — not fire-ready.**
The anchor is the cheapest decisive measurement in Appendix A
when it works; the blockers are provenance, not method.

## Row

Appendix A row 07 (motion 07, D3): verdict "GraphRAG vs plain
dense RAG — specialist adoption gate (c), conservative
provisional pending the calibration anchor"; experiment
required: "calibration-anchor measurement". The anchor is the
single decisive unmeasured variable that collapses (a)
graph-by-default vs (c) specialist gate.

## What is specified (adjudication, 2026-12-10)

- **Corpus snapshot:** token count, entity density, doc count,
  alias-pair count.
- **Query log:** 100+ natural-language queries, stratified by
  *structural* properties (named-entity count, hop depth,
  corpus-wide language presence, quantifier type) — **never by
  whether the graph answered better (tautology fix)**.
- **Decision rules:** corpus <80K tokens → (c) confirmed a
  priori, no experiment; 80K–120K+ → full stratified
  comparison; query mix >70% precise-lookup → (c) regardless of
  scale; 35–40%+ relational/corpus-wide → convergence regime,
  choice is a policy judgment; <35% relational → (c) with
  narrow triggers (strata 3–4 only).
- **Complementary prerequisite:** pre-register the full
  stratified-comparison protocol as a frozen document *before*
  measuring the anchor, so the experiment is decisive, not
  descriptive.

## Unknowns (blockers)

1. **Which corpus is "the operator's corpus"?** The adjudication
   says "the operator's corpus" without naming it. Candidates:
   Agora's `passages` table (the research KB, `backend/src/agora/db/models.py:849`)
   or a personal KB. The decision rules' thresholds (80K/120K
   tokens) are meaningless until the corpus is identified.
2. **Query-log provenance.** "Natural-language queries" must
   come from actual operator usage. No query log exists; the
   debate's own runs used curated motions, not operator
   queries. Synthesizing a query set risks baking in the
   stratum distribution the measurement is supposed to discover.
   Options: (i) log real queries for a fixed window (weeks of
   usage, slow); (ii) reconstruct from session history
   (available now, biased toward agent-generated queries);
   (iii) accept a synthetic set with the bias declared and the
   decision rules applied with a sensitivity note. This is a
   methodological decision, not a build task.
3. **No snapshot tooling exists.** No corpus-snapshot or
   query-stratification script exists in the repo; the ARA
   calibration harness is the closest template. Build: ~1 day
   (read-only against the passages table + a stratification
   classifier for the four structural properties).

## ETA

Corpus snapshot build + measurement: ~1 day once the corpus is
identified. Query-log collection: days-to-weeks depending on
the provenance option chosen. The anchor itself is zero-GPU
(CPU-only, read-only) — the cost is provenance, not compute.
