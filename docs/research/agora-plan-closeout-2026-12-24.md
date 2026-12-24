# Agora audit-and-implementation plan — closeout (2026-12-24)

Execution of `docs/research/agora-audit-and-implementation-plan-2026-12-23.md`
in plan order: Phase 0 gates → Phase 1 lane-unblocking → Phase 2
EXP REQ 08 → Phase 3 harnesses → Phase 4 soak/closeout.

## Phase 0 — green gates: DONE

`make check` exits 0 from a dirty-env shell (hostile
`AGORA_SEARCH_PROVIDER=searxng`, `AGORA_SEARXNG_URL=http://searxng:8080`,
`AGORA_LIVE=1`, `AGORA_LIVE_DISPATCH=true`, bogus operator token):
backend unit + 948 integration tests and 433 frontend tests green.
Root causes fixed (commit `8be515b`):

- `GET /api/rooms/{id}/runs` (U05 completed-run reload) missing from
  both §16.2 OpenAPI contract allowlists.
- `test_operator_drain` / `test_operator_debate` assumed a fresh DB;
  the scratch DB is session-scoped and shared across integration
  files, so earlier files' queued activations / nonterminal runs
  broke drain counts and the `ready_for_burn` gate in full-suite
  runs. Fixtures now retire leftover queued/running activations to
  `failed` (deleting cascades through `context_bundles` into
  `model_calls`) and fail nonterminal runs. Drain fixture is
  module-scoped because its tests share one seed sequence.

## Phase 1 — lane-unblocking: DONE (retry5 in flight)

- `:8092` (Bolt) healthy; packaged stack and both SearXNG sidecars
  healthy; burn1 finished 2026-12-23 23:45 EST.
- retry4 banked (qwen3-8b triage record, 2026-12-23 00:50).
- retry5 launched as durable systemd user unit
  `cpubench-retry5.service` (2026-12-24 01:47 EST). `:8092` is
  paused by the harness's design (`BENCH_STOP_8092=1`) and restored
  at the end. Budget 14 h; four families: gemma-4-12b, ministral-3-14b,
  phi-4, qwen3-14b.

## Phase 2 — EXP REQ 08 Leg 1 trigger: FROZEN

`docs/research/exp-req-08-leg1-trigger-freeze-2026-12-24.md`
(commit `a8c83d3`): deterministic budget trigger — expansion fires at
the first of post_count ≥ 12 or total_tokens ≥ 600,000 (burn1
medians, n=20 valid cells; no cell hit the 5M ceiling, all ended on
the 12-activation cap). Embedding-proxy thresholds retired
permanently. Source-diversity saturation explicitly **not** frozen —
burn1 transcripts carry no structured citation telemetry.
`single_agent` arm recorded as structurally unfireable in
`open_forum` (1 seat < 3-member minimum), pending a single-seat room
mode. Telemetry reproducible via
`ops/research/exp-req-02/burn1_telemetry.py`.

## Phase 3 — harness builds: cores DONE, injection layers deferred

- EXP REQ 10 scope tracker (`ops/research/exp_req_10/`, P1/P2/P3
  policy engine, append-only event log, executed-write violations):
  7 tests green. Container harness deferred.
- EXP REQ 04 Phase 1.5 harness (`ops/research/exp_req_04/`): frozen
  3-task set, 2×2 arm matrix, rubric scorer, pre-declared flip
  verdict: 5 tests green. Model passes deferred to a `:8090` slot.
- EXP REQ 20 Arm A (`ops/research/exp_req_20/`): F3 stale-epoch and
  F5 duplicate-completion contract checks (I4/I3) + 3-consecutive-
  green bar: 4 tests green. F1/F2/F4/F6 (worker SIGKILL / DB
  failover injection) reported NOT RUN, never green.
- EXP REQ 14 C2 judge (`ops/research/exp_req_14/`): metrics 1–3 from
  run-record JSON, metrics 4–5 human inputs only, frozen §6 flip
  conditions: 5 tests green. Note recorded: recoverability is a
  token count (lower is better), so the confirm-c condition reads as
  unconstrained > 3× sliced cost.

## Phase 4 — soak/closeout

This record closes the plan's buildable work. Remaining gates are
burns, not builds, and are explicitly **not** authorised by this
closeout:

- EXP REQ 08 Leg 2 burn: gated on retry5 `_complete` records banked
  and `:8092` restored (harness restores it), plus
  `AGORA_DEBATE_DETACHED=1` per ADR-0084.
- EXP REQ 04 model passes: need an exclusive `:8090` slot.
- EXP REQ 20 F1/F2/F4/F6: need a kill-injection layer over the
  worker/Postgres pair.
- EXP REQ 10 container runs: need the podman agent harness.

Frontend U-items (U01–U26) were closed in the prior session segment
(last: U24 journeys, full vitest 433, commit chain ending at the
Phase 0 commit above).
