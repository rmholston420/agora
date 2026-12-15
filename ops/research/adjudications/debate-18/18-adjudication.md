# Debate 18 — Adjudication (D3, draw #15)

**Motion 18** (local-AI agenda, Python sub-arc — *lifetime*): the
structured-concurrency / task-lifetime design for Agora's execution core.
**Run** `01a25f36-c805-7647-8303-42223b71ddd7`, room
`01a25f36-c255-7f4e-86a7-855bae4d8feb`. **Wall 85.6 min** / 26 posts /
60 model calls / **1.72M tokens** (1,564,459 prompt + 154,335 completion).
Seat-enforced (B′-platform, `AGORA_DEBATE_SEAT_ENFORCE=1`).

## Seat telemetry (draw #15, D3×9)

Driver per-post classification: **in_seat 22/22 = 1.000, crosstalk 0.000,
drift 0.000 (n=22).** CLI cross-check (independent re-read of the DB posts):
**in_seat 22/22, crosstalk 0, drift 0, other 0 (n=22).** Both paths agree.
**Streak → 15/15.**

## Verdict: PASS (full)

All pre-committed gates met. The room reached a genuinely layered,
decision-artifact-grade synthesis, not a vote.

**Label semantics (A-3 note, applied again per Bolt's 2026-12-10 dissent —
see "Bolt second opinion" below):** PASS (full) is the **GATE verdict** —
the debate process cleared G1–G5 and produced the correct decision artifact
(ADR status correctly set to *experiment required*). It is **NOT** a claim
that the motion's substantive question is settled by the evidence: the
PRIMARY (default for a new, unclassified workflow) remains **unresolved
pending the pre-committed orphan_ratio pre-gate** (Candidate 1). Design is
settled; default is unknown; the experiment is the resolver.

### Decision artifact (the 4/4-converged DESIGN)

**Three-class task-lifetime hierarchy** — every async child of an execution
step lands in exactly one class, and each class carries an explicit
lifetime primitive, fail-fast scope, and disconnect-semantic:

| Class | Lifetime mechanism | Fail-fast scope | Disconnect-semantic |
|---|---|---|---|
| 1 — coupled / structured | `async with TaskGroup` | fail-fast (sibling cancel on first non-CancelledError) | cancel on operator disconnect |
| 2 — independent | `gather(return_exceptions=True)` + `asyncio.timeout` per-task | NO sibling cancel; exceptions returned as values | detach-viewer (task outlives the request) |
| 3 — durable | supervisor-decided (requeue / handoff / persist-then-resume) | none (survives step end) | detach-viewer + persistence |

Uncontested shared ground (all four seats): the hierarchy is the correct
**design convention**; **bounded admission** is a separate concern from
task grouping (a semaphore/queue, NOT a TaskGroup `max_concurrency` — which
does not exist); the durable carve-out is non-negotiable; the
**:8090 (single-slot GPU) / 5-CPU-lane asymmetry** in failure urgency should
be encoded in the failure policy; "notice-and-kill" is a valid failure
policy for the residual case (the motion requires explicit timeouts + bounded
admission, not no-human-intervention).

### The PRIMARY — correctly left UNRESOLVED (gated by one measurement)

The **default for a new, unclassified workflow** is the only substantive
disagreement remaining, and the room did the right thing: it did NOT
argue it to a false consensus. It is gated by a single pre-declared
measurement:

- **The 30-trial `debate_session.py` `orphan_ratio`** (disconnect at t=30%,
  :8090 and CPU lanes reported separately) + a complementary
  **orphan-frequency** metric (both from the same 30 trials, halving
  operator time — experimental-reviewer's audit note).
- **Pre-declared decision rule (fixed before the run):**
  - `orphan_ratio < 2%` AND `frequency = 0` → **(b) untracked-primary**
    wins (the operator's memory IS the supervisor at N≤5).
  - `orphan_ratio > 10%` OR `frequency > 0` → **(c) structured-primary**
    wins (the leak justifies the mechanism).
  - `2–10%` band → (c) as design, the **testability argument** cited
    explicitly (reaching the line after `async with TaskGroup` proves all
    children done), and the full battery for per-class mechanism validation.
- Affirmative conf 0.70 for (c); opposition conf 0.65 for (b). Neither
  concedes; both accept the measurement as the resolver. The ADR records
  this as **EXPERIMENT REQUIRED** — single-operator evidence limits on leak
  *magnitude* prevent "provisionally accepted."

### Layered-map discipline (the D3 hallmark)

The synthesizer's OBSERVATIONS (10) / INTERPRETATIONS (10) / SPECULATIONS
(6) split is clean and honest: the capacity-leak **mechanism** is confirmed
(obs 1,5,6) but its **magnitude** is explicitly not measured; the 2%/10%
thresholds and the N≤5 convention-vs-mechanism breakpoint are labeled
SPECULATION; the opposition's 4-arm scenario is correctly flagged as
**constructed, not a cited operational incident**. The evidence-auditor's
closing precision note (split mechanism→OBSERVATION / magnitude→SPECULATION)
is a record-keeping refinement, not a conclusion change.

### G5 (citation-integrity)

0 fabricated. Every load-bearing API claim is documented CPython behavior
(TaskGroup `__aexit__` blocks until all children finish; `gather(
return_exceptions=True)` does not cancel siblings; `asyncio.timeout` is
per-task with no group coupling; TaskGroup has no `max_concurrency`;
swallowing `CancelledError` without `uncancel()` corrupts structured-
concurrency invariants). Infrastructure claims (:8090 single slot, 5 CPU
lanes, `debate_session.py` detached spawn) are operator records, not
fabrication. The 2%/10% thresholds and workflow-count breakpoint are
explicitly SPECULATION with no measurement — the ADR gate, not the
evidence.

### Candidate follow-up motions (candidates for operator curation, NOT
requests to run)

1. **Orphan_ratio measurement + decision rule** — the pre-gate; settles the
   primary. Scope: a measurement with a predeclared rule, NOT a
   structured-concurrency mandate or a `debate_session.py` redesign.
2. **Per-class mechanism validation battery** (conditional on 2–10% band)
   — validates the per-class primitive choice, not the primary.
3. **Workflow-count threshold / convention-vs-mechanism** — makes the N≤5
   "convention the operator holds in memory" vs "enforced runtime
   mechanism" distinction explicit and predeclared.

### Python sub-arc

17 = *boundary* (closed, draw #14) → **18 = *lifetime* (this, draw #15)**
→ 19 = *recovery* → 20 = *testing*. 18's orphan_ratio pre-gate is the
direct operationalization of the ADR gate all four seats agreed on; it is
the series's most self-evidently *runnable* next experiment (single
measurement, actual code, predeclared rule).

## Bolt second opinion

Bolt-E4B (:8092 CPU) — `docs/research/second-opinion/18.md-bolt.json`:

- **agrees_with_primary_verdict: FALSE** (substantive dissent, same class as A-3).
- Claims graded: **5/6 supported**; 1 *unverifiable* (the "G5 = 0 fabricated"
  claim — Bolt cannot run its own live searches, so it cannot independently
  confirm zero fabrication; it confirms the API claims are consistent with
  documented CPython behavior and flags the fabrication-count as
  artifact-internal).
- **Dissent (adopted as a label-semantics note, not a verdict change):**
  "PASS (full)" overstates a verdict whose substantive question (the
  PRIMARY — default for a new, unclassified workflow) was *correctly* left
  unresolved and gated by the unexecuted 30-trial orphan_ratio measurement.
  Treating an "EXPERIMENT REQUIRED" gate as fully cleared by the debate
  process is the overstatement.
- **Strongest surviving alternative:** (b) untracked-primary (N≤5, the
  operator's memory IS the supervisor) remains equally plausible until the
  orphan_ratio data is collected.

**Disposition:** ADOPTED per the A-3 calibration note — the debate *process*
earned PASS (full) (G1–G5 met, correct decision artifact, ADR status
correctly = experiment required), but that is a **GATE verdict, not a motion
settlement**. The PRIMARY stays unresolved pending the pre-committed
orphan_ratio pre-gate (Candidate 1). This is the second time (after A-3)
Bolt's "FALSE" has been a *label-ambiguity* finding rather than a
counter-evidence finding, and the series's response is the same: make the
label semantics explicit rather than re-argue. No substantive claim in the
adjudication is refuted.

## Commit

`ops/research/adjudications/debate-18/` (this file + transcript + state),
Bolt: `docs/research/second-opinion/18.md-bolt.json`.

## LFM3-1.7B second opinion (:8097, 2026-12-14)

- **verdict: PARTIAL** (finish=stop; independent family — LFM3 QAD-Q4 CPU lane, free-text mode per ops/research/second_opinion_lfm3.py)

> VERDICT: PARTIAL

Claims:
The artifact asserts that `TaskGroup` has no `max_concurrency`, that bounded admission is a separate semaphore/queue rather than TaskGroup concurrency control, and calls the 2%/10% orphan thresholds “explicitly SPECULATION with no measurement.” It also declares the primary workflow default remains unresolved until the 30‑trial `orphan_ratio` pre‑gate. These are factual assertions about CPython behavior, infrastructure asymmetry, and decision rules.

Dissent:
I disagree that PASS (full) clears the substantive question; the adjudication itself states it is not a claim that the motion’s substance is settled and that the primary stays open pending `orphan_ratio`. Treating the gate as fully resolved overstates the outcome, especially since Bolt cannot independently confirm zero fabrication.

Alternative:
The strongest surviving alternative underweighted is (b) untracked‑primary (operator memory as supervisor for N≤5), which remains equally plausible until the orphan_ratio data are collected.

Overall:
Gates G1–G5 and the decision artifact hierarchy are sound, but the core primary issue—whether a leak exists in the default workflow—is unresolved; thus the verdict is only partially supported.
