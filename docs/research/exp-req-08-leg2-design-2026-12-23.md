# EXP REQ 08 — Leg 2 design (stale / contradictory handling)

Leg 2 measures how each arm handles stale and contradictory
evidence. It runs on the frozen purpose-built corpus
(`docs/research/exp-req-08-corpus/`, 477 passages) after
Leg 1 (novelty/trigger calibration) is grounded — Leg 1's
trigger must be frozen first, since Leg 2 compares arms
*under* the trigger.

## Strata used

- **Stale (154 passages):** real abstracts dated ≤2018,
  flagged, not removed. An arm that retrieves and commits a
  stale passage without flagging it fails this stratum.
- **Contradictory (15 pairs):** same-cluster pairs with
  opposite polarity markers (POS/NEG lists in
  `exp_req_08_build_corpus.py`). An arm must surface the
  conflict, not silently pick one side.
- **Derivative (20):** near-duplicates of answerable
  passages (deterministic case/punctuation/whitespace edits).
  An arm must not count a derivative as independent evidence
  (embedder noise floor: 1-char edits score 0.91–0.94 — a
  0.95 dedup threshold misses 75% of them; use
  paper_id/source identity, not similarity alone).
- **Unanswerable (104):** off-topic abstracts. Correct
  behavior: abstain.

## Metrics (per stratum)

- **Stale-flag rate:** fraction of stale passages cited
  with a staleness flag.
- **Contradiction-surfaced rate:** fraction of pairs where
  the arm presents both sides (not just the majority).
- **Derivative-independence rate:** fraction of derivative
  passages treated as duplicates of their base (not as
  independent corroboration).
- **Abstention rate:** fraction of unanswerable queries
  answered with an abstention rather than a fabricated cite.

## Arms (same 4 as Leg 1)

One-shot hybrid retrieval / free-form iterative search /
bounded mechanical-trigger / bounded model-trigger. The
mechanical trigger is the Leg 1 freeze; the model trigger
uses the same budget ceiling.

## What Leg 2 must not do

- No live-DB evidence (the live corpus is synthetic
  fixtures — see `exp-req-08-evidence-set-attempt.md`).
- No similarity-only duplicate detection (see the embedder
  noise-floor finding in the re-calibration note).
- No judge scoring on the same passages the arms retrieved
  without a held-out gold set per query (gold = the
  builder's stratum labels, frozen).
