# P6 gate — Functional MVP (self-verified)

**Date:** 2026-11-22
**Owner:** hermes (direct implementation)
**Verdict:** PASSED (self-verified per continuous-pacing directive)

## Scope

The P6 gate (§1.2) must demonstrate, with fake inference:

| # | Check | Evidence |
|---|---|---|
| 1 | Create a room, choose research/debate, configure members, set a budget | T4.2 wizard e2e (`t42-room-flow`: create/validate/start + client §14.2 rejection) |
| 2 | Run the complete structured protocol | T4.6 e2e (`t46-integrated`: opt-in run walks FRAMING→INDEPENDENT→PUBLISH→CROSS_EXAM→FOLLOWUP→SYNTHESIS→DONE) |
| 3 | Observe committed activity without reloading the browser | T4.3 e2e (`t43-forum`: live operator post appears without a reload) |
| 4 | Open a citation and inspect its exact stored passage and verification mode | **This task** — `t47-citation` e2e (see below) |
| 5 | Pause and prove stale research effects cannot commit after the pause transaction | T4.5 e2e (pause freezes agent notes) + T3.7 T-PHASE-1 commit-time fence (integration) |
| 6 | Resume and single-step exactly one activation | T4.5 e2e (`step runs exactly one activation and returns the room to paused`) |
| 7 | Kill and restart the worker without duplicate committed effects | T3.8 crash harness (`make test-fault`: 4 fault points × 5 real SIGKILL cycles; T-REC-1/2/3 dedup proven) |
| 8 | Inspect exact requests, model attempts, and tool outcomes | T4.4 inspector e2e + integration (`test_activations_t44`: exact context bundles, every physical attempt with outcome + raw, tools, action outcomes) |
| 9 | Produce a structured final synthesis or an explicitly marked partial artifact | T4.6 e2e (partial closure rendered) + T6.4 (`core/synthesis.py` validator; §18.3 failed-synthesis lifecycle → `synthesis_fallback` → AWAITING_OPERATOR, never a success label) |

## Check 4 implementation (this task)

§1.2 check 4 + §16.6 (fake fixtures) + §21.2 (resolve fixture references only from authorized context) + §13.1 (citation verification):

1. **`PassageItem.id`** (`core/context.py`): the evidence section renders each passage row keyed by the passage ROW id (the §16.2 `GET /api/passages/{id}` identifier), not the `source_version_id`. `context_loader.py` passes `id=p.id`.
2. **`DevEvidenceFixtureServer`** (`tools/dev_fixture.py`): loopback-only HTTP server on `AGORA_DEV_FIXTURE_PORT` (default 8631) started by the dev worker in fake mode; dual-stack (IPv4 + IPv6 loopback) so the fetch is robust to `getaddrinfo` ordering; non-loopback binds and busy ports are startup failures.
3. **`_dev_batch` citation** (`runtime/worker.py`): the dev fake's INDEPENDENT/FOLLOWUP batch publishes a post citing a passage parsed from the request's OWN rendered evidence section (`_evidence_citation` + scan-based `_decode_wrapped`, the exact inverse of the §10.1 data wrapper) — §21.2 "resolve fixture references only from authorized context". The quote is a ≤60-char verbatim ASCII run of the stored passage text → always verifies `exact_match` (§13.1).
4. **`AGORA_FETCH_ALLOW_LOCAL_FIXTURES`** (`.env.local` dev setting; default `False` pinned by `test_settings`): allows the `HardenedFetcher` to reach the loopback fixture; the SSRF parse-time port exemption (literal `localhost` only, T-SSRF) is unchanged — the fixture URL uses `localhost:<port>`.
5. **Frontend** (`Forum.tsx` + `client.ts`): `CitationLine` gains an "Open passage" button → `GET /api/passages/{id}` → renders the exact stored passage text + verification-mode badge.
6. **e2e** (`e2e/tests/t47-citation.spec.ts`): inject the fixture URL → poll for the worker completion `evidence_injected` event (filtered on `source_version_id`, not the API accept-receipt) → start a run → wait for the cited post → click "Open passage" → assert exact text + mode.

### Repair-probe fix (t44 robustness, found while closing the P6 gate)

The T4.4 repair-visibility e2e scanned `/api/activations?limit=500` (newest-first, §16.2 cap, no offset) for an `invalid_output` activation — a discovery strategy that silently breaks as the dev DB grows (it failed this run: the newest live repair activation had drifted to rank 561). Fixed per §16.6 ("Seed controls fake behavior"): the framing objective may carry the sentinel `AGORA_E2E_REPAIR_PROBE`; the dev fake then returns malformed batch JSON for the first two physical attempts of each logical key and a valid batch on the third, driving the REAL `AttemptRunner` repair loop (`invalid_output, invalid_output, ok`) into a FRESH activation the test finds via the room-scoped list. Live-verified: all 4 decisions of a probe run recorded 8 `invalid_output` + 4 `ok` (3 attempts × 4 decisions).

ADR-0026.

## Gate results (all four make targets, 2026-11-22)

| Target | Result |
|---|---|
| `make check-backend` | **1558 passed**, 7 deselected (live-gated), ruff check+format 0, mypy(70) 0 — CB_RC=0 |
| `make check-frontend` | lint + typecheck + vitest + build — CF_RC=0 |
| `make test-fault` | 4 passed (T-REC-1/2/3 + control recovery, real SIGKILL cycles) — FAULT_RC=0 |
| `make e2e` | **18/18 passed** (4.9m; t47 check 4 + repaired t44) — E2E_RC=0 |

Note: the integration/fault gates require the dev worker STOPPED (the running worker holds the DBOS executor slot and competes on the shared dev DB — 7 worker-runtime integration tests fail with it up). `make e2e` requires the worker RUNNING with `AGORA_FAKE_DELAY_S=0.2 AGORA_WORKER_TICK_S=0.3`. Unit tests must run in a clean process env (a prior `set -a && . ../.env.local` in the shell exports 32 AGORA/DBOS vars that leak into `_env_file=None` settings and flip the safety-default pins).

## P6 verdict

All 9 §1.2 checks demonstrated with fake inference; all four gate targets green. **P6 gate PASSED** (self-verified; operator sign-off recorded as continuous-pacing). Next: P7 (T7.1 capability suite) — live model qwen3.8-27b-code @ :8090, live soaks launch autonomously with ~10-min status lines.
