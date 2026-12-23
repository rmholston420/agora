# EXP REQ 13 — Scoping note (2026-12-22)

Status: **shape specified, artifacts missing — not fire-ready.**
Same class as 04/08/14: the adjudication specifies the experiment;
the harness, task set, and calibration anchor do not exist.

Source: `ops/research/adjudications/debate-13/13-adjudication.md`
(214 lines; G2 PASS on falsifiable test + compute-matched battery +
five judge metrics). Verdict: option (c) fused navigation with
source-of-truth precedence and mandatory re-anchoring; exact-first
remains default for known-identifier tasks; routing rule for
unknown-identifier tasks is EXPERIMENT REQUIRED.

## Specified (in adjudication / motion 13.md)

- **3 arms** — exact / semantic / fused, compute-matched.
- **4 confound conditions** — baseline / renamed / uncommitted /
  stale-index+generated.
- **Flip rule** — fused ≥95% success AND ≥40% TTFF reduction in the
  unknown-id subset AND stale ≤ calibration anchor ⇒ (a)→(c).
- **Calibration anchor** — platform stale-evidence error rate,
  conservative default ≤2%, measured pre-battery from navigation
  logs (N≥30 stale events).

## Blockers

1. **No navigation/stale-event logs exist.** Repo-wide search finds
   no navigation log or stale-event instrumentation (only an
   unrelated mention in `backend/src/agora/services/budgets.py`).
   The anchor cannot be measured as specified; either instrument
   first (small, lane-safe) or re-anchor on a synthetic stale-event
   fixture and say so in the spec.
2. **No task set, harness, or judge rubric.** No battery script, no
   identical bug-fix task fixture, no Metric 1–5 definitions in
   code — only prose references (Metric 3 = re-anchoring failure
   rate under C2-deep; Metric 5 = cost).
3. **Flip threshold is arbitrary until tied to the anchor** — the
   adjudication itself flags this; the ≥95% / ≥40% numbers have no
   empirical grounding (no published re-anchoring failure rates).

## Cheapest next step (ETA ~30 min, zero-GPU)

Instrument a navigation/stale-event log (or decide the synthetic
fixture route) — it unblocks the anchor measurement and is the
only blocker that is not a build. Then build the battery
(~1–2 days, coding-agent lane, not :8090 seats). Do not fire
against the unmeasured ≤2% default and call the result a test of
the flip rule.
