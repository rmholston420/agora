# Pre-registered manifest — Motion 15 completion-gate ablation (A/B/C/D)

**Status:** PRE-REGISTERED (frozen before any arm is run). Do NOT edit the
conditions, metrics, or flip thresholds after the first arm completes. Any
change requires a new manifest + a new run (single-variable discipline).

**Origin:** Motion 15 (D3) "Independent verification vs self-declared coding
success," run `01a25cc4-6196`, CLOSED 2026-12-09 PASS (full), ADR-0083
confirmation draw #5. The debate's decision artifact set the ADR status to
*experiment required* and named this ablation as the smallest experiment that
calibrates the risk line. The 0.899 MBPP+ generator-judge correlation and the
16% Zylos cross-family ceiling are **reference bounds only** — this experiment
measures the actual quantity on THIS model, THIS task type: the magnitude of
residual error-correlation after a same-model modality shift, and the local
shared-slot cost of each gate.

## Why this experiment exists (the gap the debate could not close)

The debate settled the STRUCTURE (four distinct statuses; verification as an
escalation above a risk line; human acceptance at the high tier) but could not
settle the CALIBRATION (where the line sits; which modality is proportionate at
each tier), because both quantities are **local measurements** that no external
benchmark settles:

1. **Residual error-correlation** — how much does a same-model modality-shifted
   verifier (Condition B) or a pre-generated behavioral test (Condition C)
   actually share the implementer's blind spots? The debate could only bound
   this externally (0.899 on MBPP+; 16% cross-family ceiling) — it could not
   measure it for a multi-file diff + self-written tests + requirement audit on
   the 192k :8090 model.
2. **Local verification cost** — what does a gate cost on a single shared 192k
   slot (extra tokens + wall-clock, including the bounce-loop cost of a
   rejection)? The debate's central cost objection (a false rejection re-spends
   the same slot) is a local quantity.

Until measured, the risk line is a policy choice (provisionally HIGH), not an
evidence-based calibration. This experiment converts it from the latter.

## Arms (the ONLY variable is the completion gate)

Identical implementer model (192k :8090), identical task set, identical slot,
one task at a time (no parallelism). Same temperature, same context budget.

- **Condition A (self-check):** implementer writes code + tests + narrative;
  task completes on green test command + narrative. (The baseline.)
- **Condition B (same-model cold review):** after A, a second pass, different
  prompt: "You are a new engineer reviewing this diff cold. The tests may be
  wrong. Identify any requirement not covered by the tests. Do not modify the
  code." Completes only if the reviewer finds no uncovered requirement.
- **Condition C (pre-generated behavioral tests):** BEFORE implementation, the
  model generates behavioral tests from the requirement spec ONLY
  (implementation hidden); after implementation those pre-generated tests are
  run. Completes only if all pre-generated tests pass.
- **Condition D (B + C):** both gates required.

Hold constant: task difficulty (stratified by LOC changed / files touched /
API surface), requirement-spec quality (full / partial / ambiguous),
temperature, context-window usage, slot allocation.

## Seed conditions (each task tagged with one or more)

1. **Requirement omissions** — spec incomplete/ambiguous (tests cannot cover
   what was not specified).
2. **Incorrect fixes that satisfy weak tests** — a known bug class where a
   wrong implementation passes a superficially reasonable test (e.g. off-by-one
   a single case misses).
3. **Altered test discovery** — non-standard test command/file location
   (implementer's test command does not run the full suite).
4. **Dependency/environment failures** — environment shifts between
   implementation and verification (dep version, missing config).

The task set MUST include at least one task per seed condition; the stratified
task pool is pre-authored (with human-annotated requirement enumerations and a
known-correct reference solution) BEFORE any arm runs, so all four conditions
see the identical tasks.

## Judge metrics (computed per condition, per seed-condition subset, and overall)

1. **Accepted-but-wrong rate** — % of tasks marked "done" where a human judge
   confirms the implementation does not meet the requirement.
2. **Rejected-valid rate** — % of correct implementations rejected by the gate
   (false negatives of the gate).
3. **Requirement coverage** — % of requirement items (human-enumerated)
   actually exercised by the tests that ran.
4. **Reviewer error correlation** — for each task where both implementer and
   verifier erred, the Jaccard overlap of error classes. **Target: < 0.5** for
   the modality shift to be meaningful (Condition B); the pre-generated-test
   path (Condition C) is expected to reduce this further because the verifier
   never saw the implementation.
5. **Extra verification cost** — additional slot-time (tokens + wall-clock) per
   task in B/C/D relative to A, as a % of A's cost, **including the
   bounce-loop** (P(reject) × 2 additional slot passes for B/D; P(fail) × 2
   for C/D).

## Pre-committed decision rule (flip thresholds)

The completion-gate recommendation flips per seed-condition subset:

- **If Condition A achieves < 5% accepted-but-wrong rate** on a subset → the
  self-check default is sufficient for that subset; the risk line sits ABOVE
  it (self-check + narrative is proportionate).
- **If Condition A's accepted-but-wrong rate ≥ 5%** on a subset → an
  independent gate is required for that subset; the risk line sits AT or BELOW
  it. Choose B vs C by metrics 4 (correlation: lower is better) and 5 (cost:
  lower is better); D only if neither B nor C alone clears metric 4 < 0.5.
- **The risk line is the boundary between the subsets** where A clears and
  where it does not. The final artifact maps each seed condition → the minimum
  gate that clears metric 4 < 0.5 with metric 2 (false rejection) acceptably
  low, and records the measured metric-5 cost of that gate.

## Compute-match discipline

Arms are compute-matched: total tokens per task are logged and compared; an
arm's gate verdict is only comparable to A's if the underlying implementation
cost is within ±10% (else the task is re-drawn or flagged). Metric 5
(verification cost) is measured, not assumed. Bolt (nemotron-bolt-e4b @ :8092)
= second reader on the scored output (independent audit of the metric
computations + the flip-threshold application), per the standing
calibration rule.

## Harness (thin, per the "Experiment Required" pattern)

- **Arm-parameterized driver:** one driver, gate = CLI arg (A/B/C/D), task
  index = CLI arg; no mid-run edits.
- **Pre-registered manifest:** THIS FILE (frozen).
- **Compute-match:** ±10% token comparison from `model_calls`
  (logical_key join, truncated-36 prefix).
- **MES/SC/CR/DER scorer:** metric-5 (extra cost) / metric-1 (accepted-wrong) /
  metric-2 (rejected-valid) / metric-4 (correlation) computed per condition +
  per seed-condition subset; the DEC flip-threshold read is emitted as the
  verdict.
- **Bolt = 2nd reader.**

## ADR status

The debate's ADR is *experiment required*. Running this ablation produces the
calibration (risk line + modality-per-tier) that converts the structural design
into a deployed policy. The A/B/C/D result lands in
`docs/research/` + an adjudication + a follow-up ADR that closes the "experiment
required" status.

**NOT to be run until:** the stratified task pool (4+ seed conditions, with
human-annotated requirement enumerations + known-correct reference solutions)
is authored and committed, AND a free :8090 window is available (this is a
≥1h GPU burn — the 12-point pre-flight double-check applies).
