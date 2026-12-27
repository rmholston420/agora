# EXP REQ 20 Arm A preflight — 2026-12-27 (batch-11 #6)

`PYTHONPATH=backend/src:ops/research python3` (system python3 has no
`agora` package; backend `.venv` python works via the same path):

| Fault | Status | Detail |
|---|---|---|
| F3 stale epoch | PASS | stale epoch routes to terminal `rejected_epoch` |
| F5 duplicate completion | PASS | terminal state sticky; duplicate delivery rejected |
| F2 kill mid-step | PASS | kill=True, resumed=True, duplicates=0, terminals=1 |
| F6 kill mid-write | PASS | kill=True, resumed=True, duplicates=0, terminals=1 |
| F1 kill mid-claim | NOT RUN | needs DBOS `workflow_status` insert boundary |
| F4 DB failover mid-write | NOT RUN | needs Postgres restart injection |

`three_green_bar` over 3 consecutive runs: **True** for implemented
faults. F1/F4 stay NOT RUN by design — reported as such, never green.

Tests: `ops/research/exp_req_20/` — 12 passed (backend venv).

Remaining before an Arm A live fire: F1/F4 kill-injection at the
DBOS/Postgres boundary (designs: `exp-req-20-f1-f4-dbos-kill-
injection-design-2026-12-24.md`, `exp-req-20-f1-f4-barrier-hook-
design-2026-12-24.md`). Journal-level F2/F6 already pass.
