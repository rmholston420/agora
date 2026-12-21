# a-1 tier-2 existence ablation — PILOT READOUT (2026-12-15)

Pilot = tasks 03 (easy), 06 (medium), 18 (hard); arms A (single-shot), B (3-round
debate k=5), C (k=5 + post-debate critique); 3 seeds each; natural k=5 (NOT
budget-matched). 126 completions / 27 runs (A: 1 row/run, B: 7 rows/run,
C: 2 rows/run = final + critique). All rows post-date the head-salt fix
(`867fc2d`) — prefix-cache validity clean.

## Score (scorer output, 2026-12-15 ~20:55 EST)

| Arm | Decision-correct | easy / med / hard | cost/correct (tok) |
|-----|------------------|-------------------|--------------------|
| A   | 0.333            | 1.0 / 0.0 / 0.0   | 2,839              |
| B   | 0.333            | 1.0 / 0.0 / 0.0   | 13,614             |
| C   | 0.333            | 1.0 / 0.0 / 0.0   | 18,015             |

- C critique: 9 critiques → 2 changed, **0 improved, 0 regressed**, 7 unchanged.
- Seed variance: 0.4714 identical across arms (seeds agree per task: all-correct on
  03, all-wrong on 06 and 18).
- D arm: not yet run (0/36). Non-inferiority gate (C vs D) cannot evaluate.

## Directional signal

1. **No correctness gain from debate at k=5.** B and C score exactly A (1/3 tasks).
   The tasks were chosen because the a-1 single agent FAILED medium+hard — the
   hypothesis was that multi-round deliberation rescues some of them. At k=5 it
   rescues none.
2. **Cost is 4.8× (B) and 6.3× (C)** of single-shot for zero correctness gain.
3. **Critique is neutral** (2/9 changed, 0 net flips) — the post-debate
   critic does not move decisions at this budget.
4. **Model-floor suspicion:** the model fails medium+hard on the FIRST answer
   (arm A) and debate does not repair it — the failure class may be model
   competence (mid-string JSON break class seen in r10/r15) rather than
   deliberation depth. If so, no k rescues it.

## What the pilot does NOT establish

- k=5 is the natural per-task draw for EASY tasks only (budget reference k 5–57).
  On hard tasks the full fire uses budget-matched k (up to 57) — B/C get far more
  deliberation. The pilot is a k=5 directional probe, not the budget-matched
  experiment.
- n=3 tasks × 3 seeds. Per-arm gate ceilings need ≥3 draws (r15 lesson).
- D arm (4-seat debate, the actual tier-2 existence target) has 0 runs — the
  non-inferiority gate (C vs D) is unevaluable until `run_tier2_d.py` completes
  (36 debates, ~1.3 d serial on :8090).

## Decision point (operator)

Full fire = A/B/C budget-matched (12 tasks × 3 seeds, 8.53M completion tok,
~2.7–3 d) + D arm (36 debates, 4.16M tok, ~1.3 d) = **~4–5 days exclusive on
:8090**. The pilot's directional signal leans AGAINST the hypothesis
(debate adds cost, not correctness, at k=5). Options:
- (a) Fire full as designed — the budget-matched k on hard tasks is the
  untested variable; the pilot cannot settle the question.
- (b) Fire A+B only (drop C, critique shown neutral) — saves ~21% of A/B/C time.
- (c) Fire a 2-task × k-budget-matched mid-probe (06+18, B at k_ref) first —
  ~4–6 h, answers "does budget-matched k change the k=5 picture?" before the
  multi-day commitment.
- (d) Kill tier-2-existence; record the negative pilot + model-floor evidence;
  move to the next experiment.

## Infrastructure note (same window)

The pilot's first launch (17:35) was interrupted at ~18:00 when the packaged
stack (postgres+api) crashed (host-sleep pattern, no OOM). Stack recovered
20:30–20:34 (postgres→api→searxng re-attach), 12-pt pre-flight GREEN, pilot
resumed 20:35, completed 21:08 (32 min wall; 39 new records in the resume
launch). No data loss; all 126 rows valid, no duplicate cells.

> **CLOSED 2026-12-21 (option (d) — kill tier-2).** mu_d re-baseline and mid-probe (c) reproduced the band profile; D-arm hold cancelled. See `docs/research/a-1-closeout-2026-12-21.md`.
