# Debate 07 — Adjudication (D3, draw #20)

**Motion 07** (local-AI agenda, retrieval section II.2): **GraphRAG
(entity/relation graph over the corpus) vs. plain dense RAG** for a
single-operator local knowledge base — and where the graph should sit
relative to the 06 hybrid principal. Run `01a2606d-cfc3` / room
`01a2606d-cdd3`. Seats: affirmative / opposition / experimental-reviewer /
synthesizer (AGORA_DEBATE_SEAT_ENFORCE=1).

## Metrics

| | |
|---|---|
| Wall | 2056.2 s ≈ **34.3 min** |
| Posts | 26 (22 seat-bearing, 22 self-classified) |
| Model calls | 53 |
| Tokens | 1,408,981 prompt + 113,726 completion = **~1.52M** |
| Seat discipline | **in_seat 22/22, crosstalk 0, drift 0** (driver) — CLI agrees (n=22, 1.0/0.0/0.0) |

**ADR-0083 draw #20 = 0/0. Streak 20/20 (D2×4 + D3×14 + D1×3).**

## Verdict: PASS (full, GATE)

> *PASS (full) = the gate verdict, not a motion settlement. The ADR status
> is explicitly **EXPERIMENT REQUIRED**; the design choice is a
> **conservative provisional** (c) pending the calibration anchor
> measurement.* (A-3 label-semantics note, 6th application.)

### G1–G5
- **G1 (motion string):** verbatim vs dossier (audit `86e7f75`).
- **G2 (seat discipline):** 22/22, 0/0 — both driver + CLI agree. PASS.
- **G3 (round structure):** 3 rounds + synthesizer closing, per D3 house format.
- **G4 (convergence accounting):** all 4 seats confirm the ADR status
  (EXPERIMENT REQUIRED), the 7 metrics, the 80K–120K sensitivity band, the
  tautology fix (strata defined by structural properties, not outcome), and
  the falsification conditions. The residual is a **design-value
  disagreement** (auditability vs implementation simplicity) that the
  experiment *cannot* resolve — recorded, not a dispute (synthesizer
  01a26086; opposition confidence 0.50, unchanged).
- **G5 (citations):** **0 fabricated.** Cited external source: GraphRAG
  (arXiv:2404.16130) — pre-verified primary source. The opposition
  **self-retracted a deflection** mid-run ("operator's own notes" as a
  graph alternative was "a deflection, not an argument"; credited the
  workspace value as a reason to *build/maintain* the graph, not to make it
  the default path). Honest self-correction; 0 fabricated net.

## Decision artifact

**Settled (all seats):** the motion has **two candidate design answers** and
a **single decisive unmeasured variable** that collapses the choice:

- **(a) Graph-by-default** (affirmative's original; opposition's final
  form): the graph is the default retrieval path.
- **(c) Specialist adoption gate** (the converged *conservative provisional
  design*): the **06 hybrid baseline is the default passage retriever**;
  the graph is **triggered for strata 3–4** (multi-hop / corpus-wide
  queries) **+ operator-initiated browsing**; a **two-stage fallback**
  (06 first, escalate to the graph on low-confidence top-k or operator flag)
  bounds the misroute cost to one extra retrieval pass; **source-span
  preservation is mandatory** (graph answers must carry the underlying
  text spans, not graph-node summaries).

**Framing correction (accepted by the synthesizer):** (c) is the
*conservative* answer — it requires **less** measured evidence to justify
(only needs the graph to clear the 06 baseline on strata 3–4, not the query
mix to be relational-dominated). (a) is the answer the **convergence
regime** would support (more evidence required). (c) is the *provisional*
design because it is the **lower-evidence-burden** choice, **not** because
it is preferred. In the convergence regime (query mix >35–40% relational),
the design choice reduces to a **policy judgment** (simplicity vs
auditability) — (a) is the *supported answer in that regime, not a
fallback*.

**The calibration anchor** (the single decisive unmeasured variable,
affirmative + opposition independently named it): freeze the operator's
corpus (token count, entity density, doc count, alias-pair count) + log
100+ natural-language queries, **stratified by structural properties**
(named-entity count, hop depth, corpus-wide language presence, quantifier
type) — **NOT by whether the graph answered it better (tautology fix)**.
**Decision rules:**
- corpus **<80K tokens** → specialist gate confirmed *a priori*, no
  experiment;
- corpus **80K–120K+** → run the full stratified comparison;
- query mix **>70% precise-lookup (stratum 1)** → specialist gate confirmed
  regardless of corpus scale;
- query mix **35–40%+ relational/corpus-wide** → convergence regime
  confirmed, design choice = policy judgment;
- query mix **<35% relational** → (c) confirmed with narrow trigger classes
  (strata 3–4 only).

**Seven metrics** (the experimental-reviewer's count, not the opposition's
"six"): claim-level support, relation accuracy, global coverage, indexing
cost, update latency, graph-induced unsupported inferences, **escalation
rate** (the operationalization of "is the specialist gate a default in
practice?").

**Corpus-scale sensitivity band 80K–120K** named as the gate input.
**Falsification conditions** pre-registered (all four conjuncts).
**Poisoning-event rate** as a named gate input (heavy-tailed, not a single
number). Statistical-power note: >=30 queries/stratum is the *minimum* for
detecting 20–30% per-stratum deltas; a stratum with <30 natural queries is
flagged under-powered → its falsification condition is *descriptive, not
confirmatory*.

**Workspace/discovery value** (the graph surfacing entity connections the
operator didn't know to ask about) is **out-of-scope for the retrieval
benchmark** — named as a separate **usability/navigation evaluation**. The
claim "the graph surfaces connections the operator didn't know to ask
about" is currently a **SPECULATION** (no usability data); no design
decision about browsing-mode scope is made on it until measured.

**ADR status = EXPERIMENT REQUIRED** (all four seats). **Synthesizer
confidence in the synthesis as a faithful record: 0.85.**

**Candidate follow-up motions** (ordered by dependency):
1. **Calibration anchor measurement** (corpus snapshot + query mix) — the
   prerequisite that collapses the ADR from "experiment required" to a
   design decision (or to the full experiment). The gate: strata defined by
   structural properties independently of the graph's measured performance
   (the tautology fix is load-bearing).
2. **Routing-heuristic accuracy** — the v1 two-stage router's heuristic
   layer (corpus-wide language, ≥3-entity threshold, relational phrasing)
   misroute rate <15% on the operator's *actual* query distribution (pre-
   registered threshold; if >15%, the gate's benefit narrows to the
   auditability argument alone, not eliminated — the fallback bounds the
   cost). Can run parallel to / after Candidate 1.
3. **Discovery dimension (workspace value as a structural property)** —
   independent of both; a usability/navigation evaluation, not a retrieval
   benchmark; gated on converting the discovery claim from SPECULATION to
   OBSERVATION before any browsing-mode design decision.

**Cheapest first step (Candidate 1):** freeze the corpus + collect/stratify
the query log. **Complementary prerequisite (experimental-reviewer's):**
**pre-register the full stratified-comparison protocol as a frozen
document BEFORE the calibration anchor is measured** (stratum definitions,
arm configs, metric rubrics, failure-mode injection procedures, statistical
thresholds, power analysis) — so the experiment's result is *decisive*, not
*descriptive*. The calibration anchor tells you *whether* to run the
experiment; the pre-registration tells you *how*, so it's valid.

## Bolt second opinion

Bolt-E4B (:8092 CPU) — `docs/research/second-opinion/07.md-bolt.json`:

- **agrees_with_primary_verdict: FALSE** (label-semantics, A-3 class, 6th application).
- Claims graded: **4/4 supported.**
- Dissent: "PASS (full, GATE) implies a resolution, yet the artifact concludes EXPERIMENT REQUIRED — the motion is not substantively settled yet."
- Adopted: the adjudication header already states "PASS (full) = the gate verdict, not a motion settlement … the ADR status is explicitly EXPERIMENT REQUIRED; the design choice is a conservative provisional (c) pending the calibration anchor." The PASS is a *procedural gate status*, not a substantive outcome. Same class as A-3/18/19/20/06.


## Note for the operator

This closes the **retrieval sub-arc's second link** (06 hybrid → 07
graph). The design choice (a) vs (c) is **not resolvable by the debate** —
it is gated on the **calibration anchor** (corpus snapshot + query mix).
Cheapest path: (1) freeze the corpus + stratify the query log (Candidate 1),
(2) pre-register the full protocol *before* measuring (experimental-reviewer's
guard), (3) apply the decision rules. If the corpus is <80K tokens or the
query mix is >70% precise-lookup, the specialist gate is confirmed *a
priori* and the sub-arc's retrieval design is settled with no further
experiment. The sub-arc dependency (05→06→07→08) holds: **08
(autonomy-bounding)** will be fired next in the pre-registered order and,
per the 06 comparator-floor candidate, must report gain vs both the 06
principal and the dense-only floor.

## LFM3-1.7B second opinion (:8097, 2026-12-14)

- **verdict: PARTIAL** (finish=stop; independent family — LFM3 QAD-Q4 CPU lane, free-text mode per ops/research/second_opinion_lfm3.py)

> VERDICT: PARTIAL

Claims:
- Motion 07 pits GraphRAG (arXiv:2404.16130) against plain dense RAG for a single‑operator local KB and asks where the graph should sit relative to the 06 hybrid principal; cites run IDs `01a2606d-cfc3`/`01a2606d-cdd3`. The GraphRAG citation is listed as pre‑verified but its content cannot be checked here (unverifiable).  
- Reported metrics (wall time ≈34.3 min, 26 posts, 53 model calls, ~1.52M tokens) and seat discipline 22/22/0/0 are taken as given.  
- ADR‑0083 draw #20 = 0/0 with streak 20/20; G1–G5 details (round structure, convergence accounting, zero fabricated citations) are recorded.  
- Decision artifact presents two candidate designs: (a) graph‑by‑default and (c) specialist adoption gate, with the calibration anchor (corpus snapshot + stratified query log) as the decisive unmeasured variable.  
- The claim that “the graph surfaces connections the operator didn’t know to ask about” is labeled a SPECULATION; no usability data yet.

Dissent:
I reject treating “PASS (full, GATE)” as a substantive settlement. The adjudication explicitly states PASS is only a procedural gate verdict and that ADR status remains EXPERIMENT REQUIRED until the calibration anchor is measured; thus Bolt’s assertion that PASS implies resolution is incorrect.

Alternative:
The debate underweighted workspace/discovery value (usability/navigation) and routing‑heuristic accuracy, both still speculative or unmeasured, while the missing calibration anchor is the prerequisite to collapse the design choice between (a) and (c).

Overall:
The artifact meets all seat metrics and pre‑registered criteria but leaves the core design decision unresolved until calibration data are collected; therefore it yields a partial gate pass rather than full resolution of Motion 07. The “PASS (full, GATE)” label is procedural only, not a substantive outcome.
