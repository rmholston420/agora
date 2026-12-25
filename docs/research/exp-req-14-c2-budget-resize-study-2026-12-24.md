# EXP REQ 14 C2 budget re-size study — 2026-12-24

## Question

Both corrected-pairing arms (A-r2, B) budget-exceeded at feature 2
under the frozen 250,000-token ceiling. Is the ceiling wrong, or is
per-feature cost simply above it?

## Evidence (live, real `--usage-file` accounting)

- Arm A-r2: F1 session 232,229 tokens; F2 session 237,032 refused
  (232,229 + 237,032 > 250,000). Final: 2/5 passing, `budget_exceeded`.
- Arm B: F1 session 132,048; F2 session 199,242 refused
  (132,048 + 199,242 > 250,000). Final: 2/5 passing, `budget_exceeded`.

Per-feature cost is ~130k–240k tokens for a single feature build on
`mu_d` via `hermes -p coder -z`. The frozen ceiling is therefore
below the cost of ONE feature for arm A and below two features for
arm B. The 250k ceiling measures budget exhaustion, not slicing.

## Re-size options (not applied — frozen spec stands)

| Ceiling | Expected outcome | Cost |
|---|---|---|
| 250,000 (frozen) | Both arms die at F2 (observed) | — |
| 500,000 | Both arms reach ~F3–F4; still likely exceed | 2× |
| 1,250,000 | Full 5-feature completion plausible (5 × ~200k) | 5× |
| 1,250,000 + repair 250,000 | Full completion + repair headroom | 5× + repair |

## Recommendation

Any re-run that wants to test slicing (the frozen hypothesis) needs a
ceiling ≥ 1,250,000 tokens/arm so both arms can complete the battery;
at 250k the arms are indistinguishable by construction. A re-size is a
spec change: it needs a new frozen spec version (the 2026-12-23 freeze
is SHA-pinned), a re-run of both arms under real accounting, and the
human metrics 4–5 protocol collected blinded. Do not silently edit
`battery.py` budgets.

## §23 v7 pre-arming (#7) — moot

§23 v7 is closed (pin `fa65921`, ADR-0089; closeout
`docs/research/v7-closeout-20261221-fa65921.md`). The Tavily-quota
partial (`out/v7/solo-r1.csv`) is already recorded as aborted in
`v7-waiting-period-notes.md`. No pre-arming remains.
