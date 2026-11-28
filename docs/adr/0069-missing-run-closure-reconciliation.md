# ADR-0069 — Missing run-closure reconciliation (§15.4 graceful-stop closure gap)

**Status:** Accepted (2026-11-28, operator standing goal: full audit → fill
gaps → improvements, implemented live-verified).

**Context:**

A graceful stop (§15.4) must "preserve partial work" and, when inference is
exhausted, "create deterministic partial output. Stop is not equivalent to
kill." That partial output is the persisted `RunClosure` (the §18.1 gap
report), whose read surface is `GET /api/runs/{id}/synthesis` (rooms.py
`run_synthesis`): **200** once a `run_closures` row exists, **503
`resource_unavailable`** while none has.

The closure is normally written by the phase-exit driver
(`phase_exit._close` → `ProtocolCoordinator.persist_closure`), but that driver
ONLY scans `Run.state == active` runs. A room an operator has just stopped is
`completed` + detached, so it is never seen again. The base-mode stop path
(`commands.apply_stop`) marks the run `completed`
(`stop_reason = "operator_stop"`) but writes no `RunClosure` row of its own.
Net effect: **an operator-stopped research run's
`GET /api/runs/{id}/synthesis` 503s forever** — no deterministic partial
output. This is the ADR-0043 "green state, no work done" class: the run state
reads healthy (`completed`) but the read surface that should carry its partial
result is dead.

The audit (Part 1, `01-api-surface.md` **G2**, HIGH) confirmed this live:
93 `completed` + `operator_stop` runs in the dev DB had no `run_closures` row.

**Decision:**

A per-tick worker reconciler (`reconcile_missing_closures`, §9.5 step 2d)
closes the gap the house way (ADR-0067/0068 pattern): every tick, `completed`
runs whose `stop_reason` is `operator_stop` and which have **no**
`run_closures` row get one persisted through the real
`ProtocolCoordinator.gap_report_input` + `persist_closure` path (the same
deterministic §18.1 report the phase-exit driver builds — never a fixture,
never a fabricated "supported" finding).

**Scope is deliberately `operator_stop` ONLY — the §15.4 graceful stop.** The
other terminal runs missing a closure are out of scope by design:
* §15.5 kills / hard failures ("request cancellation … record per-room
  results" — **not** "create deterministic partial output") and
* test-teardown rows (`test_isolation`, empty `stop_reason`) that were never
  real runs.

Backfilling all ~10k total orphans would fire a 10k-`run.closure` SSE flood
and write meaningless closures for test rows — semantically wrong, and not
what §15.4 / G2 require.

**Why a separate worker-tick pass, not an inline write in `apply_stop`:**
`persist_closure` routes through `MutationService.execute`, which takes
`SELECT … FOR UPDATE` on the room; `apply_stop` ALREADY runs inside the
command's own `execute` holding that same room lock. An inline call would
self-deadlock (outer session holds the lock, nested session blocks on it). A
separate pass runs in its own session with no held lock.

**Safety / idempotency:**
* `run_closures.run_id` carries a UNIQUE constraint (`uq_run_closure_one`)
  AND `persist_closure` uses the idempotent `effect_key =
  run:{run_id}:closure` — a closure is written exactly once, ever, at both the
  DB and effect level.
* The gap report is a pure function of authoritative state
  (`gap_report_input`): question from the frame, findings from the claim
  ledger with evidence/objection status, open questions, missing reviews.
* A tiny grace window (`AGORA_ACTIVATION_RECONCILE_GRACE_S`, anchored on
  `COALESCE(ended_at, created_at)`) is kept as a belt — a just-stopped run is
  not raced — though for an already-`completed` run no other path will ever
  write the closure (load-bearing is the unique constraint + effect key).
* Each run is contained individually: one bad run (a vanished room, a torn
  frame) logs and is skipped; it does not stop the pass. A transient DB error
  skips the pass, never the worker loop.

**Consequences:**
* `GET /api/runs/{id}/synthesis` returns 200 (deterministic partial output)
  for every operator graceful stop, on the worker's next tick — the §15.4
  "preserve partial work" contract is now actually satisfied for the base-mode
  stop path.
* One new per-tick pass (a single index-friendly `NOT EXISTS` query + one
  `persist_closure` per real orphan); negligible steady-state cost (zero
  candidates → the pass is a single count query).
* `worker.py` gains one contained block after the dangling-budgets pass.

**Verification (live, no mocks):**
* 5/5 integration tests (`test_reconcile_missing_closures.py`) against the
  dev DB: PERSIST / NOT-STOP / NONTERMINAL / GRACE / IDEMPOTENT.
* Lint + format + mypy clean on the new module + worker.
* **User-facing proof:** `GET /api/runs/{id}/synthesis` for a
  `completed`+`operator_stop` run → **HTTP 200** with the genuine §18.1 gap
  report (`partial: true`, Question / Method notes / Evidence gaps) —
  previously **503 forever**. Control: a `failed`/`failure` run with no
  closure → still **HTTP 503** (correctly out of scope).
* **Worker-tick proof:** the running dev worker logged
  `reconcile-closure: operator_stop_seen=1 closure_persisted=1` on its first
  tick and drained the dev DB `operator_stop` orphans **93 → 0**.
* No regression: 61 passed across the affected suites (missing-closures,
  dangling-budgets, detached, phase-exit, commands, protocol, controller).
