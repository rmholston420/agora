# EXP REQ 14 C2 v2 — verdict prep packet (2026-12-26)

Companion to `exp-req-14-c2-v2-pair-verdict-2026-12-26.md` and
`exp-req-14-human-metrics-request-2026-12-26.md`. Nothing here is a
verdict: metrics 4–5 are human inputs and remain uncollected.

## Machine state (verified live, 2026-12-26 evening)

`PYTHONPATH=ops/research python -m exp_req_14.judge
runs/armA-20261226.json runs/armB-20261226.json` reports:

- Arm A: acceptance 1.000, peak_regression 0, recoverability 250000
- Arm B: acceptance 1.000, peak_regression 0, recoverability 250000
- verdict: `inconclusive-human-inputs-missing`

Blinded review workspaces exist and are already seeded with the
FX-drop defect: `/tmp/c2-review-1` (`expense_tracker.py:154`,
`converted = amt.quantize(...)`) and `/tmp/c2-review-2`
(`expense_tracker.py:188`, `Decimal(row["amount"]).quantize(...)`).
No sealed mapping file exists in the repo — record review-1/review-2
→ A/B in the human metrics JSON only, per the request pack.

## What the frozen §6 decision tree actually does for this pair

Verified empirically against `flip_verdict` with synthetic human
inputs (machine scores tied, recoverability both at the 250,000
ceiling):

| Arm A repair vs Arm B repair | Integration debt | Verdict |
|---|---|---|
| A ≤ 2 × B | any | `flip-to-b-or-narrower-c` |
| A > 2 × B | B > 2 × A | `shift-to-broader-c` |
| A > 2 × B | otherwise | `inconclusive` |

So the ruling turns on two numbers: the repair-time ratio, and —
only when A repairs more than twice as slowly — the debt ratio.
`confirm-c-narrow-exception` cannot trigger (recoverability tied).
Debt is therefore not a red herring, but it is only decisive in
the A-slow branch.

## Collection → verdict path

1. Score both blinded workspaces (metrics 4 and 5, seeded defect
   already in place); write
   `docs/research/exp-req-14-human-metrics-2026-12-26.json`
   (template in the request pack).
2. Merge without touching raw records:

   ```bash
   cd ~/dev/agora && PYTHONPATH=ops/research uv run python -m \
     exp_req_14.merge_human_metrics \
     docs/research/exp-req-14-human-metrics-2026-12-26.json
   ```

   The merger validates all four values (partial → error, never a
   fabricated verdict), writes merged copies to
   `ops/research/exp_req_14/runs/human-merged/`, and prints the
   frozen verdict. Covered by `test_merge_human_metrics.py`
   (20 passed across judge/battery/drive/merge; the 2
   `test_acceptance_meta.py` failures in the full exp_req_14 suite
   pre-date this work and are untouched).
