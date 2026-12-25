# EXP REQ 14 C2 battery — re-freeze v2 (2026-12-24)

Supersedes the budget ceiling of
`14-c2-battery-spec-frozen-2026-12-23.md` (SHA-256
`9fd9dfc3f4685e0c735dca3ec19e59be7218089ef77d0c5f9032ec64febce026`,
untouched). Everything else in the v1 frozen spec stands: 5 features
F1–F5 (F3 cross-cutting exception), arm A unconstrained / arm B
sliced, checkpoint scoring, judge §6.

## Change (only this)

- `TOKEN_BUDGET_PER_ARM`: 250,000 → **1,250,000**
- `REPAIR_BUDGET_TOKENS`: 50,000 → **250,000**

## Why

Both live arms under the v1 ceiling budget-exceeded at feature 2
(2/5): arm A-r2 F1 232,229 tokens then F2 session 237,032 refused;
arm B F1 132,048 then F2 199,242 refused (real `--usage-file`
accounting). Per-feature cost ~130k–240k, so the v1 ceiling measured
budget exhaustion, not slicing. See
`exp-req-14-c2-budget-resize-study-2026-12-24.md`.

## Code

`ops/research/exp_req_14/battery.py` constants bumped to match this
document. v1 run records (`armA-20261224.json`, `armB-20261224.json`,
`armA-r2-20261224.json`) remain scored against v1 — they are the
evidence for this re-freeze, not v2 results.

## Fire gate

Pre-flight 12/12 from the repo root, exclusive :8090, randomized arm
order, human metrics 4–5 collected blinded afterwards.
