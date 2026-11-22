# P6 gate handoff — Functional MVP

**From:** hermes (direct implementation)
**Date:** 2026-11-22
**State:** P6 gate PASSED (self-verified, continuous-pacing directive). Working tree committed on `main`. Next: T7.1 (capability suite, P7).

## What shipped this session (check 4 + t44 robustness)

- **Check 4 (§1.2/§16.6/§21.2/§13.1):** `PassageItem.id` row keying in the evidence section; `DevEvidenceFixtureServer` (loopback dual-stack, :8631); `_dev_batch` cites from its OWN rendered evidence context (scan-based `_decode_wrapped` + `_plain_run` ≤60-char verbatim quote → `exact_match`); `AGORA_FETCH_ALLOW_LOCAL_FIXTURES` dev-only; FE "Open passage" panel (`getPassage` → exact text + mode badge); `t47-citation.spec.ts` e2e (18/18).
- **t44 repair probe (§16.6):** framing sentinel `AGORA_E2E_REPAIR_PROBE` → dev fake malformed×2 then valid → REAL `AttemptRunner` repair loop into a fresh in-window activation. The t44 repair-visibility e2e is now self-sufficient (previously broke on shared-DB drift: endpoint capped at 500, repair activations had drifted to rank 561).
- **Docs:** ADR-0026, task packet `docs/tasks/P6-gate.md`, STATUS.md P6 row → PASSED.

## Stack state at handoff

- Postgres :5435 (podman `agora-postgres`), Phoenix :6006, SearXNG :8889 all Up.
- API :8400 running (current code — restarted this session; the Nov-21 process was stale and did not create injection jobs).
- Frontend dev :8401 (proc_d2ff984e92c6).
- **Worker:** restarted with check-4 + repair-probe code (proc_7f2b54ede1cc, `AGORA_FAKE_DELAY_S=0.2 AGORA_WORKER_TICK_S=0.3`). Fixture :8631 dual-stack 200.
- Migration head: `i7d4e6f8a9c2` (T6.3), applied.

## Rules for the next task (P7)

1. **Gate ordering:** integration/fault gates need the worker STOPPED; e2e needs it RUNNING with the fake-delay env. Restart recipe: kill by `pgrep -af "agora\.runtime\.worker"` PID (never `pkill -f` — self-kill), launch with `terminal(background=true)` — foreground `exec` of a server always dies on the tool timeout.
2. **Clean process env for unit tests:** this terminal session had 32 AGORA/DBOS vars exported (from `set -a && . ../.env.local`); unset them before unit runs or the `_env_file=None` safety-default pins fail.
3. **P7 = live inference** (qwen3.8-27b-code @ :8090, single 192k slot, sequential). Capability report, GPU telemetry, live soaks per §1.3. Launch soaks autonomously with ~10-min status lines.
4. **:8090 is a systemd user service** (`llama-server-8090.service`) — config changes = edit unit + daemon-reload + restart.
