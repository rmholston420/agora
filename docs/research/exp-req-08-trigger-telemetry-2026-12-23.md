# EXP REQ 08 — Leg 1 trigger: telemetry definition (scoping, 2026-12-23)

Status: **definition scoped, parameters NOT frozen.** Freezing requires
arm telemetry from ≥8-round runs on the frozen corpus (see §3).
Supersedes the proxy definitions in `exp-req-08-novelty-v2-v3-2026-12-23.md`
(v1 max-sim, v2 greedy qsim_drop, v3 expansion-sim — all retired).

## 1. Why the proxies failed (recap)

At K=10 × 4 rounds, "exhaustion" was a function of corpus size × K,
not a query property: v2 fired on 2/25 (qsim_drop term vacuous by
construction — greedy descending retrieval), v3 on 0/25 (expansion
keeps surfacing new sources). A threshold grounded in those proxies
would be an artifact of the proxy.

## 2. Trigger definition on harness telemetry

A run stops expanding when **cited-source saturation** holds over a
window, or a hard budget is hit — whichever first:

- **Effective source** = a distinct `sources.id` (domain as the
  human-readable key) that is *actually cited* by a post in the run,
  via `post_citations → passages → source_versions → sources`.
  Retrieved-but-uncited passages do not count.
- **Round** = the activation sequence within the run: activations of
  the run ordered by `started_at` (tie-break `created_at`, then `id`),
  numbered from 1. `activations.epoch` is the control epoch
  (bumped on pause/resume/finalize — `runtime/scheduler.py`), **not**
  a round counter, and must not be used as one.
- **new_source_rate(r)** = |distinct cited sources first cited in
  round r| / |distinct cited sources cited in round r|.
  Rounds with zero citations are excluded from the window (they are
  discourse rounds, not expansion evidence).
- **Saturation**: `new_source_rate(r) < θ` for `W` consecutive
  citation-bearing rounds, evaluated only after round ≥ 8
  (minimum horizon; the v3 horizon of 4 rounds was shown
  non-exhaustible).
- **Hard budget** (deterministic backstop, arm-independent):
  stop after `R_max` rounds or `T_max` model-call tokens, whichever
  first. Tokens per round via
  `model_calls → context_bundles.activation_id` (or
  `model_responses.logical_key → model_calls.logical_key`),
  summing `usage.prompt_tokens + usage.completion_tokens`.

Candidate starting values (to be replaced by frozen arm telemetry,
not adopted): `θ = 0.3` (the v2/v3 threshold, retained only as a
prior), `W = 2`, `R_max` and `T_max` from arm budget envelopes.
No value in this document is frozen.

## 3. What is needed to freeze (no schema change)

All inputs are existing columns — **zero migrations, zero
instrumentation changes**. The only new code is a read-only
extractor (alongside `ops/research/seat_telemetry.py`, which today
reports run-level token totals only, no per-round/cited-source
series):

1. Extractor: per run → per-round series of
   `{round, activations, citations, distinct_cited_sources,
   new_sources, new_source_rate, prompt_tokens, completion_tokens}`.
2. Run arms on the frozen corpus for ≥8 rounds under the real
   expansion policy of each arm (the policy the trigger will govern,
   not the offline v2/v3 simulators).
3. Freeze `θ, W, R_max, T_max` from the arm telemetry distribution
   (e.g. θ at a percentile of observed saturation onset, W as the
   smallest window separating saturating from non-saturating arms),
   recorded in an ADR amendment with the extractor output attached.
4. Only then Leg 2 (stale 154 / contradictory 15 / derivative 20
   identity-dedup / unanswerable 104, `exp-req-08-leg2-design-2026-12-23.md`).

## 4. Risks / open questions

- **Round granularity**: activation-rank rounds mix investigator and
  discourse activations. If arm telemetry shows saturation is driven
  by investigator activations only, restrict the round definition to
  activations whose posts produced citations — decide from data,
  before freezing.
- **Cold-start**: first citation-bearing rounds trivially have
  `new_source_rate = 1.0`; the round ≥ 8 floor exists for this.
- **Verification mode**: citations with failed quote verification
  still count as "cited" for saturation (they represent expansion
  effort); whether to count only `verification_mode` = verified is
  an open question for the freeze, to be decided from arm data.
