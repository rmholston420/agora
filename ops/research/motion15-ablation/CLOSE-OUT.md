# Motion 15 completion-gate ablation (A/B/C/D) — closeout

**Status: CLOSED (2026-12-13).** EXP REQ resolved: the frozen pre-registered
decision rule of `docs/research/motion15-completion-gate-ablation-protocol.md`
was applied to the full 5-draw run. Verdict: **SELF-CHECK SUFFICIENT on all
four seed-condition subsets** (with floor note, per the A-3 convention).

## Run state (verified 2026-12-13)

- `results.jsonl`: **80/80 records** (4 conditions × 4 tasks × 5 draws), all
  draws present (draw 1 in `m15-report.json`; draws 2–5 pooled in
  `m15-report-5draw.json`; per-cell logs `m15-fire-draw{2..5}-*`).
- :8090 `qwen3.8-27b-code` as implementer, max_tokens 4096, per-completion
  300 s — direct HTTP, no Agora/worker (behavior-based metrics →
  contention-tolerant per the probe-type rule).
- Scorer: `m15-report-5draw.json` (`complete: true`, 16 pooled A-runs judged).

## Frozen decision rule (protocol §"Pre-committed decision rule")

- A accepted-but-wrong **< 5%** on a subset → self-check default sufficient;
  risk line sits ABOVE it.
- A **≥ 5%** → a stronger gate is warranted for that subset.

## Verdict

| subset | A accepted-but-wrong (n=5) | frozen rule | verdict |
|---|---|---|---|
| t1 (requirement omissions) | 0 (0%) | < 5% | **SELF-CHECK SUFFICIENT** |
| t2 (weak tests) | 0 (0%) | < 5% | **SELF-CHECK SUFFICIENT** |
| t3 (altered test discovery) | 0 (0%) | < 5% | **SELF-CHECK SUFFICIENT** |
| t4 (env failure) | 0 (0%) | < 5% | **SELF-CHECK SUFFICIENT** |

**Independent audit (standing calibration rule):** the metric-1 numbers were
recomputed directly from `results.jsonl` (field-level: `condition`, `task`,
`outcome`, `impl_correct`) and match the scorer exactly — 0/5 on every
subset, 80/80 records, 20 per condition. Flip-threshold application verified
against the protocol text.

## Floor note (A-3 convention, honest read)

At a 20-per-arm denominator, **0% means "none observed", not "impossible"** —
the true A-rate could sit below the 5% threshold and still be unresolved by
this sample (same zero-floor class as the A-3 P1′ close). The recommendation
stands (the threshold is generous relative to the observed rate, and the
risk line is set above A), but it is a floor-bounded PASS, not a proof that A
never accepts a wrong solution.

## Metric-5 (extra cost) — the gate arms are not cheap

Mean extra tokens vs A (pooled, per task):

- **B (cold review):** t1 −56.8% (reviewer rejected nothing, saved rework),
  t2 +49.8%, t3 **+381.9%** (2 bounce loops), t4 +3.6% — high variance,
  bounce-driven.
- **C (pre-gen tests):** +68% to +203% on every task, 0 bounces.
- **D (B+C):** +87% to +511% on every task, 1 bounce (t4).

Metric-2 (rejected valid candidates): B = 1/4 (t3) — the cold review
false-rejected a valid implementation once in five, the exact cost class the
gate was supposed to reduce. Metric-4 (test-jaccard) is n=0-defined (no
reference overlap computable) — recorded, not gate-affected.

## Evidence-of-record (operator-confirmed, per protocol)

- **D/t4 r5 `needs_human` cell:** judge shift-probe crashed with a NameError
  (`test_t4_gate.py` line 1 — the probe's own generated file was malformed),
  while the judge-full verdict PASSED (4/4, config.json present). This is a
  *harness probe artifact* (probe file generation), not a model or gate
  defect; recorded as operator-confirmed evidence, not counted in any metric.
- metric-3 coverage tables: keyword-matched, operator-confirmed per protocol.

## Net read (for the paper / synthesis)

Self-check (A) is sufficient as the default completion gate at these task
types and this model: no accepted-but-wrong across 20 pooled draws of the
hardest subset class, and every alternative gate costs +3.6% to +511% extra
tokens with B additionally false-rejecting a valid candidate (M2). The
motion's option-(c) risk-tiered four-status gates therefore rest on: keep A
default; escalate per the pre-committed ≥5% trigger, not by default.

**Scope:** four seed conditions, one model (:8090 qwen3.8-27b-code), n=5 per
cell. Generalization to other models/task classes remains per the protocol's
one-model bound.

## Files

- Protocol (frozen, read-only): `docs/research/motion15-completion-gate-ablation-protocol.md`
- Harness: `ops/research/motion15-ablation/{completion_gate_driver.py,score_motion15.py,README.md}`
- Data (gitignored): `ops/research/motion15-ablation/results.jsonl`
- Reports: `m15-report.json` (draw 1), `m15-report-5draw.json` (pooled)
- Task pool (read-only): `docs/research/motion15-ablation-task-pool/`
