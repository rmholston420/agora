# ADR-0072 — Live run-summary view (non-terminal runs) (G6)

**Status:** Accepted (2026-11-28, operator standing goal: full audit → fill gaps, implemented live-verified).

**Context**
The audit (runtime findings) flagged G6 as a LOW severity / LOW cost gap:
`GET /api/runs/{id}/summary` raised `503 resource_unavailable` for every
non-terminal run ("run has not reached a terminal state"). The endpoint's
job (§16.2/§19.2) is a resource/failure/GPU/outcome summary — and it already
computed everything from *current* rows: `run.spent`/`run.reserved` (live
token accrual), the GPU window over `started_at → run.ended_at or now()`,
and per-attempt failure tallies. Only the terminal-state guard blocked a
live view. Operators watching an in-flight run from the GUI therefore had
no way to see budget burn, GPU peaks, or accumulating failures until the
run closed — exactly the monitoring the spec section describes.

**Decision**
Make the summary a **live monitoring view for any run state**:

- Remove the `503` terminal-state guard in `run_summary` (`api/rooms.py`).
- Add a `final: bool` field to the response: `true` when the run is in a
  terminal state (`completed`/`failed`), `false` while it is still running.
  The summary is *partial* for non-terminal runs by nature (spent/peak
  values keep accruing); `final` tells clients exactly that.
- 404 for unknown runs is unchanged. The `synthesis` endpoint is unchanged
  (it still 503s while the run has no closure — that is a *different*
  contract: synthesis content genuinely does not exist until the run
  closes, and ADR-0069 already reconciles the terminal cases).

This is a contract relaxation, not a tightening: any client that was
receiving 200s (terminal runs) still gets the same body plus a `final`
key; the only behavior change is 503 → 200+`final:false` for in-flight
runs, which is the gap the audit reported.

**Consequences**
- GUI run views can now poll the summary during a run and show live
  budget/GPU/failure numbers (the frontend reads the same endpoint).
- `final:false` responses must not be treated as authoritative totals by
  downstream tooling (e.g. export jobs) — the flag is the signal.
- Tests: `test_api.py::test_run_summary_and_synthesis_pending` now asserts
  200 + `final:false` (synthesis still 503s — separate contract);
  `test_gpu_t72.py::test_run_summary_live_while_non_terminal` asserts 200
  + `final:false`; the terminal-run test additionally asserts
  `final:true`. 47/47 pass across the three affected files.

**Evidence (live, real API on :8400 against the podman dev DB)**
- Terminal run `19c37aba-…` → `HTTP 200`, `final=true`, `state=completed`.
- Seeded transient active run (cloned row, `state='active'`, deleted
  after) → `HTTP 200`, `final=false`, `state=active`.
- ruff + mypy clean on `api/rooms.py`.

**Verification**
- [x] Terminal run → 200 + `final:true` (live)
- [x] Active run → 200 + `final:false` (live, seeded+cleaned)
- [x] Synthesis contract unchanged (503 while pending) — test green
- [x] 47/47 across test_api.py + test_gpu_t72.py + test_openapi_contract.py
- [x] ruff / mypy clean
