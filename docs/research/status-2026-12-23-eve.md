# Agora current state — 2026-12-23 (20:43 EST)

Supersedes `docs/research/status-2026-12-23.md` (02:30 EST snapshot)
and `docs/STATUS.md` (historical T-series record; bannered
2026-12-23). Plan: `docs/research/agora-audit-and-implementation-plan-2026-12-23.md`.
Point-in-time; git log is authoritative for what lands after it.
HEAD `7378d32`.

## Phase status

- **Phase 0 — DONE** (`92ea951` + hygiene `c5d01fe`). CI green
  (run 51276113860). Unit 2264 / integration 927 / frontend 395.
- **Phase 1 — IN FLIGHT.**
  - EXP REQ 01 full series **DONE** (`d9d8a0c`): 60/60, fail=0.
    Floor 1 verdict agreement 18/30 = 60% **FAIL** (≥80%); Floors
    2 (grade drift) and 3 (coverage 105%) PASS. Thin not
    cost-justified — pre-registered, no re-scoping.
  - EXP REQ 02 burn `20261223-burn1`: **15/30** at 20:43 EST
    (cell `07-default`); ~3h left. Seat-brief injection live
    (`c8b4a66` + smoke fixes). Scorer ready (`2ecc2d1`):
    charter verbatim survival + paraphrase `content_overlap`
    diagnostic — banked-cell smoke 0/9 verbatim, 2 cells at
    0.88–0.92 overlap (paraphrase candidates for adjudication).
  - Bolt-alternatives evaluation **DONE**: no better small thinking
    model in round-3 data; keep Bolt on `:8092`. Report
    `~/cpubench/bolt-alternatives-eval-2026-12-23.md` (on disk).
  - retry5 staged (downloads ok, triage purged) — unfired; it sets
    `BENCH_STOP_8092=1`.
- **Phase 2 — groundwork done.** EXP REQ 08 trigger redefined on
  harness telemetry (`4af3e25`); Leg 2 design pending (item 5 of
  this session). EXP REQ 14: agent = Hermes, metric-5 evaluator =
  Rob Holston, C2 frozen (`dc72d55`); zero-GPU harness core built.
- **Phase 3 — cores built.** EXP REQ 04 Phase 1.5 (`c7f5fef`) +
  real :8095 embedder / :8090 judge defaults (`7378d32`);
  EXP REQ 10 scope tracker (`a5c9377`); EXP REQ 20 Arm A
  (`efd6eaa`). Fire-time runners still open.
- **Phase 4 — open.** F6 soak (operator call; flag off), r4 pool,
  paper sync.

## Operator self-management (all built, pushed, hermetically green)

Native endpoints in `backend/src/agora/api/operator.py`, backed by
`backend/src/agora/services/operator_*.py`:

- `GET /api/operator/preflight` (`179633a`) — 9/9.
- `GET /api/operator/backlog` (`00bb9c1`) — drain pre-check.
- `POST /api/operator/drain` (`63d4bd4`) — dry-run-first,
  confirm-gated; combined gate 16 passed.
- `POST/GET/stop /api/operator/debate/{id}` (`19f1a83`, `ec9f153`)
  — fail-closed gate chain (preflight → backlog → PVID →
  seat_enforce → brief → arm ceilings), driver baked into the
  image at `/tmp/`, process-group kill on stop. 11/11.

**None of the four is in the packaged stack yet** — rebuild held
until the EXP REQ 02 burn lands, then live-verify each.

## Burn-gated queue

1. Burn lands → score all 30 cells with `exp_req_02_score.py`
   (raw verbatim counts first; overlap ≥0.5 flagged for
   adjudication).
2. Rebuild packaged stack with live levers exported; verify
   preflight/backlog/drain/debate-launch against it.
3. retry5 (CPU; stops `:8092`) or F6 soak decision.
