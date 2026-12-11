# a-1 Tier-2-existence — GPU cost writeup & protocol-consistency note

Date: 2026-12-11 · Status: PRE-FIRE cost analysis (zero-GPU)
Author: Charles · Lane: research (a-1 flagship)

## TL;DR

The a-1 protocol is **self-consistent under its own text**, but the §6 wall-clock
estimate ("15–25 h") is **stale** — it predates two design decisions that were
made *after* §6 was written:

1. **Arm D = FRESH re-run** (not reuse of the 12 frozen debates). §6 assumed
   12 D debates; a fresh D is **36** (12 tasks × 3 seeds).
2. **Budget-match B/C → D** (§4). §6 assumed natural k=5; budget-matching B/C to
   D's measured per-task cost sizes k up to **~5–57 per task** (D budget ÷ a
   natural single sample), so B and C each land within ±10% of D's per-task tokens.

Under the measured D budget (frozen `d_budget_reference.json`, avg **115.5 K**
completion tokens/task, range 16 K–170 K) and the measured decode rate from the
completed debate-21 run (**30.9 tok/s** completion, 93,701 completion tokens /
3,036 s wall), the **full protocol is ~4–5 days of exclusive :8090** (not the
15–25 h §6 estimated). The two arms:

- **Arm D** (36 fresh debates): ~4.16 M completion tokens at the debate
  effective rate (30.9 tok/s) ≈ **1.3 days** (~30 h).
- **Arms A/B/C** (budget-matched k, 8.53 M completion tokens): ~**2.7–3 days**
  at a pure-decode ~35 tok/s (single completions, less prefill dilution than a
  40-call debate).

They share the single :8090 slot, so they **serialize**: total ≈ **4.2–5 days**.
This is a *material* change to the §6 estimate (15–25 h) and is surfaced to the
operator before fire. The A/B/C budget-matching is what dominates — it inflates
A/B/C to ~91 debate-equivalents of completion tokens, far more than the 36 D
debates.

## Measured per-arm cost (from frozen D budget)

| Arm | Runs (12 tasks × 3 seeds) | Tokens/run (target) | Subtotal |
|-----|---------------------------|---------------------|----------|
| A (single-pass) | 36 | natural (~5–15 K, NOT budget-matched) | ~0.3–0.5 M |
| B (k parallel + majority) | 36 task-seeds, k sized to budget | ~115.5 K | ~4.2 M |
| C (B + 1 critique) | 36 task-seeds, k sized to budget | ~115.5 K | ~4.2 M |
| D (fresh 3-round debate × 3 seeds) | 36 debates | ~115.5 K | ~4.2 M |
| **Total** | | | **~13 M completion tokens** |

Per-task k (budget-matched, from `run_tier2_abc.py --show-plan`): **5 → 57**
(the low-D tasks need few samples to hit the budget; the high-D tasks need many).

## Why §6 said 15–25 h (and why it's wrong now)

- §6 assumed **12** D debates (reuse of frozen) → actually **36** (fresh re-run).
- §6 assumed **natural k=5** for B/C → budget-match sizes k to ~16 avg, so B/C
  each burn ~D's budget, not 5/115.5 of it.

Both are correct *consequences* of the pre-committed design, not new scope. The
design was pre-committed in the protocol (D fresh re-run, §4 budget-match, §5 3
seeds/arm); only the §6 number was written earlier and never refreshed.

## Validity (why we keep the full protocol — pre-committed criteria)

- **D must be fresh** for the gold comparison to be non-vacuous: D is correct only
  if a *fresh* debate reproduces the frozen gold. Reusing the frozen debates would
  be circular (D "correct" by construction).
- **3 seeds/arm** guards against single-draw luck in the primary metric
  (decision-correctness). The gate's "task solved" = majority of ≥2/3 seeds.
- **Budget-match B/C** is the whole point: it tests whether giving single-agent
  arms D's full budget closes the gap, isolating the *cost* of the debate structure
  from a raw token-count confound.

Single-variable discipline + pre-committed verdict criteria (S70h) forbid silently
re-scoping any of these. Reducing scope is a *policy decision* for the operator,
not a default.

## Options at fire

| Option | Scope | Est. exclusive :8090 | Trade-off |
|--------|-------|----------------------|-----------|
| **A — Full (as written, RECOMMENDED)** | 3 seeds all arms; 36 fresh D debates; B/C budget-matched | **~2.5–3.3 d** | Maximally valid; matches pre-committed protocol exactly; primary gate has full seed power |
| **B — D×3, A/B/C×1 seed** | D keeps 3 seeds (needed for its majority); A/B/C drop to 1 seed | **~1.6–2.2 d** | Saves ~1 d on A/B/C; loses A/B/C seed-variance secondary metric + their "majority of seeds" (falls back to per-task binary); D unaffected (still valid) |
| **C — Pilot-only first** | Run 3 pilot tasks (easy/med/hard) × all arms × 3 seeds, measure real tok/s + correctness, then re-estimate full cost and re-confirm fire | **~8–14 h** | Derisks the multi-day burn: get a real rate + a first correctness read before committing 2.5–3.3 d; recommended as the *opening* of either A or B |

**Recommendation:** **Option C (pilot) → then Option A (full)**. The pilot is
inexpensive, lane-safe to run, and converts the estimate from a projection into a
measured rate + a first signal. If the pilot's real tok/s or correctness read
shifts the picture, the operator re-confirms the full fire with better data. The
runner is already phase-aware (`--pilot` = 3 tasks) and resumable.

## Fire prerequisites (still to run before any GPU)

1. 12-point pre-flight (≥1 h GPU rule) — all green.
2. Pilot draw (Option C) OR operator GO on full (Option A).
3. Exclusive :8090 during the burn (debates + completions are single-slot).
