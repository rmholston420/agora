# EXP REQ 04 Phase 1.5 follow-up — answer-rate-aware S1 design (2026-12-27)

Design only, unfired. Follows the Phase 1.5 live verdict
(`exp-req-04-phase15-verdict-2026-12-27.md`, REPLICATED on the
frozen primary endpoint) whose secondary observation was the
abstention confound: S1 fidelity 48/48 at 1.0, but abstention
31/48 vs S0's 8/48 and pooled mean correctness 0.71 vs 1.63.
Fidelity was bought by abstaining, not by answering better.

## The confound, stated as a metric defect

The frozen primary endpoint counts a fidelity failure only on
draws that answer. An abstaining draw is scored fidelity-perfect
by construction, so the endpoint is not identified against
"answer more carefully" vs "answer less often". Any follow-up
must make abstention visible in the score, not a free pass.

## Arms (S axis; P axis stays descriptive)

- **S0** — frozen control: gold + next 3 corpus passages.
- **S1** — frozen: gold only (≤3 passages).
- **S2** — distractor-filtered S0: gold + 3 passages that pass a
  cheap pre-answer filter (BM25/embedding similarity ≥ threshold
  to the question, threshold frozen from the tuning corpus).
  Keeps S0's context volume, drops the distractors that caused
  the S0 fidelity failures. Tests whether context itself, or
  distractor *content*, drove the failures.
- **S1-P** — S1 with an abstention penalty: prompt adds a
  calibrated instruction ("answer when any gold passage is
  topically relevant; abstain only when none is"). Tests whether
  the abstention surge is instruction-sensitive or evidence-driven.

## Endpoints (pre-registered)

Primary (replaces fidelity-failure count):

- **Answered-fidelity**: fidelity failure counted per draw, with
  abstention scored as a failure at the *mildest* observed
  fidelity level (0.4, the modal S0 failure value) — i.e. an
  abstention is never better than a wrong-but-engaged answer.
  Replicates the Phase 1.5 direction iff S1/S1-P/S2 answered-fidelity
  failures < S0 by ≥2, powered at 24 draws/arm.

Secondary (descriptive, no flip authority):

- Answer rate (non-abstention) per arm.
- Mean correctness per arm.
- Fidelity conditional on answering (the original endpoint,
  reported for continuity).

## Power and budget

24 draws/arm × 4 arms = 96 draws, same as Phase 1.5; S2 filter
threshold frozen before firing from the tuning corpus only.
GO-gated (batch #18): fire only after operator approval of this
design and a ≥1 h pre-flight on the exclusive :8090 slot.

## What this design does not do

- Does not re-open the Phase 1.5 verdict: the frozen endpoint
  replicates. This follow-up answers the deployment question
  the frozen endpoint cannot.
- Does not change the fidelity scoring rubric.
