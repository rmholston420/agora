# Debate 16 — Candidate follow-ups (for operator curation)

Emitted by the synthesizer's Round-3 protocol (candidates only — not run).
16's ADR is **experiment required**; the load-bearing experiment is the
**rank-correlation battery** (Spearman's ρ, three thresholds), already the
≥1h-GPU / compute-matched item. The three candidates below are the *governance*
gaps the battery does not close on its own.

## M1 — Maintenance-cost justification threshold
- **Motion:** "For a solo operator, the recurring maintenance cost of a 30-task
  local evaluation suite is justified IF AND ONLY IF the suite's Pareto
  frontier changes the operator's config choice in ≥1 of the last 3
  evaluation cycles."
- **Why (triggered by THIS debate):** opposition raised maintenance cost in
  every round as the strongest *practical* objection; the experimental-
  reviewer flagged it as "a separate decision variable" the ADR does not
  address. The ADR settles the *method*, not the *cost-benefit of maintaining
  it*.
- **Scope boundary:** must NOT argue into "should the operator use a local
  suite at all" (settled) or "which specific tasks to include" (implementation).
- **Load-bearing gate:** the "≥1 of last 3 cycles" threshold prevents the
  suite from becoming a sunk-cost artifact maintained out of inertia rather
  than decision-relevance.

## M2 — Workload-drift re-validation trigger
- **Motion:** "The rank-correlation battery should be re-run whenever the
  operator's workload task-type composition shifts by >20%, and the ADR's ρ
  value updated accordingly."
- **Why:** the experimental-reviewer stated "the ADR must be workload-scoped"
  and "a different operator with a different workload may have ρ > 0.8 where
  this operator has ρ < 0.5." The ρ value is workload-specific and *decays* as
  the workload evolves; without a re-validation trigger the ADR goes stale.
- **Scope boundary:** must NOT argue into "what the 20% threshold should be"
  (parameter calibration) or "whether the battery should be automated"
  (implementation).
- **Load-bearing gate:** the 20% threshold must be defined *operationally*
  (what counts as a "task type," how composition is measured) BEFORE the
  motion is actionable — pre-declaration is the gate.

## M3 — Held-out sufficiency conditions
- **Motion:** "A held-out reservation (10 tasks sealed until final read) is
  sufficient to prevent selection-overfit IF AND ONLY IF (a) the operator
  discloses the number of configs tried before the final read, AND (b) the
  held-out tasks are drawn from the same distribution as the tuning tasks,
  verified by a pre-declared distributional test."
- **Why:** the debate established the guard is *necessary* (all seats agree)
  but never specified *sufficiency* — under what conditions does the guard
  actually prevent overfitting? The affirmative's "a proper experiment with
  n=30 is still n=30" and the opposition's "a 20–50 task private benchmark
  with proper experimental design" both leave the sufficiency question open.
- **Scope boundary:** must NOT argue into "what the held-out tasks should be"
  (implementation), "whether 10 is the right number" (parameter), or "whether
  the guard should apply to public benchmarks" (out of scope).
- **Load-bearing gate:** the "pre-declared distributional test" is
  load-bearing — without it, the held-out set could be drawn from a different
  distribution, making the survival check meaningless. The test must be
  specified BEFORE the battery runs.

## Relationship to the ADR
None of M1–M3 is runnable until the rank-correlation battery (the ADR
prerequisite) has produced the ρ value: M2 needs ρ to re-validate *against*,
M3 needs the battery's held-out set to test *the sufficiency of*, and M1 needs
the suite's Pareto frontier to measure *decision-relevance of*. They are the
**post-battery governance layer**, staged here so the operator can curate them
into the queue while the battery (a ≥1h-GPU item) awaits sign-off.
