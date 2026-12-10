# Motion 14 — Candidate follow-up motions

Source: synthesis posts 01a25e7d / 01a25e7e (D3, run `01a25e5e-427f`).
Status: **CANDIDATES for operator curation** — recorded, not scheduled. The
synthesis explicitly frames these as candidates for the operator, not a request to
run them, and the run did not begin debating any.

---

**C1 — Per-slice overhead proportionality on the majority workload**

- **Motion:** "The per-slice overhead (gate execution + context re-establishment
  + task packet writing) on non-cross-cutting tasks is <20% of total slice token
  budget, making the slice-completion contract proportionate as a default for the
  stated workload."
- **Why the series needs it:** The affirmative's 5–10% premium figure is an
  estimate from workflow records, not a precise per-task-type measurement; the
  opposition's next research task is to extract it. If the measured overhead
  exceeds 20% on the majority, the "insurance premium" framing shifts and the
  default calculus changes. Triggered by the affirmative's calibration anchor
  (post 01a25e6a) + the opposition's next task (post 01a25e7b).
- **Scope boundary:** Tests proportionality on the non-cross-cutting majority only.
  Must NOT be argued into "slicing is always cheap" or "the overhead is
  negligible." The cross-cutting class is out of scope (that is the battery's
  question).
- **Load-bearing gate:** The measurement must come from actual workflow logs
  (token counts per phase: gate execution / context re-establishment / task packet
  writing), not estimates or extrapolations. The 5–10% figure is a starting
  hypothesis, not a conclusion.

---

**C2 — The compute-matched battery (as spec'd in this debate)**

- **Motion:** "A compute-matched battery (5 features, Feature 3 cross-cutting
  calibrated to the modal refactoring types in arxiv:2511.04824, context-death
  injection at 50% on both arms) confirms that the slice-first default with a
  narrow cross-cutting exception is the right unit-of-work policy for the stated
  workload, with the exceptions-policy width calibrated to the measured
  integration-debt boundary."
- **Why the series needs it:** The battery is the smallest useful experiment
  resolving the three unmeasured quantities (cross-cutting cost magnitude, failure
  frequency in unconstrained runs, per-slice overhead proportionality). Triggered
  by the unanimous ADR status "experiment required" (posts 01a25e6d/01a25e70/
  01a25e71) and the core open question. This is the **ADR prerequisite** — without
  the pre-registered spec document it cannot produce a valid adjudication.
- **Scope boundary:** Tests the stated workload (long-running, multi-session,
  context-limited agents building multi-feature applications). Single-session
  single-module tasks are out of scope. Must NOT be argued into "slicing is
  universally optimal" or "unconstrained is never appropriate." Does NOT adjudicate
  the framing axis (C3's domain).
- **Load-bearing gate:** **Pre-registration.** The five judge metrics, three
  flip-condition thresholds, Feature 3 calibration constraint, and context-death
  protocol must be frozen BEFORE the battery runs. Post-hoc metric selection,
  threshold adjustment, or Feature 3 substitution invalidates the result.
- **Operator note:** This is the **≥1h-GPU** item — it requires the 12-point
  pre-flight + exclusive :8090 slot per the standing operator rule, and it is the
  direct continuation of Motion 15's (retrieval-first routing) experimental
  methodology. Highest-ROI next experiment in the series once the spec is built.

---

**C3 — The framing-axis operational protocol**

- **Motion:** "The framing axis (default/exception boundary: 'vertical slice as
  default' vs 'smallest executable unit as default') is resolved by a one-page
  operational protocol specifying (a) the unit-selection test the agent applies,
  (b) the burden-of-proof allocation for the cross-cutting class, and (c) which
  failure mode (context-death vs integration-debt) the policy treats as primary
  risk — and this protocol is a team-culture decision, not an experimental
  outcome."
- **Why the series needs it:** All four seats agree the battery cannot adjudicate
  this axis; it remains open and will cause operational confusion if left as
  "operator decides" without a decision procedure. Triggered by the unresolved-
  dissent section + the explicit "operator/team-culture decision" assignment that
  currently has no protocol attached.
- **Scope boundary:** Must NOT be argued into "one framing is objectively
  correct." Both framings produce identical policy behavior on the majority
  workload. The protocol specifies operational behavior (checklist vs judgment
  test, burden allocation, primary-risk designation), not philosophical preference.
  Does not change the exceptions policy's content or reopen the completion
  contract.
- **Load-bearing gate:** **Operational testability under context limits.** The
  unit-selection test must be answerable from local information (the change being
  made, the modules it touches, whether the intermediate state is executable)
  without global dependency-graph assessment. Test: can an agent at 80% context
  utilization apply the protocol and arrive at the same unit-of-work decision a
  human reviewer would make?
