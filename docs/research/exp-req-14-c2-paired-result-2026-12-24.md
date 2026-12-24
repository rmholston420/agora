# EXP REQ 14 C2 — paired arm A / arm B result, 2026-12-24

Both arms live on `mu_d` (coder profile), acceptance suite only,
preflight 12/12 GREEN each.

- **Arm A (unconstrained):** 5 checkpoints, incremental
  F1→F5, final **5/5**, no death checkpoint. `tokens_spent:
  1324` is the pre-`--usage-file` chars/4 fallback — real token
  cost for arm A is **not recorded** (session ran before the
  usage-file fix). Do not use it for a token comparison.
- **Arm B (sliced, arm-differentiated briefs):** budget
  exhausted at the F3 session — F1 132,048 + F2 session
  refused at 199,242 (132,048 + 199,242 > 250,000 ceiling).
  Recorded as `budget_exceeded: true` with the post-session
  checkpoint captured (2/5 passing). F3–F5 never attempted.

Judge (machine metrics only): A acceptance **1.0**, peak
regression 0; B acceptance **0.4**, peak regression 0.
Verdict: **inconclusive-human-inputs-missing** — metrics 4
(integration debt) and 5 (human repair time) were never
collected for either arm and are not inferred.

Headline, honestly bounded: under the frozen 250k ceiling,
the sliced arm could not finish the battery while the
unconstrained arm completed it. Whether that is slicing
itself or per-session re-read overhead (each sliced session
re-prefills context; F2 alone cost 199k) is not separable
from this pair — arm A has no trustworthy token total.
A re-fire of arm A with `--usage-file` accounting is the
one clean follow-up before any flip decision.
