# a-1 Tier-2-existence — FIRE RUNBOOK

Status: READY (held for operator GO as of 2026-12-11). Pre-flight all-green,
machinery verified + pushed. :8090 stays FREE for the operator until GO.

## What a-1 measures (1 line)

Does the 4-seat evidence-governed **debate** (Arm D) beat **budget-matched
single-agent** arms (A single-pass, B k-parallel + majority, C B + critique) on
12 frozen Tier-2 existence tasks? Primary = decision-correctness vs frozen gold;
secondary = completion tokens (the price of the debate structure).

## The arms & cost (measured, 2026-12-11)

| Arm | What | Est. :8090 (measured 30.9 tok/s) |
|-----|------|----------------------------------|
| A | 1 completion/task-seed, 3 seeds | small (natural ~5-15K tok) |
| B | k parallel + majority, k per-task (5-57), 3 seeds | budget-matched to D |
| C | B + 1 critique, 3 seeds | budget-matched to D |
| D | fresh 4-seat debate, 3 seeds (36 debates) | ~4.16M tok ≈ 1.3 d |

A/B/C total 8.53M completion tok ≈ 2.7-3 d. **Serial on one slot: full = ~4-5 d.**
A/B/C call :8090 directly (bypass Agora → no `global_social` draw). D uses the
worker (draws `global_social`, 10M/day cap) + **Tavily web-search quota** (the
debates search; budget is API quota, not GPU).

## Files (all under `ops/research/tier2-ablation/` unless noted)

- `run_tier2_abc.py` — A/B/C runner (per-task k from `d_budget_reference.json`;
  `--show-plan`; `--dry-run` = zero-GPU; resumable; `--pilot` = 3 tasks)
- `run_tier2_d.py` — D-arm orchestrator (36 fresh debates via `launch_debate.sh`,
  per-seed output dirs, resumable, fail-closed; `--dry-run` runs the 12-pt gate once)
- `extract_tier2_d.py` — pulls D's synthesizer decision + tokens from the 36 transcripts
  (validated vs debate-21) → `d_decisions.jsonl`
- `score_tier2_ablation.py` — scores all 4 arms vs frozen gold + the
  non-inferiority gate (C vs D) → `a-1-scoring-report.json`
- `scoring-key.json` — frozen rubric (file sha `8c389539`; the internal
  `manifest_sha256` field is `a42b8fd0` in BOTH the manifest and the key —
  chain-of-custody invariant). Note: an older revision of this file carried
  sha `2e442c5a`; the pre-fire validity fix (gold-self-test 12/12 + arm-symmetry,
  commit `bae282f`) rewrote the key, so verify against the CURRENT sha, not any
  runbook value that may predate the fix.
- `watch_tier2_d.sh` — D-arm stall watcher (80-min threshold)
- `d_budget_reference.json` — D's per-task budget (12 tasks, avg 115.5K)

## FIRE STEPS (when the operator gives GO)

> Note on flags: the runner is **not** backgrounded via a python flag — launch it
> with the terminal tool's `background=true` (it's a long serial run). "Pilot" =
> a `--tasks` subset with a small fixed `--k` (natural size), so it stays ~a few
> hours and measures tok/s + a directional correctness read; the full run uses the
> per-task budget-matched k (no `--k`, defaults to `size_k` from D budget).

### Option C (RECOMMENDED opening): Pilot A/B/C first (~3-6 h)

```bash
cd /home/rmholston/dev/agora
# 1. final pre-flight (read-only; abort if any RED)
PRE_FLIGHT_ONLY=1 bash ops/research/launch_debate.sh 03 ops/research/motions/03.md
# 2. fire the pilot: 1 task per difficulty band, 3 seeds, natural k=5 (NOT
#    budget-matched — keep it small). Launch with terminal background=true.
python3 ops/research/tier2-ablation/run_tier2_abc.py --tasks 03 06 18 --arms A B C --seeds 3 --k 5
#    (03=easy, 06=medium, 18=hard. ~90 completions at ~3K tok = ~1.5-2M tok ->
#     ~1.5-3 h at ~35 tok/s on the single slot)
# 3. score the pilot (zero-GPU) — real tok/s + first directional correctness read
python3 ops/research/tier2-ablation/score_tier2_ablation.py
# 4. operator re-confirms the full fire with measured data
```

The pilot is **resumable into the full run** (the runner skips completed
(task,seed,gen) rows), so the token spend is not wasted. Note: the pilot's B/C
run at k=5 (under-budget), so its correctness read is directional, not the final
budget-matched verdict — the full run does that.

### Then: Full A/B/C + Arm D (serial on the slot)

```bash
# A/B/C full (12 tasks, all arms, 3 seeds, per-task budget-matched k) —
# terminal background=true + notify. ~8.53M tok -> ~2.7-3 d.
python3 ops/research/tier2-ablation/run_tier2_abc.py --arms A B C --seeds 3
# Arm D (36 fresh debates) — terminal background=true + notify, THEN the watcher
python3 ops/research/tier2-ablation/run_tier2_d.py
bash ops/research/tier2-ablation/watch_tier2_d.sh 60
# when D completes:
python3 ops/research/tier2-ablation/extract_tier2_d.py --runs ops/research/tier2-ablation/d_runs.json
# final scoring (all 4 arms + gate)
python3 ops/research/tier2-ablation/score_tier2_ablation.py
```

### Scoring the verdict

`score_tier2_ablation.py` emits `a-1-scoring-report.json`. The pre-declared gate
(frozen in `scoring-key.json`): **Tier 2 does NOT exist** iff (1) C's solved-task
count is within 2/12 of D's, (2) C wins/ties D on >=3 of 4 hard tasks, (3) C's
total tokens within +/-10% of D's. Otherwise **D's advantage is REAL (Tier 2
exists)** and the residual = the per-task budget delta that buys the correctness
gap (the "price of Tier 2").

## Non-negotiables at fire

1. **Pre-flight 12-pt all-green** (the `PRE_FLIGHT_ONLY=1` gate above) — the
   fail-closed boundary before any >=1 h :8090 burn.
2. **:8090 exclusive for the burn** — it is the operator's model slot; the burn
   serializes behind/with it, so the agent slows down for the whole window.
3. **Reset `global_social` day-scope** before D (the launcher auto-resets on
   point 8; confirm). D draws the 10M/day social scope + Tavily quota.
4. **10-min status cadence** on any poll cycle; the D watcher is the long-run
   safety net (80-min stall threshold for the 50-min debates).
