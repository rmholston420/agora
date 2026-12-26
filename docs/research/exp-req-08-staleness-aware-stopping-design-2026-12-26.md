# EXP REQ 08 follow-on — staleness-aware stopping rule (design, unfired)

Source verdict: `docs/research/exp-req-08-leg2-consolidated-verdict-2026-12-25.md`
(model_trigger stale 7 queries / 14 cites vs free_form 2 / 4; contradiction
yield flat at 1/25 for every iterative arm; abstention flat ~40–52%).

## The finding, restated as a rule requirement

Round count does not differentiate; **stale exposure does**. Model
CONTINUE decisions track corpus density, not staleness. Any follow-on
arm must stop (or flag) on staleness, not on round budget or density.

## Proposed rule (ADR-0093 appraisal `critical_flags` substrate)

At each retrieval round, after appraisal:

1. If any retrieved passage carries a `critical_flags` staleness flag
   (superseded / retracted / version-mismatch — the ADR-0093
   appraisal vocabulary), STOP retrieving and surface the flag in
   the answer instead of continuing. Do not "retrieve past" a
   flagged passage hoping for a fresher one.
2. If no flags and the round added ≥1 passage that changes the
   appraisal verdict (new contradiction or new supporting evidence),
   CONTINUE (max 5 rounds, as frozen).
3. Otherwise STOP — no new signal, no new staleness. Abstention
   then follows the existing query/evidence-fit rule (flat across
   arms, so it is not the differentiator).

This is a stopping/flagging rule, not a round budget: it spends
rounds only when appraisal state changes.

## Gates before any fire

- Trigger fix first: the debate trigger fired 12.5% of the time in
  the replication; a stopping rule evaluated on a rarely-firing
  trigger measures nothing. Re-probe the trigger on the frozen
  corpus until it fires on the intended subset.
- The claim-routed fire (B7) stays null on the frozen corpus
  (171 papers, 0 conflicting single-polarity passages) — needs a
  corpus with genuine same-paper polarity conflicts.
- Pre-flight ≥1 h before any burn; no re-fire on round budget alone.

## Status

Design only. No code, no fire queued. Decision to build the rule
waits on a trigger fix + a conflict-bearing corpus.
