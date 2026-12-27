# EXP REQ 14 C2 v2 — blinded-workspace defect verification (2026-12-27)

Closes the one unverified prediction in
`exp-req-14-c2-v2-verdict-prep-2026-12-26.md`: whether the
seeded FX-dropping defect actually breaks
`test_f4_report_converts_before_summing` in the blinded
copies. Source inspection predicted yes; this runs the suite.

## Result (2026-12-27, `python3 -m pytest test_acceptance.py -q`)

- `/tmp/c2-review-1` — **1 failed, 4 passed**:
  `test_f4_report_converts_before_summing` (assertion at
  `test_acceptance.py:91`). Defect at `expense_tracker.py:154`
  (`converted = amt.quantize(...)`, no FX multiplication).
- `/tmp/c2-review-2` — **1 failed, 4 passed**: same test.
  Defect at `expense_tracker.py:188-190`
  (`Decimal(row["amount"]).quantize(...)`, no conversion).

Both arms carry the seeded defect, so human-repair metric 5
is a real timed repair in both workspaces — neither is
already green (metric 5 is 0.0 only for an already-green
workspace; neither qualifies). No other acceptance test
fails in either copy, so the repair is scoped to the
`monthly_report` FX conversion.

Still blocked on the human metrics themselves (debt count,
repair minutes) — `merge_human_metrics.py` + the decision-tree
packet (`1ffdb4b`) are ready to consume them.
