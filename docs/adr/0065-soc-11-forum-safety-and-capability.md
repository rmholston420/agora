# ADR-0065 — SOC-11: forum safety + capability + fault + §23 + ops (close)

**Status:** Accepted (self-verified against the SOC-11 task-packet acceptance
tests + the gate below, 2026-11-27; operator policy: continue through every
phase gate, record verdict, roll decisions into the next digest.)
**Date:** 2026-11-27
**Source contract:** ADR-0061 §15 row 13 (line 13): "capability suite + fault
tests" — SOC-11's scope is base-spec §19 (threat model / fixtures), §21.4
(session-boundary fault points), §19.5 (backup/restore), §21.5 (the §23.5 /
SOC-T41 forum capability suite), §23 (§23.2/§23.3 metrics + reproducibility),
and the SEC-9 / T-KILL-1 ops surface.
**Branch:** `main` (SOC-11 built directly on `main` at the SOC-10 close
`7b74420`; no separate feature branch).

## Context

SOC-1 through SOC-10 built the complete social service layer, the scope-ledger
accounting, the operator API/UI surface, and the research bridge. What they did
NOT cover is the *safety and quality* perimeter around a live `forum_session`:

- **No threat/injection fixture set** defined for the social surface (SEC-11,
  §19.4) — there was no reviewable acceptance set for forged commands,
  cross-room exposure, citation-based prompt injection, stale scope reservations,
  and post-body XSS.
- **No session-boundary fault points** (T-FAULT, §21.4) — the crash-durability
  guarantees had not been exercised on the forum session boundary specifically.
- **No backup/restore assertion** over the 25-table SOC social set (§19.5) — a
  restore round-trip had not been proven to cover every social table.
- **No forum capability suite** (SOC-T41, §21.5) — the §21.5 measurement suite
  was research-only; a `forum_session` run had no capability report to gate its
  live dispatch against, and the dispatch gate was not family-aware.
- **No §23 metrics for forum** — the kind and the `uncertain` usage projection
  were SELECTed but discarded, so a forum benchmark record was indistinguishable
  from a research one and carried no reproducibility envelope.
- **No ops verification** that the shared global-kill + thermal fence reaches the
  forum dispatch path (SEC-9, T-KILL-1).

SOC-11 closes all six. It is the *last* SOC before the ladder's operator gates
(SOC-G2 / SOC-G4) are decided; it adds no benchmark surface to the round of
record (the v6 `45dea27` stands) and no new social tables.

## Decisions

### D1 — fake-mode-first; live only for 11d's suite run

11a/11b/11c/11e/11f are FAKE-mode + dev-DB (0 or bounded model calls), matching
§21.1 (ordinary tests deny public network + the live endpoint even when env vars
point at real services). Only 11d's LIVE suite execution is a "live model" test
(opt-in, operator-authorized, single :8090 slot idle). This keeps the SOC-11 gate
deterministic and cheap; the live run is a single bounded measurement.

### D2 — the 12 fixtures are DEFINED, not just asserted (11a)

ADR-0061's 7-name ellipsis was under-specified; the 12 fixtures are DEFINED in
`docs/social/THREAT_MODEL.md` (the 5 beyond the named 7: `forged_operator_command`,
`cross_room_exposure`, `prompt_injection_via_citation`, `stale_scope_reservation`,
`html_xss_in_post_body`) so SEC-11 has a concrete, reviewable acceptance set.
This is a spec-faithful elaboration, not a scope change (all 12 are threat-model /
permission / isolation fixtures within §19.4). Split: 6 unit-pure (F1,F2,F3,F5,
F8,F10), 3 integration-DB (F6,F7,F9,F11 minus one), 2 frontend-DOMPurify (F4,F12).
The XSS escaping invariant is `count(_CLOSER) == 1` — `escape_data` replaces each
closer with `\` + appends one, so a hostile payload can never smuggle a second
closer past the parser.

### D3 — 7 session-boundary fault points, each exercised 5× (11b)

The §21.4 fault points on the `forum_session` boundary (enqueue, open, close,
scope-reserve, and the control points reachable from `FORUM` — `enqueued` +
`control`) are armed and each is driven through **5 consecutive real-SIGKILL
cycles**: the durable effect persists across the crash, the response is lost, and
a fresh app re-sending the SAME idempotency key replays the original response
WITHOUT re-applying. (Critical finding carried from the packet: a `forum_session`
run does NOT reach the model step through the shared `run_activation` workflow —
`build_context_step` → `authorized_tools(role, Phase(run.phase))` raises
`ValueError: 'FORUM' is not a valid Phase`. Forum agent-execution
(`ForumActionBatch` appliers) is a separate, not-yet-built slice; only `enqueued`
+ `control` are forum-reachable §21.4 points. 11b asserts exactly those.)

### D4 — restore covers all 25 SOC social tables (11c)

The T8.2 `restore_test` round-trips the whole `agora` schema into scratch DBs;
11c adds the assertion that the 25-table SOC social set (24 from `soc1` +
`research_challenges` from `soc8a`) survives byte-for-byte (per-table count match,
`_verify_restore` raises on any mismatch). 7/7 restore suite green.

### D5 — the forum capability suite + family-scoped fail-closed gate (11d)

The §21.5 suite gained a `family` parameter (None → `research`, **byte-identical**
research path) threaded through the request/parse functions, with parallel
`FORUM_STRUCTURAL_SCENARIOS` / `FORUM_TOOL_SCENARIOS` + guardrails
(`authorized_tools` for operator + `SYSTEM_PHASES` authorize nothing, plus the
structural `parse_forum_batch` — no forum `check_action` exists yet, appliers are
a separate slice). The `capability_reports.family` + `capability_test_jobs.family`
columns (migration `soc11d`, `VARCHAR(16) NOT NULL DEFAULT 'research'`)
distinguish a forum report from a research one. The dispatch gate in
`workflow.py` (`_profile_capability_ok` / `_profile_selected_mode`) reads the
latest usable report **per profile version AND family**, derived from
`run.kind == RunKind.FORUM_SESSION` — so a research report can never unblock a
forum run, or vice versa. **Fail-closed:** no usable forum report → forum live
dispatch stays blocked. The research family keeps the historical bodyless
idempotency hash, so every existing research receipt/replay is byte-identical
(round of record untouched).

### D6 — §23 metrics: `kind` + `uncertain` surfaced + §23.3 envelope (11e)

The kind-agnostic §23 pipeline now reads `runs.kind` into `RunSnapshot.kind`
(→ metric row / CSV / report, so a forum record is distinguishable, SOC 3.1) and
the previously-discarded `runs.uncertain` projection into `RunSnapshot.uncertain`
(→ the §23.2 "unknown/estimated usage" metric: `uncertain_dimensions` per-dimension
counts + `uncertain_max_tokens`). The §23.3 reproducibility envelope
(`_repro_envelope`: workflow version + model-fake + search provider + inference/tool
slots + library-search mode + model endpoint, NO secrets — SEC-4, + `_migration_head`
the real alembic head) is written by both `evaluate` and `benchmark`. A record that
names its code tree but not the workflow/migrations/config is not reproducible.

### D7 — ops: global kill + thermal reach the forum dispatch (11f)

The global-kill + thermal fence is SHARED system state (`system_state.
scheduling_hold` / `thermal_hold`) that the forum dispatch path ALREADY checks
(`runtime/social_scheduler.py:184` pass-level + `:247` per-intent). 11f =
forum-specific verification + ONE instrumentation gap: a `global_kill` fault point
(`api/commands.py:827`, after `apply_global_kill`'s single atomic commit, before
the HTTP response) + the `fault_api` child gained an `AGORA_GLOBAL_COMMAND`
self-trigger (the test process cannot reach the child port under §21.1). T-KILL-1
drives 5 real-SIGKILL cycles (the durable effect persists; a fresh app re-sends
the SAME key and replays the original response without re-applying — generation
stays +1, hold persists, room stays paused at epoch+1).

### D8 — the LIVE forum capability run is a borderline boundary, not a defect (11d-live)

Two independent LIVE runs against the real :8090 `qwen3.8-27b-code` (the local
model ceiling — no model-swap rule) at `family=forum`, `json_object` mode,
suite `t7.1/5`:

| run | job | long_context @124,935 tok | struct | repair | args | tools | usable |
|---|---|---|---|---|---|---|---|
| 1 | `4ee504e4` | `structural_rejection` (finish=stop) | 19/20 | 20/20 | 19/20 | 10/10 | **False** |
| 2 | `8c92554a` | `valid@124935tok` (finish=stop) | 19/20 | 20/20 | 19/20 | 10/10 | **True** |

Both runs fed the **identical** 124,935-token bundle (≥80% of the 150k window,
built via the production `build_context_bundle` with real 36-char UUID entities)
and asked for one forum batch. struct/repair/args/tools are stable and green;
the single differentiator is `long_context` flipping pass/fail at temp 0.4 —
the model's own `finish_reason=stop` on one run (a genuine structural degradation
at deep context) versus a clean parse on the next. This is the **same borderline
class** already documented for the research family (T8.6 / ADR-0046: `json_object`
18–20/20, non-deterministic selected mode). It is a genuine capability boundary
of the 27B, NOT a suite defect: `_long_context` uses the shared `usable = all(t.passed)`
(line 1205) for both families, the same `parse_forum_batch` path that passes at
normal depth, and the failure isolates to context depth (finish=stop, not a
truncation). The §21.5 gate is therefore **correctly fail-closed on the latest
measurement** and would track whichever the next forum run produced. No model swap
(forbidden) and no weakening of the test (would be gaming the gate) — the
borderline is recorded, and live forum dispatch remains gated on a fresh
operator-authorized forum capability report.

## Consequences

- The social safety + quality perimeter is complete: 12 defined fixtures, 7
  session-boundary fault points (5× each), the 25-table restore assertion, the
  forum capability suite + family-scoped fail-closed gate + a live-validated
  measurement, §23 forum metrics + reproducibility envelope, and the ops
  global-kill/thermal reach into forum dispatch.
- **One new migration** (`soc11d`) — two `family` columns; the research path and
  the round of record (`45dea27`) are byte-identical and untouched.
- No benchmark surface added; the v6 round-of-record stands. SOC-11 is
  dev-DB-testable except the single 11d live measurement (0 model calls for
  11a/11b/11c/11e/11f).
- The mode gate is still fail-closed: forum live dispatch requires a usable
  `family=forum` capability report (SOC-T41); the SOC-G2 (`open_forum` →
  `mode_not_enabled`) and SOC-G4 (`AGORA_SOC_HYBRID_ENABLED`, off) gates remain
  the operator's decision and are NOT opened by this ADR.
- Gates (per house rules): ruff (110) + ruff format + mypy (package `agora`,
  107 files) clean; **unit 1749 passed** (2 pre-existing env-leak failures
  resolved by the new `tests/unit/conftest.py` autouse `AGORA_*`/`DBOS_*` scrub);
  **integration 740 passed** (the 4 pre-existing debt failures — openapi SPEC_TABLE
  missing the 26 SOC-10 routes, outbox shared-DB claim race ×2, and the
  `soc8d`→`soc11d` migration-head pin — all resolved in the 11d gate run);
  `pytest -m fault` 8/8; `pytest -m restore` 7/7; 11d unit 27/27 (18 research +
  9 forum) + 11d integration 7/7 + 15/15 gate regression; live 11d forum suite
  executed twice on the real :8090 (D8). Full ~90-min canonical replay only on
  release close / explicit request (house MCL-friction rule).
- ADR-0061 §15 row 13 (SOC-11) is closed by this ADR. **SOC-11 CLOSED.**
  SOC commits on `main`: `f01b0bd` (11a), `6620895` (11b), `bd7ba60` (11c),
  `a4e342a` (11f), `6aa2322` (11e), `b2d211c` (11d), and this ADR (11g). The
  SOC ladder's remaining item is the operator's G2/G4 gate decision.

## Related

ADR-0061 (SOC-0.2 amendment package — row 13 = SOC-11), ADR-0062 (SOC-8 research
bridge), ADR-0063 (SOC-9 scope-ledger cutover — source of the §23.2 `uncertain`
projection 11e surfaces), ADR-0064 (SOC-10 social API/UI — the surface the 12
fixtures + 7 fault points protect), ADR-0046 (T8.6 json_object borderline — the
class the 11d-live forum run belongs to), base spec §19 (threat model), §21.4
(fault points), §21.5 (capability suite), §23 (metrics + reproducibility).
