# EXP REQ 08 — novelty definition v2/v3 (2026-12-23)

Scripts: `ops/research/exp_req_08_novelty_v2.py`,
`ops/research/exp_req_08_novelty_v3.py` (both reuse the cached
`embeddings.npz` from the Leg 1/3 re-calibration).

## v2 — greedy top-K (degenerate proxy)

Exhaustion = qsim_drop ≤ 0 AND new_source_rate < 0.3.
Result: exhausted by round 4 for **2/25**; qsim_drop ≤ 0 for
**100%** of rounds 2+ (greedy descending retrieval guarantees
new hits are worse than the seen best); new_source_rate mean
0.614. The qsim_drop term is vacuous by construction.

## v3 — query-expansion rounds (harness-like)

Query vector expanded by 0.5 × mean(top-3 seen passages) each
round; retrieve K=10 excluding seen.
Result: exhausted by round 4 for **0/25**; rounds 2+ mean new-hit
sim 0.635; new_source_rate mean 0.573 (only 5% of rounds < 0.3).
225 distinct venues, 6 empty. Expansion keeps surfacing new
sources — the corpus (457 pool passages, 40 retrieved over 4
rounds) is not exhaustible at this horizon.

## Finding

"Exhaustion" at K=10 × 4 rounds is a function of corpus size ×
K, not a query property, and neither passage–passage max-sim
(v1, fires on topical density) nor greedy qsim_drop (v2, vacuous)
measures information gain. A trigger parameter grounded in
these proxies would be an artifact of the proxy.

## Required before freezing

1. Define the trigger in harness terms: rounds/tokens budget
   (deterministic) or source-diversity saturation measured over
   a longer horizon (≥8 rounds) with the real expansion policy
   of each arm — not an embedding proxy.
2. Effective-source definition: count distinct venues (or
   distinct paper_ids) actually cited, not retrieved.
3. Re-measure with the harness arms themselves on the frozen
   corpus; freeze parameters from arm telemetry, not proxies.

The 0.92 constant and all proxy-derived thresholds are
retired. See `exp-req-08-recalibration-2026-12-22.md` for the
Leg 1/3 evidence.
