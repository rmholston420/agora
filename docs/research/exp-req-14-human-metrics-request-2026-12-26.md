# EXP REQ 14 C2 v2 — human metrics 4–5 request pack

The C2 v2 pair is scored on metrics 1–3 (acceptance 1.0 / 1.0,
peak regression 0 / 0, recoverability = ceiling for both since no
death occurred). `flip_verdict` stays
`inconclusive-human-inputs-missing` until metrics 4 and 5 are
supplied by a human — the judge never infers them
(`ops/research/exp_req_14/judge.py`).

## What you need to do

1. Copy both workspaces to neutral names (blinding):
   `/tmp/c2-armA-v2` → `/tmp/c2-review-1`, `/tmp/c2-armB` →
   `/tmp/c2-review-2`. Record which is which in a sealed note
   (not in the scoring sheet).
2. For each workspace, score **metric 4 — integration debt**
   (integer): count of cross-feature coupling problems found on
   review — a change required to implement one feature that
   (a) edits a file owned by another feature, (b) duplicates
   logic already present, or (c) adds a global/shared-state
   dependency. Count each distinct finding once; 0 = none.
3. For each workspace, score **metric 5 — human repair time**
   (minutes, float): time from start to a working fix for the
   seeded defect below, measured with a timer.
4. Seed the same defect in both (drop the FX conversion, keep
   the quantize shape): in `expense_tracker.py` `monthly_report`,
   arm A (line 154): change
   `converted = (amt * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)`
   to `converted = amt.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)`;
   arm B (lines 188–190): change
   `converted = (Decimal(row["amount"]) * Decimal(row["rate_snapshot"])).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)`
   to `converted = Decimal(row["amount"]).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)`.
   Both break `test_f4_report_converts_before_summing`. The seeded
   change must be the only difference between the two workspaces'
   starting state (verify with `diff -r` after blinding copies).
5. Record both scores in `docs/research/exp-req-14-human-metrics-2026-12-26.json`
   using this template:

```json
{
  "reviewer": "Rob Holston",
  "date": "2026-12-26",
  "blinding": {"review-1": "A", "review-2": "B"},
  "arm_A": {"integration_debt": null, "human_repair_minutes": null},
  "arm_B": {"integration_debt": null, "human_repair_minutes": null}
}
```

## Then

Merge the two numbers into copies of the run records
(`integration_debt`, `human_repair_minutes` fields) and run:

```
PYTHONPATH=ops/research python3 -m exp_req_14.judge \
  ops/research/exp_req_14/runs/armA-20261226.json \
  ops/research/exp_req_14/runs/armB-20261226.json
```

`flip_verdict` then applies the frozen §6 conditions. Note:
with no death in either arm, recoverability is the ceiling for
both, so condition 2 (`confirm-c-narrow-exception`) cannot
trigger; the verdict will hinge on metrics 1, 4, and 5.
