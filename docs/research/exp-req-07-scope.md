# EXP REQ 07 — calibration-anchor scoping (2026-12-22)

Status: **RESOLVED 2026-12-24 — anchor measured, decision (c) with narrow
triggers (strata 3–4 only).** Tooling: `ops/research/exp_req_07/`
(`snapshot.py`, `anchor.py`, `graphrag_arm.py`, 10 tests). Result:
`ops/research/exp_req_07/anchor-2026-12-24/` — corpus = Agora `passages`
table (9,154 passages, ~339,558 tokens text-only; far above 120K), query
mix n=200 from session-history reconstruction (bias declared):
precise-lookup 3.0%, relational 18.0%, corpus-wide 15.5% → <35% relational
→ (c) with narrow triggers. The two blockers below are historical; the
remaining work is a GraphRAG-vs-dense stratified comparison only for
strata 3–4 triggers, and re-measuring the anchor against a real query
log when one accumulates. Frozen protocol:
`docs/research/exp-req-07-frozen-protocol-2026-12-24.md`.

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

## Real-corpus k-sweep (2026-12-26, lane-safe)

`python3 -m exp_req_07.graphrag_arm` against the live Agora `passages`
corpus (9,154 passages), 2 answerable tasks, unanswerable excluded:

- k=3: dense 0.75, graph 0.00
- k=5: dense 0.75, graph 0.25
- k=10: dense 0.75, graph 0.25
- k=20: dense 1.00, graph 0.25

Directional only (n=2), but consistent with decision (c): dense
retrieval is not beaten by the entity-graph arm at any k. Strata 3–4
triggers remain the only case for re-opening the comparison.
