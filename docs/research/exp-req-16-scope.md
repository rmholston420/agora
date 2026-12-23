# EXP REQ 16 — Scoping note (2026-12-22)

Status: **decision tree fully specified; zero harness.** Build-first
in the mcl-lab container-arm lane. Fire last (heaviest data cost).

Source: `ops/research/adjudications/debate-16/16-adjudication.md`
(117 lines; G2/G3/G4 PASS). Verdict: option (c) hybrid with
selection-overfit guard, two-step structure (public = family prior,
local repeated suite = config-level ranking). ADR = experiment
required; default ρ = 0.7 until measured.

## Specified (in adjudication / motion 16.md)

- **Decisive test** — Spearman's ρ between local-30 and
  SWE-bench-500 rankings across 3 compute-matched configs.
- **Decision tree** — ρ > 0.80 → (b); 0.50–0.80 → (c);
  ρ < 0.50 → (a)/(c). Secondary: held-out survival / rank reversal.
  Tertiary: 21.6%-class local-only failure.
- **40 representative tasks** — 30 tuning / 10 held-out sealed
  until final read. 3 methods. Compute-matching ±10%.
- **Failure-bucket separation** (infra / valid / task-failure),
  first-attempt + multi-attempt success, six judge metrics,
  versioned evaluation manifest + workload-specific Pareto frontier.
- **Five-component selection-overfit guard** — held-out reservation,
  compute-matching, disclosed selection cost, failure-bucket
  separation, first+multi-attempt.

## Blockers

1. **No SWE-bench runner and no local-30 suite in mcl-lab.**
   Repo search finds only a SWE-bench citation in a
   `build-tournament` research fixture. The 40-task representative
   set, the 30/10 split, and the sealed held-out mechanism are all
   unbuilt.
2. **Data cost dominates**: 3 configs × SWE-bench-500 = 1,500
   container-arm runs plus the local-30 battery. This is the
   heaviest burn in the open set after 20's 80 h of engineering.
3. **ρ default is contested** (synthesis 0.7 vs opposition
   0.85–0.95 → option b) — the experiment's whole value is
   measuring it; do not pre-commit either default in tooling.

## Cheapest next step (ETA ~1 h, zero-GPU)

Freeze the 40-task manifest + 30/10 sealed split as data files
(no runs) — the split and sealing are the part that cannot be
repaired after the first read. Then build the SWE-bench runner
against mcl-lab's existing container-arm machinery; the ρ
computation itself is trivial once rankings exist.
