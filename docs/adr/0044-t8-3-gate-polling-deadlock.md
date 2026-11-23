# ADR-0044: T8.3 live-debate defect — inference-gate polling acquirer self-deadlocks the gate

**Status:** ACCEPTED
**Date:** 2026-11-23
**Fixes:** one defect surfaced by the first live **debate** run on the packaged
stack (01a20a09, typed-decision agent harnesses, `qwen3.8-27b-code @ :8090`
single slot + real SearXNG). Bug fix to existing normative behavior — no spec
boundary lifted, no new route/tool/action added.

## Context

The live debate run closed `synthesis_complete` with **0 claims and 0
synthesis_artifacts** — the ADR-0043 degenerate-completion signature — and the
activation audit showed **2 of 4 agents dead on the inference gate**, each
holding its slot for **exactly 3600s** (20:11:43→21:11:43 and
21:12:01→22:12:02 UTC, `GateTimeoutError: inference gate: no slot freed
within 3600.0s (1 slot)`).

A single model call cannot explain that: the gateway's httpx client carries a
**180s** timeout, and the run's model calls were small (≈4.8k total tokens,
seconds each). The hour-long hold had no model-side cause — it was in the gate
itself.

### The bug

`InferenceGate.acquire()` wrapped its **entire polling loop** in
`async with self._lock`, while `release()` also acquires the same lock:

1. activation A acquires slot 0 (the only slot, `AGORA_GLOBAL_INFERENCE_SLOTS=1`)
   and dispatches a normal ~seconds-long model call;
2. activation B starts polling for the slot — and, from its first poll,
   **holds `self._lock` for the rest of its polling lifetime** (up to the
   3600s bound);
3. A's call finishes; A's `finally: release()` blocks on `self._lock` — so the
   `pg_advisory_unlock` **never executes while B is polling**;
4. B's in-process `_held` set also still lists slot 0 (A cannot clear it), so
   B's poll loop can never observe the slot as free either;
5. B burns the full acquire bound → `GateTimeoutError` → "workflow dead"
   exactly 3600s after it started polling;
6. B's exit releases `self._lock`; the long-blocked `release()` finally runs —
   which is precisely why the slot became free ~4s after the dead activation's
   timestamp (the next dispatch acquired at 21:11:47).

The trigger is structural, not load-dependent: **any two overlapping dispatches
under single-slot capacity** — i.e. every concurrent phase of every live
debate/research run against a 1-slot `:8090`. It is also the unifying cause of
the 2 dead activations in the T8.2 verification run (01a2083a: 3 concurrent
activations) that ADR-0043 had attributed to contention headroom. Raising the
bound (600s→3600s) only made the deadlock *longer* and the dead activation
*more expensive*.

## Decision

`InferenceGate.acquire()` now holds `self._lock` only for the **per-poll
try-lock + `_held.add` pair**; the deadline check and the `asyncio.sleep`
occur **outside** the lock:

```python
while True:
    async with self._lock:
        conn = await self._ensure_conn()
        for i in range(self._slots):
            if i in self._held:
                continue
            key = self._key_for(i)
            got = await conn.fetchval("SELECT pg_try_advisory_lock($1::bigint)", key)
            if got:
                self._held.add(i)
                return i
    if time.monotonic() >= deadline:
        raise GateTimeoutError(...)
    await asyncio.sleep(0.05)
```

The lock's remaining invariants are unchanged: it still serializes the
try-lock + in-process double-count guard (`_held`) and the connection
(re)open. With the wait outside the lock, a concurrent `release()` can acquire
the lock at every poll boundary, execute the advisory unlock, clear `_held`,
and the polling acquirer observes the freed slot on its next iteration.

No API change: `acquire()`/`release()` signatures, `GateTimeoutError`, the
`timeout_s=None` → configured-bound sentinel (ADR-0043 fix 3), and the
advisory-key scheme are all untouched. The 3600s bound remains meaningful: it
now bounds a *real* wait behind a genuinely busy slot, not a self-deadlock.

## Consequences

- **Every live multi-activation run under single-slot capacity is protected.**
  A 27B completion can no longer starve a sibling activation for 3600s when it
  finished in seconds; the second dispatch now inherits the slot at the next
  poll after release.
- **Behavioral, not structural:** no new route, tool, action type, or OpenAPI
  schema; the §16.2 contract (`test_no_off_table_routes`) is untouched.
- **Fairness note:** the packaged image still runs the pre-fix gate; the fix
  applies from the next image rebuild (tracked as a post-commit ops step).
  The debate's own result (2/4 agents gate-dead, 0 claims/artifacts) stands as
  evidence for the bug, not as a model-quality verdict.
- **Residual risk, accepted:** two activations can still overlap on a *genuine*
  long generation — that is the slot's purpose, now bounded honestly by the
  operator-configurable acquire bound instead of by a deadlock.
- The T8.2 bound (3600s) is retained: with the deadlock gone, it is headroom
  for real queuing behind slow generations, not a deadlock timer.

## Tests (targeted, no mocks where a real seam exists)

- `tests/unit/test_gate_concurrent_release_t83.py` (2, new):
  - `test_release_unblocks_polling_acquirer` — the exact live shape, pure unit
    test with a fake dedicated connection (same injection seam the T8.2 test
    uses): holder A takes the one slot, poller B starts 30ms later, A releases
    at 100ms; B must inherit the slot **promptly** (3s assertion window vs the
    5s configured bound — the buggy lock scope burns the whole bound and
    `pytest.fail`s). RED before the fix, GREEN after.
  - `test_two_successive_releases_do_not_deadlock` — 10 rapid
    acquire/release cycles across two workers on one slot must complete (5s
    bound each) and leave the gate with no held slots; a final acquire must
    not hit the timeout path.
- Regression net: `tests/unit/test_gate_timeout_t82.py` 4/4 unchanged
  (configured bound, sentinel, override, busy-connection timeout),
  `tests/integration/test_runtime_t36.py` 9/9 (T-SLOT real-Postgres gate
  behavior), full canonical suite green.
- GATE: ruff check + format clean (2 touched files), canonical mypy clean
  (93 src files), unit + full canonical suite green.
