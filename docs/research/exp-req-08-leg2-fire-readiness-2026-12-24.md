# EXP REQ 08 Leg 2 — fire-readiness gap (2026-12-24 15:20 EST)

`leg2_preflight.py` exits 0 (all 9 checks GREEN) and
`leg2_prestage.py` builds valid payloads. **Leg 2 cannot fire as
designed from existing artifacts:**

- The design (`docs/research/exp-req-08-leg2-design-2026-12-23.md`)
  is a **retrieval-arm evaluation** on the frozen 477-passage corpus
  (stale 154 / contradictory 15 pairs / derivative 20 / unanswerable
  104), with 4 arms: one-shot hybrid retrieval, free-form iterative
  search, bounded mechanical-trigger, bounded model-trigger.
- No harness implements any of the 4 arms. Leg 1 left novelty
  proxies (v1–v3, all retired) and a telemetry extractor, not an
  arm runner. The prestage room/policy payloads do not execute the
  retrieval arms.
- Arm semantics needed before a fire: iteration protocol for the
  free-form arm, the model-trigger prompt + budget envelope, and
  the gold-set-per-query scoring (stratum labels are frozen, but
  per-query gold is not yet materialized).

**Status: NOT RUN.** Next work is a harness build (lane-safe,
CPU-only for 3 of 4 arms; model-trigger needs the :8090 slot),
not a fire. Do not report pre-flight GREEN as Leg 2 progress.

## Update 2026-12-24 (later)

Two of four arms fired live (`one_shot`, `mechanical`) —
see `exp-req-08-leg2-live-result-2026-12-24.md`. Remaining
gaps for `free_form` / `model_trigger`: no live iteration
protocol and no model-trigger prompt/budget freeze yet.
Abstention is unscoreable on the frozen query set (no
unanswerable queries). Gold anchor defect documented in
`ops/research/exp_req_08/gold_materialize.py`.
