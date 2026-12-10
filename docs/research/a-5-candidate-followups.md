# A-5 candidate follow-up motions (operator curation backlog)

Source: A-5 (D1, verification vs planning/discussion effort) synthesis,
run `01a25daf-5cb1`, room `01a25daf-553b`, 2026-12-10. **Candidates the room
produced — NOT in the pre-registered queue.** Operator decides admission.

> **Sequencing:** none may displace the pre-registered order
> (A-5 → I-3 → 13 → 14 → 15 → 16 → …). A-5b is the natural next A-series
> motion if the operator wants the A-line (evidence/verification) to close its
> own boundary; A-5c is the in-repo evidence motion.

## Candidate 1 — A-5b (cost-weighted regime-split measurement)

- **(i) Motion:** "The cost-weighted share of the no-oracle regime in our
  agentic-architecture task class is **<40%** of marginal engineering budget,
  AND the detectable regime's cost-weighted share exceeds the upstream
  regime's."
- **(ii) Trigger:** the challenger's 30–40% no-oracle estimate (post
  01a25dbd, labeled speculation) vs the advocate's "detectable is default"
  inference (post 01a25dd6, Claim 1, also labeled speculation). Neither side
  has the number; the verdict's regime boundary is structural inference on
  both sides. The evidence-auditor's audit (post 01a25dd9) confirms the <5%
  residual figure is conditional on an unmeasured premise.
- **(iii) Scope boundary:** must NOT be argued into "which regime is better" or
  "should we do more verification or deliberation." It measures the
  *distribution*, not the allocation. Does not generalize to MAST's
  cross-domain 7-framework distribution.
- **(iv) Load-bearing gate:** every shipped error must be classified
  (detectable / upstream / infrastructure) **BEFORE** cost-weighting; the
  classification scheme must be frozen before logging begins (no post-hoc
  reclassification); the cost-weighting method (realized cost, not worst-case)
  must be specified in advance. Two testable halves: (a) no-oracle <40%,
  (b) detectable > upstream cost-weighted.
- **Operator note:** this is the single measurement that converts A-5's verdict
  from "regime-conditional, boundary unknown" to "regime-conditional, boundary
  at X% for our task class." Cheap (~2 h manual classification per run). The
  data source can be this debate series' own shipped-error log (see A-5c) plus
  the mcl-lab bake-off records.

## Candidate 2 — A-5c (in-repo evidence)

- **(i) Motion:** "In this series' shipped-error log, G5-type verification
  catches (detectable regime) outnumber degenerate-output failures (upstream
  regime) by **≥2:1**, AND at least **3 specific run IDs** can be cited for
  each category."
- **(ii) Trigger:** the operator's evidence packet item 4 asked for concrete
  examples where a verifier caught a fabrication/citation gap (G5) vs where a
  missing planning step produced a degenerate output — **no seat produced run
  IDs** (all four confirmed; the advocate post 01a25dc8 and the synthesizer
  both flagged the gap). The in-repo evidence is the only task-class-specific
  evidence available.
- **(iii) Scope boundary:** must NOT be argued into "our series is error-free"
  or "verification always catches" — it establishes the *ratio* and
  *traceability* (≥3 run IDs per category), not universality.
- **(iv) Load-bearing gate:** each cited run ID must be resolvable (room +
  transcript + the specific caught/missed item). A category with <3 resolvable
  run IDs fails that half.
- **Operator note:** the debate series itself is the data set — the G5 gate
  trips (0 fabricated, self-corrected figures, in-session corrections) are the
  detectable-regime instances; the degenerate-output instances would be the
  pre-ADR-0083 drift/crosstalk draws (the flag-drop era). This motion is
  largely a *curation* task over existing artifacts, not a new GPU burn.

## Curation options (operator)

1. **Admit none** — the pre-registered queue continues; A-5's regime-
   conditional verdict stands as the fixed input for any future
   verification-allocation decision.
2. **Admit A-5c first, then A-5b** — A-5c is cheaper (curation over existing
   artifacts) and produces the shipped-error log A-5b needs.
3. **Admit A-5b directly** — use mcl-lab + debate-series records as the data
   source; skip the A-5c ratio test.

The pre-registered queue is **unaffected** by this backlog until the operator
admits one of these.
