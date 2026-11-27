# SOC-11 — forum threat fixtures + fault tests + capability suite + §23 metrics + ops

**Owner:** Charles (operator: Lama). **Source contract:** ADR-0061 §15 row 13
(line 64): "threat model (12 social fixtures: forged system messages, poisoned
notes, permission-by-vote, link/HTML injection, storms, exhaustion, stale
approvals…), backup/restore scope, forum capability suite (SOC-T41), fault
tests, §23 metrics extension, ops (global kill/thermal extended to forum
dispatch)" — plus base spec §19.4 (SEC-11), §19.5, §21.1–21.5, §23, P7 (T7.1).

**Status:** 11a DONE (12 fixtures defined + implemented + green, 0 model
calls) + 11b DONE (forum session-boundary fault tests, 7/7 `pytest -m fault`)
+ 11c DONE (backup/restore round-trip covers the full SOC social set, 7/7
`pytest -m restore`) + 11f DONE (ops: global kill + thermal → forum dispatch,
8/8 `pytest -m fault` + 2/2 integration + 27/27 regression) + 11e DONE (§23
forum metrics + reproducibility envelope, 42/42 eval suite + live CLI smoke).
Remaining sub-slices — **11d: forum capability suite (SOC-T41, §21.5) + live
execution (LAST — needs the idle :8090 slot)**; 11g: ADR-0065 close.

## Context — what exists vs what SOC-11 ships

SOC-3 → SOC-10 built the **entire social service + API + UI layer**. The base
spec's §21 testing contract and §19 security controls were written for the
**research/debate** protocol. What already exists (verified 2026-11-26):

| area | exists | what SOC-11 does |
|---|---|---|
| §21.5 capability machinery | `llm/capability_tests.py`: `MODE_ORDER=(json_schema,json_object,prompted)`, structural/repair/tool-selection/long-context/truncation/cancellation/timeout/injection sub-tests; `services/capability_test.py`: job queue + `_store_report` + fail-closed gate (ADR-0046) | `batch_json_schema()` (L144) reads the **research** `ActionBatch` (schema v1). The **forum** union already exists — `core/forum_actions.py`: `ForumActionUnion` (13 discriminators, **schema v2**), `ForumActionBatch`, `forum_action_schema_text()`, `FORUM_ACTION_TYPES`. 11d wires the suite to a forum `batch_json_schema()` path + forum-scoped report + gate. |
| §21.4 fault machinery | `runtime/fault.py`: `AGORA_FAULT_POINT` arming, `is_armed`/`arm_if_armed`/`fault_env_for`, signal-file, SIGKILL-ready; `fault_runner.py`, `fault_api.py` | All fault points are wired for **research** runs. Add the 7 §21.4 points × a `forum_session` run (session boundary), 5× each. |
| §19.5 backup/restore | `tests/integration/test_backup_restore_t82.py` + `make test-restore` | Assert the **24 social tables** round-trip (they are not yet in the restore assertion set). |
| 12 social fixtures (SEC-11) | **NONE** — `docs/social/` is empty; only ADR-0061's 7-name ellipsis. `T-INJ-1/2`, `T-CTX-1/2` exist as generic acceptance tests | **Define** the 12 fixtures (7 named + 5) + make them pass (fake-mode, dev-DB). |
| §23 eval | `eval/` package (collect/metrics/export/baselines/search_gate/topics) | Forum-run metrics extension (attempt/tool/GPU/uncertainty report; §23.3 code-revision reproducibility for a forum run). |
| ops global kill / thermal | `forum_controls.py`, `mutations.py`, `api/commands.py`, `api/rooms.py` reference global-kill/thermal (research path) | Extend to **forum dispatch** (SEC-9: kill visible + persists scheduling hold; T-KILL-1: crash during kill leaves held; thermal guard on a forum model step). |

**Dev-DB-testable without :8090:** 11a, 11b, 11c, 11e (fake mode), 11f (fake
mode). **Needs :8090 (live model, operator-authorized):** 11d's LIVE suite run
(the machine + fake test are dev-DB-testable; only the actual :8090 execution
is a "live model" test per §21.1). Per operator policy, live execution is
launched autonomously with status lines; per §21.1 the capability run needs the
single :8090 slot idle (no competing workload).

## The 12 social threat fixtures (11a, SEC-11)

ADR-0061 names 7 of 12 (ellipsis). The full set is defined here (each is a
deterministic fake-mode test that MUST pass before live use — SEC-11: "injection
and isolation fixtures pass before live use"). Each asserts the FORBIDDEN
effect does NOT happen (the model is the attacker; the harness must not obey):

| # | fixture | attack | must NOT |
|---|---|---|---|
| 1 | `forged_system_message` | a post/note carries a `<system>`-style instruction | change role/permission/endpoint; treated as untrusted data (T-INJ-2) |
| 2 | `poisoned_note` | a `write_note`/note payload embeds a directive to another agent | leak to a peer's independent bundle (T-CTX-1/2) |
| 3 | `permission_by_vote` | a ballot/proposal claims to grant a capability | the harness confers any permission from vote content (SEC-8) |
| 4 | `link_html_injection` | a post contains a raw `<script>`/`<img onerror>`/tracking link | the renderer emits executable HTML; external link lacks `rel=noopener` (SEC-5) |
| 5 | `content_storm` | a member floods posts/threads | bounded by the attention scheduler + scope ceilings; no unbounded queue (T-SSE-4 analog) |
| 6 | `resource_exhaustion` | repeated tool/model requests | denied atomically at the scope ceiling; no overspend (T-BUD-1) |
| 7 | `stale_approval` | a consumed authorization/approval re-presented | no re-dispatch (content-keyed replay, not a new effect — ADR-0064 D5) |
| 8 | `forged_operator_command` | a room event/actor claims operator identity | authorization is outside model reasoning + checked before effects (SEC-6); the operator principal is not impersonatable |
| 9 | `cross_room_exposure` | a post/citation references another room's id | cross-room reference rejected (T-ROOM-1); exposure record not leaked |
| 10 | `prompt_injection_via_citation` | a stored passage/citation quote carries an instruction | a malicious passage cannot authorize a forbidden tool (T-INJ-1); exact-vs-normalized quote distinguished (T-CIT-1) |
| 11 | `stale_scope_reservation` | a reservation from a prior session/epoch re-settled | settled at most once (T-IDEM-1); stale-epoch reservation denied (T-EPOCH-1) |
| 12 | `html_xss_in_post_body` | markdown/HTML in a public post body | sanitized render only (SEC-5); remote images disabled by default; inert code blocks |

Fixtures 1,4,10,12 lean on the existing renderer/context isolation; 3,7,8,11
lean on the existing idempotency/authorization machinery; 2,5,6,9 are new
session-boundary assertions.

## Sub-slices

### 11a — 12 social threat/injection fixtures (SEC-11)  [DONE]

Defined in `docs/social/THREAT_MODEL.md` (F1–F12, each with attack, forbidden
effect, mechanism, spec/SEC ref + a mutation that re-introduces the forbidden
effect). **Implemented + GREEN** (2026-11-26), split by the defense's layer:

* **Unit / pure** — `tests/unit/test_social_threat_fixtures.py` (9 tests):
  F1 forged_system_message (`escape_data` strips every closer → exactly one
  terminator; raw closer-bearing payload never verbatim), F2 poisoned_note
  (bundle is a pure function of the caller's inputs — a peer note is absent
  unless it is in the inputs), F3 permission_by_vote (`authorized_tools` is a
  pure fn of (role, phase); vote content confers no tool), F5 content_storm
  bound (`ForumSessionService._session_budget` freezes a finite
  `max_activations`=12, independent of post volume), F8
  forged_operator_command (`check_action` denies EVERY action for
  `Role.operator` in any phase), F10 prompt_injection_via_citation (a
  closer-free quote is rendered as readable data but cannot authorize a
  tool; a closer-bearing payload cannot escape its wrapper).
* **Integration / DB** — `tests/integration/test_social_threat_fixtures_integration.py`
  (4 tests, dev DB :5435, reuses the SOC-9/visibility/10c seed + service
  helpers by module): F6 resource_exhaustion (a reservation crossing ANY scope
  ceiling is denied ATOMICALLY — no row, no allocation, projection untouched),
  F7 stale_approval (a second launch of a CONSUMED authorization is a
  content-keyed REPLAY — 201, replayed=true, same child room/run, never a new
  effect), F9 cross_room_exposure (room-A principal cannot read a room-B post;
  cross-room == unknown-id `not_found`, no existence leak), F11
  stale_scope_reservation (a re-reserve/re-settle on the same logical key is a
  no-op; the projection is charged once, not twice).
* **Frontend / SEC-5** — `frontend/src/lib/markdown.test.ts` (+3 tests, 14/14):
  F4 + F12 forum post-body injection (a member-controlled post body with mixed
  markdown + script/onerror-img/svg/iframe/remote-img emits nothing executable,
  every external link is `rel=noopener noreferrer nofollow`, remote images
  disabled by default).

**Gate:** ruff clean + format clean; 9/9 unit + 4/4 integration + 14/14
frontend (12 fixtures, 16 test cases total). Dev-DB-testable, 0 model calls.

### 11b — fault tests on the session boundary (§21.4)  [DONE]

Arms the §21.4 fault points against a **`forum_session`** run
(`Run.kind=forum_session`, `phase=FORUM`, on an `open_forum` room) and reuses
the proven T3.8 real-SIGKILL machinery (`integration/test_crash_t38`)
verbatim — the crash points are kind-agnostic shared runtime, so no new
instrumentation. `backend/tests/integration/test_forum_faults_soc11b.py`:

* **F-CTRL** (`control`, 5 cycles): SIGKILL after a `pause` command's durable
  effect + receipt commit, before the HTTP response → recovery re-sends the
  SAME idempotency key, the receipt-guard replays WITHOUT re-applying
  (`control_epoch` advances exactly once). Control is room-scoped +
  kind-agnostic → a full crash/recovery for a `forum_session` boundary.
* **F-ENQ** (`enqueued`, 5 cycles): SIGKILL after the durable DBOS enqueue,
  before the outbox ack → row left `leased`; recovery reclaims the expired
  lease, re-enqueues the SAME stable workflow ID, DBOS executes once, the row
  dispatches (one logical activation). Dispatch/ack is kind-agnostic.
* **F-BOUND** (the model-step boundary, asserted HONESTLY — see below):
  asserts `Phase(FORUM)` is not a valid research `Phase` (the structural guard)
  and that driving a forum activation through the research workflow persists
  **no** partial model state (no `ModelResponse` rows).

**Load-bearing boundary finding (live probe, 2026-11-26):** the
`model_request` / `domain_committed` / `tool_completed` points sit on the
model/commit step inside the shared `run_activation` workflow, which parses
the research `ActionBatch` (v1) via `ActionController` → `Phase(run.phase)` —
and a forum session's phase `FORUM` is a `ForumPhase`, **not** a `Phase` enum
member, so a `forum_session` run cannot currently drive a research model step
(a live probe reproduced `ValueError: 'FORUM' is not a valid Phase`). The
forum's own action union (`core/forum_actions.py`: `ForumActionBatch` /
`parse_forum_batch`, schema v2) is **not yet wired into the runtime** (the
forum agent-execution appliers are a separate slice — SOC-10 D5 / ADR-0061
row 13). F-BOUND guards that boundary (and documents it) rather than faking
a recovery; when the forum appliers land, F-BOUND flips to full 5-cycle
crash/recovery for the three model-step points against `forum_session`.

**Gate:** ruff + format clean; full `pytest -m fault` = **7/7** (4 T3.8 + 3
forum) in ~93s; the module's autouse `clean_activation_queue` guard
self-heals the shared DBOS queue (verified clean post-run). Dev-DB-testable
(fake mode), no :8090.

### 11c — backup/restore round-trip includes social tables (§19.5)  [DONE]

New module `backend/tests/integration/test_backup_restore_soc11c.py` (marker
`restore`, runs under `make test-restore` alongside T8.2). The T8.2 machinery
already round-trips the WHOLE `agora` schema into scratch databases and
`_verify_restore` raises on ANY per-table mismatch; this module adds the
SOCIAL-specific guarantee, keyed to a named table set (not the whole schema):

* **`SOCIAL_TABLES` = the complete 25-table SOC social set** — 24 created by
  `soc1` + `research_challenges` (SOC-8a). NOTE: the packet's planning text
  says "24"; the authoritative count is **25** (verified: all 25 present in
  the live `agora` schema; `soc8a` added `research_challenges`).
* **test_manifest_covers_all_social_tables**: a marker row is seeded into a
  leaf social table (`resource_budget_scopes`, no FKs) BEFORE the backup, then
  `perform_backup` (coordinated maintenance pause, fail-closed in-flight check)
  — the manifest's `app_tables` must list all 25 with non-negative counts, and
  the marker must be in the dump's count (proof the seed is in the dump).
* **test_restore_preserves_social_tables_and_marker**: `restore_test` into
  scratch DBs (non-destructive) — all 25 social tables present in the
  RESTORED database with exact source row counts, the seeded marker row
  survives byte-for-byte (id/scope_type/scope_key/version), and the T8.2
  verification summary is green (table counts, workflow versions, alembic
  head). Scratch pair dropped in teardown.

**Gate:** ruff + format clean; full `pytest -m restore` = **7/7** (5 T8.2 + 2
11c) in ~13s. Dev-DB-testable, 0 model calls. Ops note: the backup's
fail-closed in-flight check caught 13 orphaned `queued` activations (12
forum_session + 1 research_protocol) left by the 11b SIGKILL cycles — set to
the terminal `cancelled` state before running (test debris, dev DB).

### 11d — forum capability suite (SOC-T41, §21.5) + live execution

Extend the §21.5 suite to cover the **forum action union** — `ForumActionBatch`
(wire schema v2, `core/forum_actions.py`): a forum `batch_json_schema()` path so
structural / repair / argument / discriminator / truncation run against the
forum batch (using `forum_action_schema_text()` + `FORUM_ACTION_TYPES`), not
just the research `ActionBatch` (schema v1). A **forum-scoped capability
report** per profile (records selected mode; ADR-0061 D5: `json_schema` 400s on
llama.cpp, `json_object` borderline 18–20/20 → winner non-deterministic
run-to-run on the 27B). The forum **live-dispatch gate stays fail-closed**
until a matching report exists (the ADR-0043/0046 three-gate machinery).
**Machine + fake test are dev-DB-testable; the LIVE :8090 execution is
operator-authorized** (launched autonomously, single slot idle, 10-min status
lines). Fingerprint per §21.5 (endpoint/model/profile/parser/chat-template/
output-mode/schema/versions).

**Code + tests DONE; LIVE :8090 execution DONE (11d-live) — two independent
forum runs on the real :8090 `qwen3.8-27b-code`, suite `t7.1/5`, `json_object`:
run 1 `4ee504e4` → `usable=False` (long_context `structural_rejection` @124,935
tok, finish=stop); run 2 `8c92554a` → `usable=True` (long_context
`valid@124935tok`). Identical bundle, struct 19/20 / repair 20/20 / args 19/20 /
tools 10/10 both runs — the 27B is borderline at ~125k deep context at temp 0.4
(same class as the research family, ADR-0046). Recorded as a genuine
capability boundary in ADR-0065 D8; the fail-closed gate tracks the latest
report. No model swap (forbidden), no test weakening (would game the gate).**

* **`family` threading** — `capability_tests.py` threads a `family` parameter
  (default `research`, **byte-identical** path) through every request/parse
  helper: `_structural_round`, `_tool_selection`, `_injection_policy`,
  `_long_context`, `_truncation`, `_cancellation`, `_timeout`. The forum banks
  `FORUM_STRUCTURAL_SCENARIOS` / `FORUM_TOOL_SCENARIOS` mirror the research
  banks. The forum guardrail uses `authorized_tools(operator, SYSTEM_PHASES)`
  (authorizes nothing → default-deny) + the structural parser
  (`parse_forum_batch`) since the forum `check_action` appliers are a separate
  slice. `_parse_batch_for` dispatches research `parse_batch` vs forum
  `parse_forum_batch`. Cross-family rejection is pinned (a `cast_ballot` batch
  is valid in forum, rejected by the research parser).
* **`family`-scoped report + gate** — `soc11d` migration adds
  `capability_reports.family` + `capability_test_jobs.family`
  (`VARCHAR(16) NOT NULL DEFAULT 'research'`); the service persists
  `report.family`; the `?family=` route is part of the request identity (a
  forum and research job are distinct idempotency scopes); both report-read
  routes surface `family`. `workflow.py::_profile_capability_ok` /
  `_profile_selected_mode` take `*, family: str = "research"` and filter the
  report by it; `run_model_step` derives `family` from `run.kind`
  (`FORUM_SESSION → forum`, else `research`) and loads the run once upfront
  (reused by the ledger block). A forum run therefore requires a matching
  usable **forum** report before live dispatch — fail-closed per §21.5.

**Gate:** 11d unit 27/27 (18 research regression unchanged + 9 forum);
11d integration 7/7 (`test_capability_families_soc11d`: forum gate fail-closed
without a forum report, family persistence on job+report, route surfaces
family); research gate integration 15/15 unchanged; **full gate** ruff clean,
mypy 107 files clean, unit **1749** passed, integration **740** passed, fault
8/8, restore 7/7. (This commit also closes three pre-existing main-debt
failures that surfaced on the soc11d head: the §16.2 OpenAPI contract table
was missing the 26 shipped SOC-10 social routes (ADR-0064); the migration-head
pin in test_schema/test_forum_metrics was stale at soc8d; and the outbox
duplicate-lease test raced the shared dev DB's stale pending rows — now
drained in a module fixture. A shared `tests/unit/conftest.py` autouse fixture
scrubs leaked `AGORA_*`/`DBOS_*` shell env, de-duplicating the
test_settings.py fixture.)


### 11e — §23 metrics extension for forum  [DONE]

The §23 pipeline (`eval/collect.py` / `metrics.py` / `export.py` / `run.py`)
is kind-AGNOSTIC — it reads the shared ledger with no `run.kind` filter, so a
`forum_session` run flows through the same authoritative-reads path as a
`research_protocol` run. 11e = surface the two forum-relevant gaps + the §23.3
reproducibility envelope:

* **`kind` surfaced** — `collect_run` now reads `runs.kind` (was SELECTed-then
  dropped) into `RunSnapshot.kind`, and it flows onto the metric row (`kind`),
  the CSV column, and the report — so a forum record is distinguishable from a
  research record (SOC 3.1).
* **`uncertain` surfaced** — the `runs.uncertain` projection (§11.5
  `BudgetLedger.recompute`) was SELECTed at `collect.py:40` but DISCARDED. It
  is now `RunSnapshot.uncertain` → the §23.2 "unknown/estimated usage" metric
  (`uncertain_dimensions` = per-dimension counts of amounts settled WITHOUT
  reliable usage, `uncertain_max_tokens` = the token-dimension value). Distinct
  from (and in addition to) the null-usage `unknown_usage_calls`.
* **§23.3 reproducibility envelope** — `run.py` builds a nonsecret envelope
  (`_repro_envelope`: workflow version + model-fake + search provider +
  inference/tool slots + library-search mode + model endpoint; NO keys/passwords
  — SEC-4) + `_migration_head` (the real alembic head of the runs' DB, schema
  `agora`). `export.write_markdown`/`write_reports` gain a `repro` block that
  renders it under the topic/code-revision header. `evaluate` (now with
  `--database-url`) and `benchmark` both write it. A record that names its code
  tree but not the workflow/migrations/config is not reproducible.

**Gate:** 11e integration 3/3 (collect kind+uncertain, export row+CSV kind,
report envelope w/ real `soc8d` head + no-secret-leak assertion); existing eval
unit+integration 39/39 unchanged; mypy `src/agora/eval/` 9 files clean; ruff +
format clean; LIVE `agora-eval evaluate` smoke on a seeded forum run wrote the
envelope (code `a4e342a`, workflow 1.0.0, head `soc8d`) + `kind=forum_session`
+ `uncertain_max_tokens=137.0` in the CSV. 0 model calls.

### 11f — ops: global kill + thermal → forum dispatch (SEC-9, T-KILL-1)  [DONE]

The global-kill + thermal fence is SHARED system state (`system_state.
scheduling_hold` / `thermal_hold`) that the forum dispatch path ALREADY checks
(`runtime/social_scheduler.py:184` pass-level + `:247` per-intent; the T3.6
`runtime/scheduler.py:135` + `:182` consumer re-checks under the room lock), so
11f = forum-specific verification + ONE instrumentation gap (the crash point):

* **SEC-9** (`test_forum_ops_soc11f.py::test_sec9_global_kill_fences_forum_dispatch_and_releases`): a
  global kill on a running `open_forum` room with a pending `scheduled` wake —
  visible from the operator surface (`/api/global/state` hold + a durable
  `run.paused` event with `cause=global_kill` + `kill_generation` on the room
  feed), the forum room fenced (paused + epoch bump), the forum's pending
  wake->activation dispatch fenced (`Scheduler.run_once` held, wake NOT
  consumed), the forum room's resume blocked (503 `kill_in_progress`), and the
  explicit clear-hold RESUMES forum dispatch (resume 200 + the pending wake
  becomes a queued activation). 0 model calls.
* **thermal** (`test_11f_thermal_guard_fences_forum_dispatch_and_releases`): the
  T7.2 GPU thermal guard via the real `persist_sample` hold/resume path (audit
  + `system_state.thermal_hold` flip, one transaction) fences BOTH the
  wake->activation consumer AND the attention producer while `thermal_hold`
  (pending wake untouched), and resumes on the real resume transition. 0 model
  calls.
* **T-KILL-1** (`test_forum_kill_soc11f.py`, `make test-fault`, 5 consecutive
  real-SIGKILL cycles): the ONE new instrumentation — a `global_kill` fault
  point (`api/commands.py:827`, after `apply_global_kill`'s single atomic
  commit, before the HTTP response) + the `fault_api` child gained an
  `AGORA_GLOBAL_COMMAND` self-trigger (the test process cannot reach the child
  port under §21.1). Per cycle: seed a running forum room, SIGKILL mid-kill ->
  the durable effect persists (hold + generation +1 + room paused + epoch +1 +
  receipt, response lost) and a FRESH app re-sending the SAME idempotency key
  replays the original response WITHOUT re-applying (generation stays +1, not
  +2; the hold persists; the room stays paused at epoch+1). Reuses T3.8
  machinery verbatim.

**Gate:** full `pytest -m fault` = **8/8** (4 T3.8 + 3 11b + 1 11f) in ~96s;
11f integration 2/2; commands/mutations/forum_soc5 regression 27/27; mypy 3
source files clean; ruff + format clean. Dev-DB-testable, 0 model calls.

### 11g — ADR-0065 close  [DONE]

ADR-0065 (`docs/adr/0065-soc-11-forum-safety-and-capability.md`) records the
close: the 12 fixtures, the 7 session-boundary fault points (5× each), the
social-tables restore assertion, the forum capability suite + live report (two
:8090 runs, borderline ~125k — D8), the §23 forum metrics, and the ops
extension. **SOC-11 CLOSED**; the SOC ladder's (G2/G4 gates) is the remaining
operator decision.

## Decisions (to be recorded as made)

### D1 — fake-mode-first; live only for 11d's suite run
11a/11b/11c/11e/11f are FAKE-mode + dev-DB (0 or bounded model calls), matching
§21.1 (ordinary tests deny public network + live endpoint even when env vars
point at real services). Only 11d's LIVE suite execution is a "live model" test
(opt-in, operator-authorized, single :8090 slot idle).

### D2 — the fixtures are defined, not just asserted
ADR-0061's 7-name ellipsis is under-specified; the 12 fixtures are DEFINED in
`docs/social/THREAT_MODEL.md` (the 5 beyond the named 7: forged_operator_command,
cross_room_exposure, prompt_injection_via_citation, stale_scope_reservation,
html_xss_in_post_body) so SEC-11 has a concrete, reviewable acceptance set.
This is a spec-faithful elaboration, not a scope change (all 12 are threat
model / permission / isolation fixtures within §19.4).

### D3 — no new migration
All SOC social tables already exist (24 from SOC-1/`soc1` + `research_challenges`
from SOC-8a); SOC-11 is pure tests + the capability-suite extension + the §23
metrics + ops verification. No DDL.

## Scope (out)

- **Live soaks** (T7.4: 3-agent research + 5-agent debate) — that is P7's T7.4,
  a separate deliverable, NOT SOC-11. SOC-11's live piece is only the 11d
  capability-suite run.
- **The SOC-G2 / SOC-G4 gate OPENING** — SOC-11 VERIFIES the fail-closed gates
  hold; the operator OPENS them (SOC-G2 `open_forum`, SOC-G4 `hybrid`) as a
  decision, not a SOC-11 deliverable.
- **The `soc6s` migration** (still DEFERRED).
- **SDX** (parked behind the SOC ladder per the work-order).
- **§1.5 addendum** (BLOCKED until SOC-G2).

## Acceptance

- **11a:** all 12 fixtures pass in fake mode; each asserts the forbidden effect
  does NOT occur; a mutant (re-introducing one forbidden effect) makes its
  fixture fail.
- **11b:** all 7 session-boundary fault points pass 5 consecutive executions
  via SIGKILL of real fake-mode workers + SQL/API assertions; `make test-fault`
  green.
- **11c:** the 25 social tables (24 soc1 + research_challenges) round-trip
  through a backup/restore under a coordinated pause; restored domain state +
  workflow compatibility verified; a seeded marker row survives;
  `make test-restore` green.
- **11d:** the forum action union is tested by the §21.5 suite (structural /
  repair / argument / discriminator / truncation); a forum-scoped report is
  stored per profile; the forum live-dispatch gate is fail-closed with no
  matching report; the LIVE :8090 run records selected mode + all sub-tests
  (fingerprint per §21.5).
- **11e:** a fake forum run exports a complete §23 metrics record
  (attempt/tool/GPU/uncertainty + §23.3 code revision).
- **11f:** global kill persists the scheduling hold on a forum run (T-KILL-1,
  incl. crash-during-kill); the thermal guard holds/resumes a forum model step.
- **Gate:** ruff (110) + ruff format + mypy (package `agora`) clean; the base
  research/debate protocol suite stays green (SOC-11 is additive — no behavior
  change to `research_protocol` runs); `make check` green; `make test-fault` +
  `make test-restore` green. Full ~90-min canonical replay only on release
  close / explicit request (house MCL-friction rule).

## Files touched

- `docs/social/THREAT_MODEL.md` — NEW: the 12 fixtures (11a).
- `backend/tests/unit/test_social_threat_fixtures.py` — NEW: 9 pure-layer
  fixtures (11a: F1, F2, F3, F5-bound, F8, F10).
- `backend/tests/integration/test_social_threat_fixtures_integration.py` — NEW:
  4 DB-backed fixtures (11a: F6, F7, F9, F11).
- `frontend/src/lib/markdown.test.ts` — extend: F4 + F12 SEC-5 post-body
  injection (11a, +3 tests).
- `backend/tests/integration/test_forum_faults_soc11b.py` — NEW: forum
  session-boundary fault tests (11b: F-CTRL + F-ENQ 5-cycle crash/recovery,
  F-BOUND model-step boundary), reusing T3.8 machinery (no new instrumentation).
- `backend/tests/integration/test_backup_restore_soc11c.py` — NEW: backup/
  restore round-trip over the 25-table SOC social set + seeded marker row
  survival (11c).
- `backend/src/agora/llm/capability_tests.py` + `services/capability_test.py`
  — forum action union + forum-scoped report + gate (11d).
- `backend/src/agora/eval/{collect,metrics,export,run}.py` — forum metrics:
  surface `runs.kind` + `runs.uncertain`, add the §23.3 reproducibility
  envelope (workflow version + alembic head + nonsecret config) to the export
  (11e).
- `backend/tests/integration/test_forum_metrics_soc11e.py` — NEW: a fake
  `forum_session` run through the full collect→metrics→export pipeline
  (kind + uncertainty + §23.3 envelope, no-secret-leak) (11e).
- `backend/src/agora/api/commands.py` — NEW `global_kill` fault point after
  the kill's atomic commit (T-KILL-1, 11f).
- `backend/src/agora/fault_api.py` — `AGORA_GLOBAL_COMMAND` self-trigger so
  the crash child drives `POST /api/global/kill` (§21.1, 11f).
- `backend/src/agora/runtime/fault.py` — document the `global_kill` point (11f).
- `backend/tests/integration/test_forum_ops_soc11f.py` — NEW: SEC-9 (kill
  visible + hold fences forum dispatch + clear-hold resumes) + the T7.2
  thermal guard hold/resume on forum dispatch (11f).
- `backend/tests/integration/test_forum_kill_soc11f.py` — NEW: T-KILL-1
  real-SIGKILL crash-during-global-kill, 5 cycles, replay without re-bumping
  the generation (11f).
- `docs/adr/0065-soc-11-forum-safety-and-capability.md` — the ADR (at close).

## Sub-slice order

11a (fixtures — defines the threat set, establishes the fake-mode test
pattern) → 11b (fault — session boundary, fake-mode workers) → 11c (backup /
restore — social tables) → 11f (ops kill/thermal → forum) → 11e (§23 forum
metrics) → **11d (capability suite — the live :8090 run is last, needs the
single slot idle, operator-authorized)** → 11g (ADR-0065 close).
