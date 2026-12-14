# Motion 08 — Bounded adaptive retrieval versus unrestricted search autonomy (charter)

**Date:** 2026-12-14
**Dossier:** D3 (agora-20-local-ai-debate-topics.md, topic 08)
**Roles/protocol:** D3 — defender / challenger / evidence-auditor / synthesizer
  (+ experimental-designer where the dossier specifies), 6-rule evidence
  discipline, adjudication artifact per dossier §4.
**Fire order:** Class-B batch (GPU-window dependent); 08 is the sixth-listed of
  the batch 04 → 13 → 14 → 10 → 08 → 02 → 03 → 07.

## Motion (verbatim)

> Agentic retrieval should operate under explicit stopping, coverage, provenance,
> and freshness policies instead of allowing an agent to search until it feels
> satisfied.

## Affirmative case
- Make evidence sufficiency and resource use externally inspectable.
- Prevent repeated queries from masquerading as deeper research.
- Require source diversity, counterevidence, and explicit abstention when the
  corpus cannot answer.

## Opposition case
- Fixed stopping criteria may terminate difficult discovery just before a
  decisive source appears.
- Coverage estimators and confidence thresholds are themselves fallible.
- Unexpected findings may justify expanding the search far beyond the original
  plan.

## Evidence and uncertainty
Context-engineering guidance supports just-in-time retrieval and high-signal
context; the RAG literature survey identifies triggering, query rewriting,
post-processing, and knowledge conflicts as important parts of the pipeline.
These motivate the problem but do not validate the proposed stopping policy.
[web:42][web:5] — retrieve primary sources via the in-room search; never
paraphrase the dossier.

## Agora experiment (scope boundary)
Compare one-shot hybrid retrieval, free-form iterative search, and bounded
adaptive search. Add unanswerable questions, stale sources, contradictory
reports, and repeated derivative pages. Freeze available evidence for the
controlled trial; separately evaluate live-web freshness. **This is a policy
debate about the *retrieval stopping controller* — NOT "should Agora use RAG"
as a product decision.** The debate must stay within the stopping-policy
variable (when to continue / stop / escalate / abstain) and must hold the
candidate corpus and budget constant across arms so a win is attributable to
the stopping policy, not to extra compute.

## Judge on
- verified answer quality per unit compute
- unnecessary searches
- missed counterevidence
- source independence
- abstention quality
- budget compliance

## Decision artifact
A retrieval controller with logged reasons for continuing, stopping,
escalating, or returning an unresolved finding — stated as a falsifiable
policy (which coverage/provenance/freshness signals trigger each transition,
and at what threshold) rather than a vague "bounded" label.
