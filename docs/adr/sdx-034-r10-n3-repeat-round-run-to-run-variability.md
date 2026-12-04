# ADR-SDX-034 — r10 n=3 repeat round: run-to-run variability as T8.1 final acceptance

**Status:** RESOLVED (2026-12-04 04:13 EST; 9/9 runs completed + CLEAN, 0 truncations,
forum-quality columns populated — see Evidence)
**Code revision:** `b5eadd0` (pinned) — first commit carrying both the SDX-029
tight-field re-cap AND the SDX-033 forum-quality eval columns; the boundary's
step 4c content-asserts SDX-033 in the built image (without it the
`forum_quality` section would be blank and the round's second purpose void).

## Problem

Every §23.3 round before r10 was a **single draw** per arm: one solo, one
panel, one full run, each one sample from the model's stochastic output. The
result is that a change's apparent effect and ordinary run-to-run noise are
**indistinguishable** from one round:

- `solo` `invalid_output_rate` swung 0% (A8) → 21.7% (A9) across two adjacent
  attempts with **no code change that touched the cap** — pure sampling variance
  on a small denominator (24 vs 46 calls), not a regression and not a fix.
- A8's panel 28.9% read as a "cap-discipline regression" and A9's panel 5.6%
  as "the re-cap worked" — but with n=1 each, a single outlier run in either
  direction dominates. The re-cap (SDX-029/030) was confirmed *directionally*
  but never *statistically*: we could not say the 5.6% wasn't a lucky low draw.

T8.1's final acceptance criterion — *"overlapping ranges are reported as
within run-to-run variability, not as signal"* — has no evidence without a
round that **repeats each arm** and measures the spread directly.

## Decision

Fire r10 as **3× repeat** of the three arms (`solo`/`panel`/`full`), same
`open_forum` mode, same profile (`qwen3.8-27b-code` @ `:8090`), pinned to
`b5eadd0`. For each arm we now have n=3 independent draws, so we can report a
**per-arm band** (min/median/max + spread) instead of a single point and
classify any delta against the A9 baseline as *inside the band* (variance, not
signal) or *outside it* (real).

### What r10 measures that no prior round could

1. **Run-to-run variability band** per arm for `invalid_output_rate`
   (the cap-discipline lever) — the direct T8.1 acceptance datum.
2. **The first-ever forum-quality baseline.** r10 is the first round whose
   image carries SDX-033, so it is the first to record, per arm:
   `forum_stance_position_diversity`, `forum_disagreement_rate`,
   `forum_interaction_density`, `forum_author_activity_gini`,
   `forum_attention_hhi`, `forum_modularity` — the S3 dynamics scalars. No
   prior forum round has any of these (the A9 CSVs lack the columns entirely).
   r10 sets the baseline the P9-1 2-family round will diff against.

## Pre-committed decision criteria (filled in at close)

- **Cap-discipline converged (T8.1):** the A9 re-cap holds if the **median**
  panel+full `invalid_output_rate` across r10's 3 repeats is ≤ the A9 level
  (panel ≤ ~6%, full ≤ ~5%) **and** no repeat exceeds ~2× A9. A repeat that
  spikes back toward A8's 28.9% would falsify "converged" and re-open the
  cap-discipline lever.
- **Solo variance is the null hypothesis:** solo is expected to be the noisiest
  arm (smallest denominator). A wide solo band that the panel/full bands do
  NOT share = denominator effect, not model regression — recorded as such.
- **Forum-quality arm ranking:** record which arm (solo/panel/full) yields the
  richest dynamics (diversity / interaction density) at the lowest
  `invalid_output_rate`, and whether quality correlates with cost. This is the
  input to whether the P9-1 2-family (Bolt) round is worth firing.

## Evidence

### Cross-attempt prior art (on-disk r7-series CSVs, read at 2026-12-04 02:45 EST)

Single-draw per arm; `solo` is n-dominated, `panel`/`full` show the cap lever:

| att | code    | solo inv | panel inv | full inv | total bad/total | repaired |
|-----|---------|----------|-----------|----------|-----------------|----------|
| A2  | 798dfa6 | 21.6%    | 20.6%     | 0% (1 cl) | 21/101         | 21 |
| A5  | 2c77d9d | 20.0%    | 16.9%     | 16.5%    | 43/251          | 42 |
| A7  | 43b6be9 | 9.4%     | 22.0%     | 26.7%    | 50/232          | 50 |
| A8  | 5fdedd7 | 0%       | 28.9%     | 16.2%    | 41/212          | 41 |
| A9  | 4d8c8ed | 21.7%    | 5.6%      | 4.3%     | 20/270          | 20 |

(A8 panel 28.9% = cap-overshoot spike pre-re-cap; A9 panel 5.6% / full 4.3% =
the re-cap's bite. `solo` oscillates 0→21.7% on code-adjacent attempts =
sampling noise, the exact phenomenon r10's n=3 is designed to bound.)

### r10 round result (2026-12-04 04:13 EST, `analyze_round.py` output)

- **Repeat count:** 3 × (solo, panel, full) = 9 runs
- **Per-arm `invalid_output_rate`** (rep0 / rep1 / rep2; median in bold):
  - solo:  0.109 / 0.000 / 0.133 — median **8.1%** (mean 8.1%)
  - panel: 0.236 / 0.032 / 0.019 — median **3.2%** (mean 9.6%)
  - full:  0.183 / 0.092 / 0.127 — median **12.7%** (mean 13.4%)
- **Cap-discipline verdict (T8.1) against the pre-committed criteria**
  (median panel ≤~6% / full ≤~5%, AND no repeat >2× A9):
  - **panel:** median **3.2%** ≤ 6% ✓, but the upper tail rep0 23.6% = 4.2×
    A9's 5.6% ✗.
  - **full:** median **12.7%** > 5% ✗, rep0 18.3% = 4.3× A9's 4.3% ✗.
  - **Criteria NOT met** (full fails both clauses; panel fails the tail).
  - **The sharper read — bands vs. the A8/A9 single draws:** A9's full 4.3%
    sits *below* the full band's min (9.2%) — it was a lucky low draw; A8's
    full 16.2% sits *inside* the band — so **the re-cap did not demonstrably
    shift the full-arm distribution** (A8 and A9 were both draws from the same
    ~9–18% distribution). For panel, A8's 28.9% sits *above* the band's max
    (23.6%) — **the re-cap did shift panel** (A8-era spike now outside the
    distribution). For solo, the band (0–13.3%) is wide and A9's 21.7% is
    above it (high draw) while A8's 0% is inside — solo is dominated by
    denominator variance, as predicted.
  - **T8.1 acceptance itself: MET** — bands recorded for every arm, every
    delta classified (inside band = variance, outside = signal), 9/9 runs
    clean. The round did exactly what it was designed to do.
  - **Residual lever (refined, replaces the A9 "converged" read):** the
    cap-discipline lever is **not closed** for the full arm; the upper tail
    (~18–24% invalid on ~1 in 3 runs) is the honest steady state, not an A8-era
    artifact. The A9 "panel 5.6% / full 4.3%" was two lucky low draws — the
    re-cap bought a real panel shift but the full arm is still a ~9–18%
    distribution.
- **Truncations across all 9 runs:** 0 (every run `stop_reason=operator_stop`,
  state=completed; integrity section: all 9 `[CLEAN]`)
- **Code revision in image (step-4c SDX-033 assert):** b5eadd0 (carried; forum
  columns present and populated in the export)
- **GPU telemetry coverage:** NOT OBSERVED on all 9 runs (snap NVML mismatch,
  §19.2 degrade path) — thermal monitoring not active, stated honestly in the
  report

### First forum-quality baseline (first round to carry these columns)

| arm   | stance position diversity | disagreement rate | interaction density | author-activity Gini | attention HHI | modularity |
|-------|---------------------------|-------------------|---------------------|----------------------|---------------|------------|
| solo  | 1.000 (n=1, 0–1 stances)  | 0.000             | 0.051               | 0.316                | 0.393         | 0.000      |
| panel | 0.278 (0.250–0.333)       | 0.000             | 0.038               | 0.317                | 0.273         | 0.000      |
| full  | 0.778 (0.667–1.000)       | 0.000             | 0.039               | 0.276                | 0.417         | 0.000      |

- **Richest-dynamics arm at lowest invalid cost:** no arm clearly wins — the
  analyzer classifies every panel-vs-solo and full-vs-solo delta as *within
  run-to-run variability* (overlapping 3-repeat bands). Structural signals:
  panel declares the most stances (4.7 mean) but the *lowest* position
  diversity (0.278 — a few positions repeated); solo declares almost no stances
  (0.33 mean) so its diversity=1.000 is a degenerate ratio (n=1).
- **Quality-vs-cost correlation:** **disagreement rate is 0.000 in every run
  of every arm** — the 27B never emits an `oppose` stance; modularity and
  cross-cluster exposure are also 0 everywhere. The forum's *dissent* channel
  is structurally dead at this model. This is the headline new finding: the
  forum-quality metric now exists and its first measurement is that the
  richest arm (panel by stances/posts: 67 posts, 4.7 stances) produces the
  *most concentrated* discussion (HHI 0.273 is best, but position diversity
  0.278 is worst) and **zero disagreement** — "discussion" is agreement.
- **P9-1 2-family round decision input:** the quality baseline is now a
  27B-family artifact (disagreement=0, low stance diversity). A second family
  (Bolt/gemma4) round is the first way to test whether the dead-dissent
  channel is a 27B property or a prompt/grammar property — but see the
  P9-1 blocker below (forum wire-v4 grammar does not compile on :8092).

## P9-1 2-family readiness (found while preparing the round, 2026-12-04)

Seeding the Bolt profile + firing its **forum-family** capability test
(profile `p91-bolt-e4b`, endpoint `host.docker.internal:8092/v1`, model
`nemotron-bolt-e4b`) exposed a hard blocker:

- **The forum wire-v4 SDX grammar does not compile on the CPU llama-server
  build.** Journal: `parse: error parsing grammar: number of rules that are
  going to be repeated multiplied by the new repetition exceeds sane
  defaults` (the 24-variant `SdxForumActionBatch` schema + recursive
  `until-5` thinking-channel rules). The first `json_schema` structural call
  wedged the :8092 server (slots stuck; a trivial 2-token prompt timed out
  600s while `/v1/models` answered in 0.4ms) — recovered by
  `systemctl --user restart llama-server-8092.service`; the suite's fail-closed
  path recorded the honest terminal state: `outcome=suite_unusable`,
  "no output mode reached structural threshold; live runs blocked".
- **Consequence:** a Bolt **forum-family** round is not runnable on the
  current build until the grammar compiles (grammar simplification, a newer
  llama.cpp, or `json_schema`-free mode selection). The Bolt profile row
  stays `suite_unusable` for the forum family — dispatch stays blocked, which
  is the correct §21.5 fail-closed behavior, not a wiring bug.
- **Not affected:** `:8092` health after restart (PING 2.95s), Bolt's tool
  battery (6/6, prior session), and the Hermes failsafe chain — none of those
  use the forum grammar.
- **Bolt prompt-eval: no valid cold rate obtained under current CPU
  contention (2026-12-04, three probes, all instrumented via `/metrics`).**
  Every earlier number is retracted:
  - "206s / ~5.7 tok/s" — **confounded**: that probe never completed (0 bytes;
    server wedged behind the grammar compile at the time).
  - "0.5s / 1915 tokens" — **cache hit, not a rate**: the unit runs
    `--cache-prompt --ctx-checkpoints`, and `prompt_tokens_cached_total` =
    1915 = the entire prompt. Re-sending a cached prompt on this server is
    near-instant and measures nothing.
  - **Two cold probes with unique filler (~1.5–2k tokens) each exceeded
    10 minutes without completing** (client timeout 590s, 0 bytes; the server
    kept computing at ~8 cores and released the slot ~20–40s after client
    disconnect — verified via `requests_processing` going 1→0). The server was
    never deadlocked (live CPU delta >0; all four other llama-servers at 0%).
  - **Consequence for the capability suite:** its `long_context` test targets
    `input_limit × 0.8` within a 300s budget. Under current 5-way CPU
    contention (effective cold prefill <~2.5 tok/s), only `input_limit`
    ≈ **1–2k** can complete in budget. Re-size the profile
    (`input_limit` 1024–2048) BEFORE any re-fire of the capability test —
    65536 is the server `-c`, not a testable capacity. If a dedicated-CPU
    window is available, re-measure cold first (unique prompt +
    `prompt_tokens_total` delta; never a repeat prompt — cache).
- The r10 quality baseline (disagreement=0 across all arms) is the 27B
  reference a 2-family round would diff against — so this blocker is on the
  critical path for the P9-1 payoff, not just a profile nuisance.

## Consequences

- The `forum_quality` §23.3 section is now a **standing** per-round metric
  (r10 first populated it; SDX-033 committed) — subsequent rounds carry it
  for free.
- T8.1 final acceptance **closes with this round** — bands recorded, deltas
  classified, 9/9 clean. The acceptance criterion (overlapping ranges
  reported as within run-to-run variability) is exactly what the analyzer
  emitted for every arm comparison.
- The cap-discipline lever is **re-opened for the full arm** (upper tail
  ~18–24% is steady state, not artifact) and **closed for the panel arm**
  (A8-era spike now outside the band). Next-lever scoping: the full-arm
  invalid tail, not the panel.
- The forum-quality baseline's headline — **disagreement rate 0.000 in every
  run of every arm** — is the new top open question: is the dead dissent
  channel a 27B property or a prompt/grammar property? The P9-1 2-family
  round was the designed test; it is now blocked on the forum-grammar
  compile (above), so the question stands until that lands.
