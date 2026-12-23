# EXP REQ 08 — "fully specified" audit (2026-12-22)

Verdict: **claim overstated, same class as 04/14.** The
experiment's shape is specified in the adjudication; the
implementations and harness do not exist. Budget for a build,
not just a burn.

## Row

Appendix A row 08 (motion 08, D3): verdict "bounded adaptive
controller (c), provisional"; experiment required: "4-arm /
7-stratum compute-matched comparison". The triage claimed it
"fully specified" with a 2–3 day ETA.

## What is specified (adjudication, 2026-12-10)

- **4 arms:** one-shot hybrid retrieval / free-form iterative
  search / bounded mechanical-trigger / bounded model-trigger.
- **7 strata:** unanswerable / stale sources / contradictory
  reports / repeated derivative pages / + the query mix
  (28 cells = 4 × 7).
- **7 judge metrics:** verified answer quality per unit
  compute, unnecessary searches, missed counterevidence,
  source independence, abstention quality, budget compliance,
  + the falsification criterion. Predeclared falsification
  conditions.
- **Calibration prerequisite (cheapest first step, ~2–3h):**
  ground trigger parameters (novelty threshold 0.92,
  effective-source <2, N=3) in actual 06 corpus statistics —
  pairwise embedding-similarity distribution, source-
  independence landscape, 20–30 query novelty-exhaustion pilot.
  Without it, results may be artifacts of poorly-chosen
  thresholds. Does not change the ADR.
- **Frozen evidence** for the controlled trial; live-web
  freshness evaluated separately.

## What does not exist

1. **No controller implementations.** Arms 3 (bounded
   mechanical-trigger) and 4 (bounded model-trigger) are
   designs, not code — no retrieval-controller harness exists
   anywhere in `ops/` or `backend/src/`.
2. **No harness, no frozen evidence set, no judge prompts**
   for the 7 metrics. All are transcript prose.
3. **No calibration prerequisite artifacts.** The 06 corpus
   statistics (embedding-similarity distribution, source-
   independence landscape) have not been measured; the
   20–30 query novelty-exhaustion pilot does not exist.
4. **Stratum definitions are one-line labels.** "Contradictory
   reports", "repeated derivative pages" etc. need operational
   construction rules (how a frozen evidence set is built to
   instantiate each stratum).

## ETA (corrected)

Calibration prerequisite ~2–3h (zero-GPU, :8095 embedder lane).
Build (controller arms + frozen evidence set + judge prompts):
~2 days. Burn: 28 cells on :8090 ≈ 1 day. Total ~3–4 days,
not 2–3. The calibration prerequisite is the cheapest first
step and should be done before any build commitment, since it
can invalidate the trigger parameters the arms depend on.
