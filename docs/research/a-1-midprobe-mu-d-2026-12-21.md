# a-1 mid-probe — B arm, budget-matched k (2026-12-21)

Option (c) from the pilot readout, run under the post-migration model `mu_d`
(Muse-Glimmer-1.5-30B INT4-Q4_K on :8090, profile `mu-d-main`).
Pre-flight (PVID `01a29721-bf95-76a8-8029-20747be084c0`) GREEN; dry-run clean.

## Setup

- Arms: **B only** (parallel draws + aggregate). C/D not run.
- Tasks: **06 (medium) + 18 (hard)**, 3 seeds each.
- k: per-task D-budget reference (`d_budget_reference.json`) — 39 for 06, 51 for 18.
  This is the budget-matched test the pilot (natural k=5) could not make:
  k was sized to the D-arm budget, not an arbitrary small number.
- Fire: 276 records (270 draws + 6 aggregates), 40.0 min wall, FIRE_RC=0.
- Cost: 292,438 completion tokens (06: 124,235; 18: 168,203; mean 1,083/draw).

## Result

| Task | Verdicts (3 seeds) | Correctness |
|------|--------------------|-------------|
| 06 (medium) | partial, partial, partial | 0.0 |
| 18 (hard) | miss, miss, miss | 0.0 |
| **B overall** | | **0.000** |

## What the aggregates actually said (verified, not a scoring artifact)

- **06**: all three aggregates chose "Gated hybrid" — core answer right — but
  dropped the two-gate / provisional / 150-query-battery nuance the rubric
  requires (`provisional` / `battery`). Scored `partial`, not `correct`.
- **18**: all three aggregates asserted request-scoped-structured as the
  primary default, collapsing the decision the gold keeps open
  (option (c), primary default UNRESOLVED pending inventory). Scored `miss`
  (no correct signal: "option (c)" / "unresolved" / "inventory" absent).

## Interpretation

Budget-matched deliberation does **not** rescue medium or hard on `mu_d` —
the same band profile as the qwen pilot (A/B/C all 0.333, medium/hard 0.0),
now reproduced at k=39/51 under a different model. The failure mode is
stable and specific: the model captures the core option but drops the
epistemic qualifier (provisional/unresolved). Scaling k does not fix it.

This strengthens the model-floor suspicion and weakens the case for a
4–5 day full fire: more draws of the same shape are unlikely to move the
band. The remaining lever that could plausibly change this class is
adversarial debate (D arm), which is structurally different from parallel
majority — but D is a 36-debate, ~1.3 day burn and still unrun.

## Artifacts

- `ops/research/tier2-ablation/results-mu-d-midprobe.jsonl`
- `ops/research/tier2-ablation/a-1-scoring-report-mu-d-midprobe.json`

## Decision left open

(a) full fire, (b) A+B only, (d) kill tier-2 — now with evidence that
budget-matched B rescues nothing on 06/18 under either model. (c) is
complete.
