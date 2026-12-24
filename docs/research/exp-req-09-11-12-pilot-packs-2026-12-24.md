# EXP REQ 09 / 11 / 12 — pilot packs (2026-12-24)

Companion to `exp-req-09-11-12-human-panel-scope-2026-12-23.md`.
Pilot = n=1 directional, run by the operator, timed, think-aloud.
Purpose: catch broken tasks, unusable flows, rubric dead zones.
Not effect estimates. Panel gates unchanged (09/11 n≥8, 12 n≥6/arm).

Common rules: same task set in every arm, counterbalanced order;
record prior platform familiarity; judge ≠ arm designer; record
every metric from `pilot.py`'s run-record schema.

## EXP REQ 09 — A/B/A/B oversight tasks

- Arms: A = claim-centered spine + non-coercive schema;
  B = status-first free-form notes. Order A,B,A,B or B,A,B,A.
- Task set (4 tasks, same claims each arm):
  1. Find the claim with no supporting evidence.
  2. Identify the claim whose evidence was retracted after grading.
  3. Decide whether a dissenting grade is a claim error or a
     framing error; record the reasoning.
  4. Write a one-paragraph oversight summary naming the top risk.
- Primary metrics (pre-registered): completion time (s/task),
  missed-claim rate (missed / present), schema-completion rate.
- Flip rule (pilot-directional only): if A beats B on both time
  and missed-claim rate in ≥3 of 4 tasks, proceed to panel;
  otherwise redesign before recruiting.

## EXP REQ 11 — CMCU-B usability battery

- Arms: layered progressive disclosure + expert views vs flat
  single-level detail.
- Task set (4 tasks):
  1. From a room list, open the most recent completed run.
  2. From the run, reach its synthesis without scrolling past
     3 screens.
  3. Find the budget-exhaustion event for a run.
  4. Switch to expert view and locate the raw activation log.
- Primary metrics: task success rate, disclosure-level confusion
  events (count), time to first relevant content.
- Flip rule: disclosure arm must not lose any task vs flat arm
  at n=1; losses go to a redesign list before panel.

## EXP REQ 12 — 3-arm preference-scope UX battery

- Arms: (1) tiered scope + undo first-class, (2) global-only
  preferences, (3) per-room only.
- Task set (3 tasks, each performed twice — set then undo):
  1. Set "prefer concise syntheses" for one room only.
  2. Change the default model for new rooms.
  3. Undo the change from task 1 without losing task 2.
- Primary metrics: preference override rate (correct scope on
  first attempt), undo usage rate, undo success rate.
- Flip rule: arm 1 must show undo success = 3/3 at n=1;
  otherwise the undo-first-class claim is not supported at
  pilot scale.

## Scorer

`ops/research/exp_req_09_11_12/pilot.py` computes the summary
metrics from a run-record JSON (one record per participant ×
task × arm). Human-judged fields (confusion events, undo
success) are inputs, never inferred. Panel gates are enforced
in code: summaries below n thresholds are labelled DIRECTIONAL.
