# EXP REQ 09 / 11 / 12 — human-panel scoping (2026-12-23)

Status: **no scope docs existed before this note.** All three
are Class C (human-dependent) experiments — no GPU/CPU burn
can substitute for a human panel. The only honest deliverable
before a panel exists is a pilot design with an n=1 directional
ceiling. Do not fire these as automated experiments.

| Row | Experiment | Verdict under test |
|---|---|---|
| 09 | A/B/A/B oversight-task study | Claim-centered spine + non-coercive schema |
| 11 | CMCU-B usability battery | Layered progressive disclosure + expert views |
| 12 | 3-arm preference-scope UX battery | Tiered preference-scope governance + undo first-class |

## Why A/B/A/B for 09 (and not plain A/B)

Oversight tasks have strong order effects (learned schema
fluency carries across arms). A/B/A/B (each participant sees
both arms twice, order counterbalanced) separates the arm
effect from the practice effect. Plain A/B would confound
"claim-centered is better" with "second exposure is easier."

## Pilot design (all three rows)

- **n=1 directional pilot** per row, run by the operator
  themselves, timed, with think-aloud notes. Purpose: catch
  broken tasks, unusable UI flows, and rubric dead zones —
  not to estimate an effect.
- **Panel requirement:** n≥8 for 09/11, n≥6 per arm for 12
  (3-arm). Below that, report direction only, never rates.
- **Pre-register:** primary metric (09: oversight-task
  completion time + missed-claim rate; 11: task success
  rate + disclosure-level confusion events; 12: preference
  override rate + undo usage rate), flip rule, and the
  exclusion criteria — before the first panel participant.
- **Confounds to control:** prior familiarity with the
  platform (record it), task difficulty (same task set
  across arms, counterbalanced order), and judge identity
  (judge ≠ arm designer).

## What blocks these

No human panel is scheduled. These rows sit behind the
automated EXP REQs (01, 02, 04, 07, 08, 13, 14, 16, 20)
in priority: they cannot be accelerated by compute, only
by recruiting participants. The pilot designs above are
the cheapest useful next step and are zero-GPU.
