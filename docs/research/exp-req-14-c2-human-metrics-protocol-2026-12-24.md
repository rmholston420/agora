# EXP REQ 14 C2 — human metrics 4–5 collection protocol

Judge metrics 4 (integration debt) and 5 (human repair
minutes) are the only inputs that can flip a machine-tied
verdict, and they are currently uncollected — every live
pair so far returned `inconclusive-human-inputs-missing`.
This protocol makes them collectable without touching the
frozen battery or judge code.

## 4. Integration debt (per arm, one reviewer, blinded)

After the arm run ends, the reviewer (not the coder profile)
opens the workspace and answers, in writing, for each
feature F1–F5:

1. Is the feature's implementation self-contained, or does
   it reach into another feature's internals? (Y/N + file)
2. Would adding a new feature require editing this
   feature's code? (Y/N)
3. Is any shared helper duplicated instead of reused? (Y/N)

Debt score = count of Y answers across the 15 questions,
0–15. Record `integration_debt` as that integer in a JSON
sidecar next to the run record. Blinding: reviewer sees
`workspace` + acceptance suite only, no arm label, no
token totals.

## 5. Human repair minutes (per arm, timed)

1. Seed the workspace with the arm's final state and the
   acceptance suite. Start a timer.
2. The reviewer runs the suite, then repairs failures
   by hand (no model calls) until the suite is green or
   60 minutes elapse (cap recorded as 60).
3. Stop the timer. Record `human_repair_minutes` as a
   float. If the suite was already green, record 0.0
   (a real measurement, distinct from missing).

## Wiring

Add the two fields to the run record JSON (sidecar merged
at judge time, never edited into the raw driver record).
`score_arm` already reads them when present and returns
`None` when absent — no judge change needed. A pair is
judgeable only when both arms have both fields; partial
collection still reports `inconclusive-human-inputs-missing`
by design.

## Cost

~15–30 minutes of human time per arm. This is the only
remaining blocker to a C2 flip decision; the machine
metrics are tied (2/5, peak regression 0 for both arms).
