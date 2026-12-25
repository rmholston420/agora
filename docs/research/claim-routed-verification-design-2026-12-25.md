# Claim-routed verification — design doc (B7)

Date: 2026-12-25. Design only, no code. Adapts GCL-MAD
(arXiv:2612.41017) to Agora's claim layer. Gate: build only after the
EXP REQ 08 S/V probe shows verification is the binding constraint
(see `exp-req-08-selective-debate-sv-probe-2026-12-25.md` Part A).

## Problem

GAL appraisal verifies claims broadly; forum rounds re-expose full
transcripts, so input cost grows ~N² in agent count and appraisal
budget is spent on claims nobody disputes. GCL-MAD's contribution is
not the graph — it is *routing verification to localized conflicts*
instead of re-checking whole discussions.

## Design (claim-level, not field-level)

1. **Structured submissions:** each seat submits claims with
   `ClaimVersion` fields (text, support with source locators,
   assumptions, counterevidence) — the shape already in the GAL
   appraisal contract. No hidden reasoning required.
2. **Conflict detection:** a deterministic pass first (same claim
   fingerprint, different polarity/status; shared source with
   conflicting verdicts). An LLM conflict pass only where the
   deterministic pass is inconclusive. Conflict priority is an
   **ordinal** score (1–5), explicitly not a calibrated probability.
3. **Routing:** only conflicts above a priority threshold go to
   verification (source-entailment check against the evidence store,
   or a bounded experiment/test where applicable). Uncontested claims
   keep their initial appraisal.
4. **Bounded revision:** a verified conflict may trigger one
   evidence-linked revision of the affected claim only; revisions
   without a new evidence link are recorded as concessions, not
   corrections.
5. **Preserved dissent:** synthesis returns supported conclusions,
   unresolved conflicts, and conditional alternatives. Unverified
   conflicts are flagged `unresolved`, never silently resolved by vote.

## What this is not

- Not a knowledge graph with propagation/path inference (GCL-MAD
  itself does not do this; neither will Agora).
- Not a replacement for the appraisal gates (`appraised_unsupported`
  etc.) — routing decides *where* to spend verification, gates still
  decide what ships.
- Not validated for open-ended research by the source paper (its
  evidence is short, verifiable answers). Agora's EXP REQ 08 strata
  (stale/contradictory/derivative) are the local testbed.

## Acceptance (when built)

On the EXP REQ 08 Leg 2 corpus: at equal verification budget,
claim-routed verification ≥ whole-room appraisal on
contradiction-surfaced rate and destructive-revision rate, with
verification calls per query strictly lower. If it does not beat
whole-room appraisal on the frozen corpus, do not build it into the
forum path.
