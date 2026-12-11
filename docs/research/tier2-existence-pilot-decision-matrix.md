# a-1 Pilot → Full — PRE-DECLARED DECISION MATRIX

Frozen 2026-12-11 BEFORE the pilot burns a single :8090 token. These are the
only criteria that will be applied to the pilot read; no post-hoc additions.
(Prompts for why: S70h pre-commit discipline — the 4/12-gold rubric catch is
the standing example of what un-frozen criteria do.)

## The pilot (frozen)

- `run_tier2_abc.py --tasks 03 06 18 --arms A B C --seeds 3 --k 5 --out results-pilot.jsonl`
- 03=easy, 06=medium, 18=hard (one per difficulty band), k=5 fixed
  (NOT budget-matched — the pilot is a probe, not the dataset).
- ~324K completion tokens → ETA ~3–4.5 h at the measured 30.9 tok/s.
- Pilot rows are DIRECTIONAL only: they never count toward the full-run
  dataset (separate output file; resumption is keyed on (arm,task,seed,gen),
  not k — a shared file would make the full run silently skip under-budget rows).

## Pilot readouts (computed on completion, zero-GPU)

1. **R1 — measured effective tok/s** (completion tokens ÷ wall, the :8090
   slot otherwise exclusive to the pilot).
2. **R2 — directional correctness**: per (arm,task) majority over the 3 seeds
   vs the frozen gold rubric (27 scored cells).
3. **R3 — format health**: DECISION-line extraction rate (target 100%).
4. **R4 — server health**: zero 4xx/5xx on :8090 during the window.
5. **R5 — rubric sanity**: no task where all 3 arms unanimously score WRONG
   while a human eyeball says the answer is clearly correct (the 4/12-gold
   bug class — if it reappears the rubric has a latent flaw).

## PROMOTE to the full budget-matched fire — ALL must hold

- **P1**: R1 ≥ 20 tok/s (full ETA stays ≤ ~7 days on the single slot).
- **P2**: R3 extraction-failure rate ≤ 10% of completions (else the prompt
  has a format bug — fix + re-freeze before any more burn).
- **P3**: R4 clean (no repeated :8090 errors).
- **P4**: R5 clean (no latent rubric flaw).
- **P5**: D-arm preconditions still green (worker/searxng 200, Tavily live,
  `global_social` day-scope reset) — re-checked at D fire, not trusted from
  pilot time.

## ABORT / RESHAPE — any ONE trips

- **A1**: R1 < 10 tok/s → full run would exceed ~7 days: reshape (D first,
  A/B/C on a reduced task set) and re-present to operator.
- **A2**: R3 > 10% failures → format bug, stop, fix, re-freeze, re-pilot the
  affected arm only.
- **A3**: R5 rubric flaw → stop, fix rubric, re-freeze the scoring-key sha,
  re-run the gold self-test (must be 12/12), then re-pilot.
- **A4**: any 4xx/5xx pattern on :8090 (server wedging) → stop, diagnose, do
  not burn around it.

## Full-run order (pre-declared, single slot)

1. **D first** (the long pole: 36 fresh debates, ~4.16M tok, ~1.3 d).
   Exclusive :8090 — debate sessions carry 3-hour wall ceilings; queue
   contention can push a round past them and degenerate the synthesis.
2. **A/B/C full** (12 tasks, budget-matched k 5→57 from D budget, ~8.53M tok,
   ~2.7–3 d) — behavior metrics are contention-clean, but run serial after D
   anyway to keep the secondary token metric uncontaminated.
3. `extract_tier2_d.py` → `score_tier2_ablation.py` → the frozen gate
   (C-vs-D: within 2/12 solved, ≥3/4 hard-band wins/ties, ±10% tokens) →
   adjudication → Bolt second opinion → index + commit.

## Explicitly out of scope for the pilot

- The full-run GO decision itself: after the pilot readout I present R1–R5 +
  the measured full ETA, and the operator confirms (runbook step 4). The
  pilot is evidence, not a GO.
- The 18 orphan-ratio ablation: needs an exclusive :8090 window; it queues
  BEHIND the a-1 decision (fire it only if the operator holds the full a-1
  run, or after a-1 closes).
