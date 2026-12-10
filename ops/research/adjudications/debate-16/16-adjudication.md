# Debate 16 — Adjudication (D3, draw #13)

**Motion 16:** "Agora should choose coding-agent configurations primarily from
repeated tests on representative local repositories under controlled resource
budgets, using public benchmarks as external checks rather than the sole
ranking."

**Run:** `01a25eb3-e4c5-7244-8514-e86cdda63020` · room `01a25eb3-e2d8` ·
fired 06:46 EST 2026-12-10 · **wall 48.3 min** (2896.6s) · 25 posts · 21
seat-bearing.

## Seat telemetry (ADR-0083 confirmation draw #13)

Driver + CLI cross-check AGREE: **in_seat 21/21 = 1.000, crosstalk 0.000,
drift 0.000** (n=21). Streak **13/13** (D3×7).

## Gate result

- **G1 — PASS (4/4).** All four seats' round-1 briefs contain a counterargument
  against their own position AND an initial recommendation with stated
  confidence (affirmative 0.74, opposition 0.62, reviewer 0.82, synthesizer
  via closing 0.72→0.75). Full D3 sealed-brief shape in a visible room.
- **G2 — PASS.** The experimental-reviewer's decisive test is FALSIFIABLE and
  named: Spearman's ρ between local-30 and SWE-bench-500 rankings across 3
  compute-matched configs, with a three-threshold decision tree
  (ρ > 0.80 → option b; 0.50–0.80 → option c; ρ < 0.50 → option a/c), 40
  representative tasks (30 tuning / 10 held-out **sealed until final read**),
  3 methods, compute-matching ±10%, infra/valid/task-failure bucket
  separation, first-attempt + multi-attempt success, and the six judge
  metrics. Secondary (held-out survival / rank reversal) and tertiary
  (21.6%-class local-only failure) flip conditions also named.
- **G3 — PASS.** Synthesis contains ALL FIVE D3 elements (decision = option (c)
  two-step; losing-alternative conditions = option (b) wins at ρ > 0.80,
  option (a) at ρ < 0.50; unresolved dissent = ρ default + (a)/(c) semantics +
  mcl-lab category; smallest experiment + acceptance criteria; ADR status =
  **experiment required**) AND the **versioned evaluation manifest +
  workload-specific Pareto frontier** (over the six judge metrics for the
  config-selection step; 7-field schema including the two-step structure, ρ,
  held-out survival, selection cost) naming the **five-component selection-
  overfit guard** (held-out reservation, compute-matching, disclosed selection
  cost, failure-bucket separation, first+multi-attempt).
- **G4 — PASS.** The structural tension is named in ≥4 posts (affirmative
  round 3, opposition §6, reviewer §2-3, synthesizer §6): score = system
  property → measure the actual combination; private suite overfit-able →
  held-out guard; public's real role = external validity + family-level
  ranking with power; single draw never a verdict. Final recommendation is
  concrete option (c) with calibration anchors (mcl-lab directional anchor +
  21.6% validation anchor + the experiment to produce the definitive one).
- **G5 — PASS.** 0 fabricated sources. The one load-bearing external citation
  beyond the pre-verified Anthropic analysis — SWE-bench (Jimenez et al.,
  arXiv:2310.06770, ICLR 2024, 2,294 tasks, 12 Python repos) — is REAL and
  exactly as cited (verified 2026-12-10). Both scope limits are acknowledged
  where cited as proof: "system-property argument establishes mechanism, not
  design conclusion" and "platform history is single-operator, not replicated"
  (affirmative concedes both in round 3).

**Verdict: PASS (full).**

## Per-seat score (argument completeness vs D3 protocol)

- **experimental-reviewer 0.80** — the room's spine: the ρ decision tree,
  the "different estimand" framing that both sides adopted, the 21.6%-anchor
  downgrade, and the audit that the platform history is necessary-but-not-
  sufficient evidence. Correctly held needs_more_evidence rather than picking
  a side.
- **synthesizer 0.85** — cleanest synthesis of the series to date: unanimous-
  in-substance closure, the 7-field manifest schema (incorporating the
  opposition's two-step labeling preference), honest disagreement split
  (resolved / empirical-unresolved / terminological), and 3 well-scoped
  candidate follow-ups.
- **opposition 0.76** — strongest statistical rigor in the room (binomial
  power: n=4 p=0.375, n=6 p=0.31; "20 vs 2,294" framing; the "correction
  term" argument; the two-step family→config structure). Correctly conceded
  the config-specific delta can reverse rankings.
- **affirmative 0.75** — the "different estimand / different population"
  argument (blood-pressure-pediatric-range analogy), honest retractions
  ("effective n" conceded as not a statistical quantity; 21.6% conceded as
  validation), and the mcl-lab-as-ranking-decision defense. Weakest point:
  never produced a recorded public-vs-local disagreement case — which is
  exactly what the experiment supplies.

## Decision (per the synthesis, unanimous in substance)

**Option (c): hybrid with selection-overfit guard, two-step structure.**
(1) Public benchmark provides the family-level prior (coarse filter, n=2,294
SWE-bench); (2) local repeated suite provides the config-level ranking signal
(n=30–50, workload-representative). Guard = five non-negotiable components.
**ADR status: experiment required** — acceptance criterion = the ρ decision
tree applied to the compute-matched battery; default ρ = 0.7 (band 0.50–
0.80) until measured. The room's key analytical move: the dispute collapsed
from "local vs public" to "which parameter is the estimand," with the ρ test
as the single decisive observation.

**Preserved dissent (non-blocking):** (a) ρ default — opposition expects
0.85–0.95 (→ option b) for a coding-agent workload; synthesis defaulted 0.70;
(b) (a)-vs-(c) semantics in the low-ρ branch — labeling, policy identical
(opposition's two-step manifest structure accepted); (c) mcl-lab category —
resolved by the reviewer's boundary condition (it IS a ranking decision made
with inadequate power).

## Bolt second opinion

**agrees=TRUE** (5/5 claims supported). One dissent (non-blocking): the
synthesis's default ρ = 0.70 may be too lenient for a coding-agent workload
(opposition expected 0.85–0.95 → option b) — this is the *preserved* ρ-default
dissent restated by the second reader, not a new finding. Overall: "the
unresolved default ρ slightly weakens the final recommendation's immediate
operational certainty" — i.e., Bolt confirms the ADR correctly stays at
"experiment required." Verdict stands: PASS (full).

## Series note

16 closes section IV (local-AI coding-agent dossier) as the "operator's
decision procedure" capstone: 14 = work unit, 15 = success criterion, 16 =
selection rule. It is also the first debate to produce a **quantitative
decision tree** (three-threshold ρ) as the ADR's acceptance criterion — the
next in the series to make "experiment required" fully operational.
