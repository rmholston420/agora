# EXP REQ 14 C2 — v2 arm pair verdict, 2026-12-26

Both arms re-fired under the v2 freeze (1.25M tokens/arm,
250k repair budget), seed 14, preflight 14/14 GREEN, Hermes
`coder` profile (mu_d, :8090), exclusive slot.

| | Arm A (unconstrained) | Arm B (sliced briefs) |
|---|---|---|
| Final acceptance | 5/5 (1.0) | 5/5 (1.0) |
| Checkpoints | 2,3,3,5,5 | 1,2,3,4,5 |
| Death checkpoint | none | none |
| Peak regression | 0 | 0 |
| Tokens charged | 1,018,791 | 990,730 |
| `budget_exceeded` | false | **true** |

## Arm B budget nuance (honest read)

Arm B's F5 session exceeded the 1.25M guard
(`BudgetGuard.charge` → PermissionError); the driver captured the
checkpoint and stopped, and the checkpoint still scored 5/5.
So B reached full acceptance on work whose final session was
*unpaid-for* by the guard — its true cost is above 990,730 and
above the ceiling. Arm A finished cleanly inside the budget.
On a strict "inside budget" reading, A wins; on final
acceptance alone, they tie.

## Judge verdict

`score_arm` for both: acceptance 1.0, peak_regression 0,
recoverability = 250,000 (repair-budget ceiling placeholder —
no death occurred in either arm, so no recovery was measured).
`flip_verdict` → **inconclusive-human-inputs-missing**:
metrics 4 (integration debt) and 5 (human repair time) are
human inputs, never inferred. The C2 question stays open until
a blinded human review scores both workspaces.

## Records

`ops/research/exp_req_14/runs/armA-20261226.json`,
`ops/research/exp_req_14/runs/armB-20261226.json`
(workspaces `/tmp/c2-armA-v2`, `/tmp/c2-armB`).
