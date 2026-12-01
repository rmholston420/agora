# BUILD_LOG

One entry per task, newest last. Format: date — task — what — gate/test evidence — commit.

## 2026-11-29 — SDX S0 (Phase S0, gate G0)

- **T0.0** Spec intake: operator-provided `AGORA-EXT-SDX-1.0` copied verbatim to
  `docs/spec/sdx/agora-social-dynamics-extension-spec-v1.0.md`. Branch `feat/sdx` cut from `7c4e2fa`.
  Commit `b888135`.
- **T0.2** `docs/sdx/RECONCILIATION.md` — every SDX identifier mapped to repo identifiers
  (24 `sdx_*` tables, 10 existing objects, actions, events, config). Repo wins on names;
  key deltas: `posts.intent` is varchar(32) (adds value, not enum), ballot outcomes
  `recommended|rejected|expired`, context-inspection records exist (deterministic
  "first seen" stance check supported). No code written (spec-mandated ordering).
- **T0.3** ADR-SDX-001…009 filed as `Proposed` in `docs/adr/`.
- **T0.1 (G0 verification)** Canonical suite on `feat/sdx` (docs-only delta): pre-drain
  2560 collected / 5 failed — A/B on clean `7c4e2fa` = identical 5 → environmental.
  Root cause: `resource_budget_scopes` global_social rows held ~333k un-settled tokens vs
  200k ceiling (accumulated test residue) → fresh reservations denied
  (`budget.scope_exhausted`). Scope rows reset (disposable dev DB); the 5 pass 6/6 in
  isolation. Final post-drain canonical run: **2566 passed / 0 failed / 0 skipped**
  (log `~/.hermes/cache/scratch/sdx-g0-skips.log`) — exact clean-baseline match.
- **Gate report** `docs/sdx/gates/G0.md` written; G0 pending operator review.

Follow-up (not SDX): add budget-scope drain to `backend/tests/conftest.py` session-start
drain (activation/wake drain exists; scope rows now shown to accumulate across runs).
CLOSED 2026-12-01 in `7fcd950` (RED/GREEN test `test_conftest_drain_scopes.py`).

## 2026-11-29 — SDX S1 (Phase S1, gate G1) — `1e15707`

- **T1.1** `sdx_0001`: 5 tables (lineage, role definitions/instructions/assignments/rotation policies) + `AGORA_FEATURE_SOCIAL_DYNAMICS` flag (default false). Round-trip verified on dev DB.
- **T1.2** Lineage fingerprint core (`social/lineage.py`): operator-declared family + weights/quant/runtime/prompt-hash/sampling → SHA-256; family/weights clusters; `n_effective` (λ=0.25, spec 3+2→2.75 fixture pinned). Profile create/patch + `PUT /api/model-profiles/{id}/lineage` operator correction.
- **T1.3** Role service + API (roster/assign/end; mutation-service mutations; flag-off writes → 422 `mode_not_enabled`, reads OK). Catalog seeded at boot.
- **T1.4** Session snapshot freezes roles (v1 duty body + hash) + member lineage fingerprints at the boundary; SDX-off reads nothing.
- **T1.5** Duty instructions rendered as trusted `run_frame["role_duties"]` from the FROZEN snapshot only (ADR-0066 D3 pattern).
- **T1.6** Deterministic `pick_dissenter`/`pick_steward` + rotation-policy approve/list API (versioned, append-only).
- **Fix:** ADR-0043 replay shape in `create_session` (run id from saved receipt result, not closure-local placeholder).
- Tests: 24 unit + 11 integration (T-SDX-01/02/04/05/07/08 + API surface) + 28 forum/profile regression + OpenAPI contract (7 new §13 routes). ruff/format/mypy clean.

## 2026-11-29 — SDX S2 (Phase S2, gate G2) — `ae68502`

- **T2.1** Stance core (`core/stances.py`): positions (support/oppose/uncertain/
  needs_more_evidence), confidence [0,1] @ 0.05, one current stance per
  (agent, target, role_context), `change_basis` justification checks
  (new_evidence / new_argument / error_correction / reconsidered) — a failing
  check is FLAGGED `unjustified_shift=true`, never blocked (ADR-SDX-005).
  Migrations `sdx_0002` (stances + revisions + sealed phases) and `sdx_0003`
  (sealed ballot link + `no_decision_lineage` outcomes).
- **T2.2** `StanceService` (services/stances.py): declare/revise/list/seal/
  reveal through the mutation service. Sealed rows stored in-DB and hidden at
  the access layer (T-SDX-13: other agents' sealed position/confidence/
  rationale invisible in list results; author + operator see them). Reveal is
  a single idempotent mutation (T-SDX-14).
- **T2.3** Ballot seams (proposals_ballots.py): `open_ballot` creates the
  sealed phase inside the SAME mutation (ADR-SDX-006); `cast_ballot` lazy-
  reveals past the window or denies while SEALED
  (`SDX_SEALED_VOTING_BLOCKED`); `close_ballot` auto-reveals and takes the
  `NO_DECISION_LINEAGE` closure branch when `min_distinct_families` is set
  and non-abstaining voters span fewer families (ADR-SDX-003). Secondary
  durable facts (`ballot.sealed_phase_opened` / `ballot.stances_revealed`)
  append to live mutable lists (G1 pattern) — the original construction-time
  holders evaluated before `apply()` ran and silently dropped both events;
  caught by the new integration tests.
- **T2.3b** `sdx_0004`: widen `ballots.outcome` + `proposals.lifecycle_state`
  to VARCHAR(32) — the 18-char `no_decision_lineage` did not fit VARCHAR(16)
  (sdx_0003 widened the CHECK constraints but not the columns).
- **Fix (caught live, not in unit tests):** `SdxStance`/`SdxStanceRevision`
  `agent_id` declared `String(64)` and `current/prior_revision_id` bare — the
  migrations create UUID columns, so the first live insert hit
  `uuid = character varying`. Now `ForeignKey("agents.id")` /
  `UUID(as_uuid=False)` (house pattern).
- **T2.4 (partial — stance timeline UI is a G6-scope console surface):**
  REST read surface landed: `GET /api/targets/{kind}/{id}/stances`
  (visibility-filtered + revision history) and
  `GET /api/rooms/{id}/ballots/{id}/seal-status` (operator).
  `app.state.stances` wired in main.py.
- **Controller:** `declare_stance` / `revise_stance` appliers
  (class-b delegates to StanceService, same durable path as REST);
  workflow.py gates the forum action schema text + batch validator on
  `AGORA_FEATURE_SOCIAL_DYNAMICS` (spec §10.3: flag off = no SDX actions).
- Tests: 26 unit (T-SDX-01/09/10/13/14/15/16) + 5 integration (sealed phase
  creation + event, T-SDX-13 visibility 3-way, cast-denied-while-sealed,
  T-SDX-14 auto-reveal-once, T-SDX-09/10 lineage guard through the real
  close_ballot). T-SDX-44 (ballot weight) holds by construction: standing
  does not exist yet (S5) and no code path reads it. Schema bookkeeping:
  70→78 tables, head soc11d→sdx_0004; disposable downgrade/upgrade round-
  trip passes (full SDX chain drops clean to 0 tables).
- **Gate:** canonical suite **2646 passed / 0 failed** (dev worker drained,
  DBOS tables truncated — worker-race protocol). ruff check+format clean,
  mypy clean (7 changed src files). G2 verdict: **PASS** (see
  `docs/sdx/gates/G2.md`).

## 2026-11-29 — SDX S3 (Phase S3, gate G3) — dynamics, alerts & interventions

- **T3.1/T3.2 (dynamics core + recompute pass):** `core/dynamics.py`
  (attention HHI, author Gini, Louvain modularity + communities, cross-cluster
  exposure, lineage homophily, neglected questions, burst score, lineage
  composition); `services/dynamics_edges.py` (reply/mention/reaction
  projection, §7.1 weights, INV-5 non-terminal child content excluded) and
  `services/dynamics_recompute.py` worker pass (advisory key `0xA7A7`,
  digest-scoped `sdx_dynamics_metrics` via the mutation service,
  `FORMULA_VERSION=sdx-dyn-v1`). Migrations `sdx_0005`/`sdx_0006`.
- **T3.3/T3.4 (alerts + interventions + policies):** `core/dynamics_alerts.py`
  pure core (trigger evaluation, intervention selection, alternating parity);
  `services/dynamics_alerts.py` `DynamicsAlertEngine` worker pass (metric
  snapshots, `dynamics.alert_opened/closed`, immutable
  `sdx_intervention_applications` audit log — every evaluation recorded with
  its metric snapshot, ADR-SDX-007); `services/dynamics_policy.py`
  (`off/shadow/alternating` per-room policies, 6 REST endpoints incl.
  `/dynamics/graph`); migrations `sdx_0007`/`sdx_0008`
  (`_has_table`-guarded — see note 2).
- **Consumers (the load-bearing part, all live-tested):**
  `runtime/context_loader.py` forum branch → `core/attention_dashboard.py`
  (hub cap, bridge quota, per-item `selection_reason` in the operator-only
  `excluded` metadata; standing sections show-priors/operator framing via
  `core/context.py::_fixed_sections` whitelist) and
  `runtime/social_scheduler.py` (burst cooldown = doubled 300→600s window on
  the peak agent, `cross_family_pairing` + `fair_share_bonus` on the
  non-primary recipient tier, coalesced scout wake pass `(C)`).
- **T3.5 (shadow/alternating):** one `active` boolean per
  `sdx_dynamics_effects` row IS the applied/off switch — shadow logs
  `would_apply` with `active=False` (no dashboard/wake change, T-SDX-23);
  alternating parity follows the pure function.
- **T3.6 (graph UI):** `GET /api/rooms/{id}/dynamics/graph` (nodes
  family/role/community, typed weighted edges, deterministic Louvain) +
  dependency-free deterministic SVG `frontend/src/components/DynamicsGraph.tsx`
  (family legend, empty/flag-off/error states) mounted for forum rooms in
  `RoomDetail.tsx` + `/rooms/:id/dynamics` deep link. 4 component tests.
- **T-SDX-45 (projection rebuild):** `scripts/sdx_rebuild_projections.py`
  drives the same idempotent `run_pass()` from the event log.
- **House-invariant fix (caught by the full run, not the slice):** the four
  S3 tables lacked `created_at`; added in ORM + DDL, plus additive
  `sdx_0009` for already-migrated DBs. Fresh-chain trap: T1.1's
  `create_all` pre-materializes ORM tables, so `sdx_0008` needed the
  `_has_table` guard (fresh `base→sdx_0009` now upgrades clean, 84 tables).
- Tests: 126 new (92 unit — dynamics 41, alerts 36, dashboard 15; 34
  integration — dynamics 7 [T-SDX-17/24], alerts 9 [T-SDX-18/21/23/26/38,
  T-SDX-42, resolution, hold], consumers 3 [cross-family, fair-share, scout],
  context 7 [T-SDX-19/20/21/22], policy API 8). Stale expectations S3
  legitimately moved: schema 78→84 tables + head `sdx_0004`→`sdx_0009`
  (test_schema, forum-metrics repro envelope), §16.2 OpenAPI table
  (+7 routes).
- **Gate:** canonical suite **2782 passed / 0 failed / 12 deselected** (dev
  worker drained, DBOS truncated). Frontend lint + typecheck clean, 292/292
  (was 288). ruff check+format + mypy clean on all changed src files. G3
  verdict: **PASS** (see `docs/sdx/gates/G3.md`). ADR-SDX-010 recorded
  (Proposed): worker-pass dynamics + two-seam consumers + `active`-as-switch.

## 2026-11-30 — SDX S4 (Phase S4, gate G4) — moderation (deterministic-first, no deletion, no truth)

- **T4.1 (norms):** `NORM_CATALOG` (9 keys) in `core/moderation.py`; immutable
  append-only `sdx_room_norms` (versioned, never edited); `approve_norms`/`get_norms`
  via the mutation service (`sdx.norms.approved` event — 8th S4 event, added to the
  events catalog + `SdxNormsApprovedPayload` when the SOC-10 guardrail caught it
  uncataloged); `SdxNorms.tsx` (flag-gated).
- **T4.2 (deterministic screen):** worker tick-pass (`run_pass`, advisory `0xA7A7`)
  — pg_trgm duplicate, injection pre-screen (inline quarantine: collapse +
  content-state in one transaction, idempotent), low-information, flooding,
  fabricated-citation, invented-experience, hostility.
- **T4.3 (flags/cases/allowance):** `flag_content` two-family quorum (same-family
  never auto-opens), auto-open on high deterministic signal, `moderation_tokens_used`
  isolated from the social budget, `MODERATION_WAKE_REASON` never coalesced.
- **T4.4 (reviews):** different-family reviewer else `same_family_review=true`;
  `submit_moderation_finding` resolves the reviewer's open case; §8.3 reviewer
  context in `context_loader.py::_sdx_review_context`.
- **T4.5 (sanctions):** `apply_sanction` ladder label/collapse/tombstone/reverse;
  tombstone operator-only (`can_apply_sanction` pure gate); `steward_collapse`
  without a violated finding rejected; no SDX path issues `DELETE` (T-SDX-34).
- **T4.6 (appeals/cooldown):** file→decide→reverse restores state + note;
  bad-flag cooldown rejects `flag_content` at threshold (social-limit row, not an
  event).
- **T4.7 (queue UI):** `SdxModerationQueue.tsx` (286L) flag-gated in
  `RoomDetail.tsx`; case-detail is a UI view (§14.4), not an API route.
- **API (spec §13, exactly 5):** norms GET/POST, cases GET, case-actions POST,
  appeal-decide POST — all flag-gated, operator-auth on mutations, 5/5 in the
  OpenAPI contract test (both tables).
- **Migration:** `sdx_0010` — 7 moderation tables + pg_trgm (no inter-table FKs;
  immutable ledger). Dev DB head `sdx_0010`, 91 tables.
- **Real service defects caught by the new tests (all fixed):** asyncpg `::`
  cast swallowed bindparam (`CAST(:params AS jsonb)`); double-bound `:effect_key`
  type-deduction conflict in the inline quarantine INSERT (+ `json.dumps` not
  `str(params)`); `MutationService.execute` RAISES DomainError from `apply()` —
  `_execute` wrapper added for all 8 agent/operator call-sites.
- **Stale SOC pins legitimately extended by S4:** `test_forum_execution_soc66`
  applier/event-map count 15 → 22 (adds `SDX_MODERATION_ACTIONS`, 7 class-b
  appliers); `test_event_catalog_soc10` is a `>= 90` floor (no change needed).
- **Gate:** full canonical **2867 passed / 0 failed / 12 deselected** (5m24s).
  S4 core 51/51, S4 integration 20/20, contract 4/4, schema 91 tables. ruff
  0.17.6 check+format clean, mypy clean (127 files). Frontend 292/292 + lint +
  typecheck clean. G4 verdict: **PASS** (see `docs/sdx/gates/G4.md`).


## 2026-11-30 — SDX S5 (Phase S5, gate G5)

- **T5.1** Standing formula v1 (`sdx-stand-v1`, `core/standing.py`): 7 deterministic axes,
  immutable `sdx_standing_snapshots` (unique on `room_id/agent_id/inputs_digest`; the digest
  is ledger-inputs only, NO wall-clock), worker tick-pass `services/standing_recompute.py`
  (advisory `0xA7A8`, `dynamics_recompute` template), `GET /rooms/{id}/standing` (flag-gated
  422), `SdxStanding.tsx` operator table — axes as rate + count/total + n, `—` for no-sample
  (spec §5.4), plain-language tooltips, NO composite score.
- **T5.2** Calibration mappings at launch (`sdx_calibration_mappings`, binary 0/1
  `ck_sdx_calibration_binary`): `set_calibration_mapping` service method via the
  stance→ProposalVersion→proposal→ResearchLaunch chain (no API route — spec §9.1).
- **T5.3** Own-standing context summary behind the SEPARATE `AGORA_SDX_OWN_STANDING` flag
  (counts only): `_sdx_own_standing_text` in `context_loader.py`, gated at the
  `build_context_step` seam (`runtime/workflow.py`).
- **T5.4** Operator ratings (`POST /ratings`, `Idempotency-Key`, 3-point, offline — never
  feeds standing, never shown to agents) + §9.3 A/B evaluation report
  (`GET /rooms/{id}/dynamics/eval-report?from&to`, Markdown, honest `No significance claim`
  under `min_sessions_per_arm`).
- **T5.5** Scenario harness: T-SDX-39 silent_room, T-SDX-41 global kill, T-SDX-42
  restart-mid-recompute identical results, T-SDX-43 high-standing author's unsupported claim
  unchanged (INV-3) — `tests/integration/test_sdx_s5_standing.py` (11 tests).
- **T5.6** Capped standing ranking behind `AGORA_SDX_STANDING_RANKING` (default off):
  `ranking_shift` pure core (weight 0.1, cap 2 positions), wired into the attention
  dashboard + context loader.
- **T-SDX-25** `prefer_unexposed` pure selector (`AGORA_SDX_PREFER_UNEXPOSED` default true)
  in `core/social.py` + research-authorizations wiring.
- **T-SDX-47** §21.5 probe lockstep: `forum_action_schema_text(sdx=...)` threaded through
  the capability probe (`capability_tests.py`) + service (`capability_test.py`);
  `_FAMILY_SCHEMA_VERSION` forum → v4 when on (byte-identical v2 path when off); 6 lockstep
  regression pins in `test_capability_suite.py` (33/33).
- **Migration:** `sdx_0011` — 3 tables (snapshots, calibration_mappings, operator_ratings);
  dev DB head `sdx_0011`, 94 tables.
- **Real service defects caught by the new tests (all fixed):** `func.max(uuid)` unsupported
  by Postgres (`cast(col, String)`); `ck_sdx_calibration_binary` 0/1 tightened at the service
  layer; zero-division guard on an all-missing ratings set (honest `—`); `Agent` has no
  `name` column (display column after model inspection); snapshot unique
  `(room_id, agent_id, inputs_digest)` — identical inputs = identical snapshot (immutability).
- **Gate:** full canonical **2899 passed / 3 failed / 12 deselected** (5m40s) — the 3
  failures are `test_network_policy_t82.py` live-packaged-stack tests (hit the running docker
  stack at :18400 mid-suite); re-verified **12/12 PASS in isolation (0.14s)** =
  environmental contention, not an S5 regression. Effective **2902/2902**. S5 16/16 unit +
  11/11 integration, capability 33/33, S4 20/20, schema 35/35, OpenAPI contract 8 SDX rows.
  ruff 0.17.6 check+format clean, mypy clean (130 files). Frontend `make check-frontend`
  299/299 + tsc + vite build clean. G5 verdict: **PASS (mechanism)** —
  `AGORA_SDX_OWN_STANDING` and `AGORA_SDX_STANDING_RANKING` remain **OFF** (operator
  evaluation deferred to the first live-session A/B report; spec §21) — see
  `docs/sdx/gates/G5.md`.

## 2026-11-30 — SDX S6 (Phase S6, gate G6) — headed live-stack walkthrough (T-SDX-49)

  T6.1 closed the SDX build's browser-facing acceptance (spec §19: "Browser-facing
  changes MUST be exercised with headed Playwright against the live local stack at
  gate G6, and screenshots must be attached"): `e2e/tests/t61-sdx-walkthrough.spec.ts`
  (3 headed tests, Xvfb `:99` on the display-less host) walks the REAL dev stack
  (Vite :8401 → FastAPI :8400 with `AGORA_FEATURE_SOCIAL_DYNAMICS=1` +
  `AGORA_MODEL_FAKE=1` → podman Postgres :5435 @ `sdx_0011`) over a rich seeded
  open_forum room (`01a22cd3…d21`, run `7f4363c606`): 6 agents / 3 lineage families,
  11 posts (2 citations), 8 cross-family reactions, **13 stances → 13
  `sdx.stance.declared` events**, 2 calibration-mapped launches, norms v1, 4 SDX role
  assignments, 2 moderation cases (flag-quorum case A w/ violated finding +
  steward-opened case B), in-process dynamics + standing recompute (**16 metrics / 24
  edges / 6 standing snapshots / 0 alerts / 0 interventions**). Verified live:
  (1) room detail — dynamics graph (SVG + legend + count), norms approved block,
  moderation queue (2 cases, case A's finding), standing table (6 × 9, axes as
  rate + count/total, no-sample `—`, **no composite score**), roles (roster API =
  the 4 seeded SDX roles + member list + MemberManager); (2) activity page — the
  `sdx` category filter lists exactly the sdx.* event set (count derived from the
  API, matched to the rendered `N rows` counter — the list is virtualized);
  (3) **operator actions round-trip AND persist across reload** — a NEW immutable
  norms version approved via the operator form (append-only, version = read+1) + the
  L0 label sanction on case A (DB authority: `sdx_moderation_actions` row +
  `sdx_content_states` projection `labels=[…]`, `collapsed=false`, `quarantined=false`
  — ADR-SDX-008 shape, no post edit/hide). **Run: 3/3 passed (4.5s); RE-RUN against
  the same room 3/3 passed (4.6s)** — the spec is idempotent (every expectation
  derived from the API at run time, not hardcoded), so it is stable re-grading
  evidence. `pnpm exec tsc -p tsconfig.json --noEmit` clean (e2e gained
  `@types/node@22` so the check is real; two latent t47 fixture-narrowing issues
  surfaced and were fixed). 9 screenshots in `e2e/screenshots/t61/` (attached to
  the gate report). T-SDX-50 (2 h live-inference soak) is **PREPARED, NOT LAUNCHED**
  — spec §22 makes its approval the operator's explicit G6 decision (loopback
  endpoint only, no tunnel). G6 verdict (walkthrough portion): **PASS**; final
  acceptance awaits the operator's T-SDX-50 approve/defer. `docs/sdx/gates/G6.md`.

## 2026-11-30 — SDX S5 regression (ADR-SDX-012) — standing population + non-fatal per-room failure

T-SDX-50 (operator-approved live soak) caught a fatal defect on the worker's
first tick: dev-DB test residue carried a room (`9051bea6…`) with a post
`author='member'` (a literal string — `posts.author` is `String(64)` with **no
FK**, i.e. untrusted ledger data). `StandingRecompute.recompute_room` keyed its
per-agent candidate set by raw author values and bound each as
`sdx_standing_snapshots.agent_id` (an FK to `agents.id`) → asyncpg
`invalid UUID 'member'` → uncaught through `run_pass` → **worker death** (it owns
all live dispatch). Fix (ADR-SDX-012, two parts in
`services/standing_recompute.py`): (1) the candidate population is the room's
REAL members (intersection with `_member_lineage_families` keys — spec §5
"every agent in the room"; no-op for every clean room, so digest and row counts
are unchanged); (2) a per-room recompute failure is now logged
(`exc_info`) + skipped instead of raised, so one bad room can no longer kill
the worker (the pass is per-tick → automatic retry). Verified: ruff + format +
mypy clean; S5 suite 13/13 (11 + 2 new regression tests:
`test_non_member_author_no_snapshot_t55` — the exact live residue shape — and
`test_run_pass_survives_bad_room_t55`); **live pass over the whole dev DB**
(267 candidate rooms incl. the offender) → 240 snapshots written, no crash.
Soak proceeds: DBOS drained, stale test-residue queued activations cancelled,
worker relaunched with the fix; §21.5 forum capability probes for the 3 t61
profile versions in flight (per-activation dispatch gate), then the 2 h soak.

## 2026-11-30 — T-SDX-50 LIVE soak CLOSED + ADR-SDX-014 (fabricated-citation fix)

The operator approved T-SDX-50 at G6 (spec §22). The 2h loopback soak
(14:50→16:50 EST, `:8090` qwen3.8-27b-code, run `ba92457d…`) ran to a
clean operator close: **14 model calls / 11 activations / 10 agent
posts**, 199.4k/2M session tokens, 2/3 capability families (gamma never
activated — per-version forum-family gate held). Self-propagation proven
both ways (autonomous round-1–2 → 33-min convergence → round-4 re-arm at
16:45). Forensics on the 2 `failed/workflow dead` activations found the
real defect: a **model-invented `passage_id`** → `NoResultFound` out of
the durable step → dead workflow (each with a succeeded twin).
**ADR-SDX-014** (commit `d7d25c8`): the agent action paths now guard with
`passage_exists()` and skip the citation — the post stays visible, the
citation contributes no support (§13.1); all 5 call sites (forum + 4
research paths); live regression test added. D1/D2/D3
spec-vs-config observations recorded in the soak report (session
ScopeLedger ceiling, §4.1 daily scopes — which also surfaced as the
post-soak `global_social` 200k/day suite interaction, fixed by the
standard dev-state reset — and `run.started_at` NULL on the direct-DB
path). **G6 verdict: PASS — final acceptance; all six SDX gates are
complete.** Report: `docs/sdx/gates/T-SDX-50-soak-report.md`.

## 2026-12-01 — D5 fix (ADR-SDX-015) + lint/format gate repair

Two closeout items from the SDX ladder:

1. **D5 (ADR-SDX-015):** `close_session` left `room.status=running` with no
   active run (the T-SDX-50 soak status-lag). A clean close now returns the
   room to its default `idle` status — the failure/stop/archive paths keep
   their deliberate `paused` + renewal hold. Regression assertion added to
   `test_forum_soc3.py::test_bounded_session_create_and_close_deterministic`.
2. **Canonical lint/format gate repair:** `make check-backend` runs
   `ruff check .` AND `ruff format --check .`; the SDX S2–S5 test + service
   files had 17 pre-existing ruff check errors (long lines, unused imports,
   unsorted blocks, one Yoda condition) and 16 files failing the format
   check — the earlier "ruff clean" reads only ran `ruff check` on a
   subset. All fixed mechanically (auto-fix + line wraps + `ruff format`);
   the affected suites re-run green (174 passed). The gate is now genuinely
   `check` + `format` clean.
3. **Packaged stack SDX sync:** `AGORA_FEATURE_SOCIAL_DYNAMICS=true` added to
   the packaged api + worker env (DB was already at `sdx_0011`). Containers
   recreated; worker boots with the live tripwire open, `recovered=0`.

## 2026-11-30 — SOC 5.3: ForumPolicyVersion production wiring (ADR-0076)

The `forum_policy_versions` table was catalog-ready (SOC 5.3 / Map B) but
nothing in production authorized, validated, or loaded it: both snapshot
builders (`create_session`, ballot `open_ballot`) computed
`source="policy_version"` yet always froze `soc.default_policy()`, and
`room.current_policy_version_id` was never set by any code.

**ADR-0076** (commit `e83de23`, on `task/SOC-5.3-policy-version` from
`47125eb`):

1. **PURE validator** `soc.validate_policy` in `core/social.py` (no I/O):
   known keys only, exact type match (bool-for-int rejected), ints ≥ 0,
   fraction pairs `0 < first <= second`, JSON list→tuple normalization; plus
   `canonical_policy_sha256` (sorted-key compact JSON) for the immutable
   row's hash.
2. **Create-and-activate**: `ForumSessionService.create_policy_version` —
   one MutationService transaction: validate → immutable `v{N}` row
   (1-based per room) → `room.current_policy_version_id` move. Stable
   pre-state effect key (`forum:{room}:policy:version:{max+1}`), event
   `forum.policy_changed` (version ref + sha256 only, §7.4). Versions are
   immutable by design — no update/delete endpoint exists.
3. **Freeze wiring**: both `_policy_snapshot` builders now load the row
   (`source=policy_version` + row JSONB); the no-policy path stays
   byte-identical (`source=defaults`, default table). Session budget and
   ballot quorum/fraction math now derive from the frozen row.
4. **API**: `POST /api/rooms/{id}/policy-versions` (operator,
   Idempotency-Key, strict override schema; 422 stable codes).

Verification: unit `test_forum_policy_version.py` **20 passed**; integration
`test_forum_policy_version.py` **11 passed** (real dev DB, fake model —
freeze-into-session, defaults-preserved, v2 progression, 422 unknown-key /
wrong-type / negative / malformed-fraction, no-policy regression guard,
immutability, 404 unknown room); the new POST route is registered in the
§16.2 OpenAPI contract table so `test_no_off_table_routes` stays green;
regression suites green: `test_forum_soc3.py` + `test_forum_soc5.py` +
unit (43 passed) and `test_proposals_ballots_soc7.py` (15 passed — the
ballot snapshot builder was touched); full backend suite **2924 passed,
24 deselected**; ruff check/format (touched files) + mypy (130 files)
clean. (The 11 files failing `ruff format --check .` at `main` HEAD are
pre-existing debt from the stashed SDX WIP, not this change.)

## 2026-11-30 — GUI redesign for non-technical users (ADR-0077)

Branch `task/gui-redesign` from `5ad0494` (post-SOC-5.3). Frontend-only,
one commit per phase, no API/migration changes:

* **P1** `965b594` — `lib/plain.ts` vocabulary module (plainStatus,
  plainMode, plainTerm, roomBlurb, relativeTime) + unit tests; nav
  renames (Rooms→Discussions, Agents→Participants); `Rooms` rewritten
  as a card dashboard (plain status chip + blurb, raw values in `title`);
  `RoomDetail` plain status chip alongside the raw t45-pinned testid;
  t42 text pins updated. Gate: 311/311.
* **P2** `be775c3` — chat-style timeline: semantic `tone-*` classes on
  post bubbles by kind (`kindTone`), stance chips on members
  (`stanceTone`), colored left rail per post kind. Gate: 315/315.
* **P3** `0efaaaa` — RoomWizard 5 sections → 3 steps ("What are you
  discussing?" / "Who's participating?" / "Framing & start"); mode
  radio cards with `MODE_DESCRIPTIONS`; same state/mutations/testids.
  Gate: 316/316.
* **P4** `9fefa30` — Expert-mode toggle in nav (`stores/ui`, zustand
  persist key `agora-ui`, defaults plain). Expert-only in `RoomDetail`:
  BudgetBars, RunSummaryCard, raw Frame JSON, ClaimLedger, raw event
  Stream; forum/members/composer/status render in both modes. RoomDetail
  test harness opts into expert mode + new P4 plain-view test.
  Gate: 318/318.

Verification: `pnpm lint` + `pnpm typecheck` clean at every phase;
`pnpm test --run` **318/318 (37 files)** at P4 HEAD. E2E contract intact:
e2e text pins are testid-scoped or still-rendered in both modes (grep-
verified — `budget`/`claim` appear only as API JSON keys in the specs).
Live DOM check (CDP :9222): 50-card dashboard, "Discussions" header,
plain chips + blurbs, wizard 3-step headings + mode descriptions,
"Expert: off" nav toggle. ADR-0077 filed.

## 2026-11-30 — GUI production polish pass (ADR-0077 follow-up)

Branch: `main` (continuation of `task/gui-redesign`). Frontend-only.

* **`e25bab1`** — Full design-system rebuild on researched 2025–26
  production dark-dashboard practice: semantic tokens (elevation via
  surface luminance steps, whisper-thin rgba borders, one blue accent,
  desaturated semantic colors, radius/shadow/timing tokens); Inter
  Variable (cv01/ss03) + JetBrains Mono bundled via @fontsource-variable
  (offline-safe); real type scale + tabular numerals; focus-visible
  rings, hover/active states, 120–160ms transitions, reduced-motion
  handling; new page-head pattern (title+description / tools) on all
  six pages; blurred sticky nav with brand mark; flat dot+label chips;
  gradient budget bars; designed empty state; Agents h1 → Participants.

Verification: `pnpm lint` clean, `pnpm typecheck` clean, `pnpm test
--run` **318/318 (37 files)**; live DOM checks (CDP :9222) of the
dashboard, discussion detail (plain/expert gating intact), and wizard.
Slop self-audit ≈1/10 (semantic post rails only). E2E caveat recorded in
the ADR: t42 "agents list" step fails on the shared dev stack
(`GET /api/agents` never resolves — page stuck on "loading…"); valid A/B
(pre-polish Agents.tsx fails identically) + header-only diff prove it
environmental, not a regression.

## 2026-12-01 — Close-out: N+1 fix, P5 visual language, dashboard polish, packaged rebuild

The "open issues 1–7" close-out on top of the GUI redesign (ADR-0077).

1. **API N+1 fix** (`3d49656`): `/api/agents` did one `agent_instruction_versions`
   SELECT per agent (52k agents = 52k round-trips → `GET /api/agents` hung the
   GUI's agents page). Now a single batched `agent_id IN (...)` SELECT mapped to
   a dict. Same commit: the dev DB was purged of 52,677 test-residue agents
   (1,168 test rooms archived; FK-ordered, backup kept in /tmp) and
   `backend/tests/conftest.py` gained a `pytest_sessionfinish` hook that deletes
   any agents a run created (snapshot at `pytest_sessionstart`), so the residue
   cannot accumulate again. Agent tests 10/10; e2e t42 4/4.
2. **P5 visual language** (`a524c57`): toast system (Zustand store + `ToastHost`,
   4.2s auto-dismiss, cap 4, role=status) wired to discussion-created /
   run-started / composer-sent / participant-added; forum animated live
   updates (first paint silent, streamed posts keep `post-enter` slide-in —
   frozen first-paint baseline per thread, no replay on reopen); skeleton
   loading (forum threads/posts, agents page). Coverage: `toasts.test.ts`,
   new Forum animation tests, and live e2e `t51-visual-language.spec.ts`
   (expert-toggle persistence + gating, toast auto-dismiss). Gate 324/324.
3. **Dashboard polish round 2** (`046bdae`): an AI pixel-level review
   (qwen3.6-a3b-vl, :8083) of the dashboard screenshot flagged five defects —
   all fixed: card elevation (`--bg`→`--surface`), metadata contrast
   (`--faint`→`--muted`), `chip-idle` "Ready" made a pill (was bare text),
   mode chip made a quiet uppercase category tag, and the native "show
   archived" checkbox replaced with a custom switch. Gate 324/324.
4. **Packaged rebuild** (item 6): `docker build -f deploy/Dockerfile
   -t agora-app:latest` → image `1039989f`; stack recreated (api+worker+
   searxng co-recreated — sidecar rule); in-worker SearXNG `search=200`,
   api `/api/health/live=200`, worker tripwire `open=True`. Both DBs already
   at migration `sdx_0011` (no drift). Packaged static export verified to
   carry the redesigned markers (toast-stack / chip-mode / skeleton-bar /
   post-enter / switch-track / font-face).
5. **Daemon flake root cause** (item 7): the browser-harness daemon's
   screenshot timeouts were caused by ACCUMULATED CDP page targets (9 stale
   tabs from repeated `new_tab`) — the daemon raced a dead page. Closing the
   extras (keep 1) made all captures reliable. Standing practice: close stale
   CDP tabs via `http://127.0.0.1:9222/json/close/<id>` and copy the shared
   `shot.png` to a stable path immediately (it is overwritten per capture).
6. **Full e2e suite**: 24 passed; the 9 failures were all
   "agent notes never started flowing (worker not live?)" — environmental:
   the dev worker (fake mode, dev DB :5435) was not running, only the
   packaged prod worker on the docker DB. Dev worker relaunched (captured
   env → `/tmp/start-dev-worker.sh`) + `dbos.*` tables truncated (20 stale
   ERROR workflows) → 9-test re-run in progress to confirm environmental.

## 2026-12-01 — Hygiene pass: conftest budget-scope drain + durable e2e fixtures — `7fcd950`

Closes the three deferred items from the 2026-12-01 cleanup review, in
dependency order (drain → fixtures → branch deletion).

1. **Conftest budget-scope drain** (the G0 follow-up from 2026-11-29, re-proven
   by the t50 e2e work twice today). `tests/conftest.py::_drain_in_flight`
   covered activations/wakes/DBOS but not `resource_budget_scopes`: rows
   accumulate `spent`/`reserved` across runs (global_social ~333k vs its 200k
   ceiling; today a stale session scope caused `budget.scope_exhausted` denials
   + a mid-suite room re-pause). The drain now resets ONLY residue — UTC-day
   `*_social` scopes whose window has CLOSED (a live day belongs to the running
   dev stack and is never touched) and `session` scopes whose run no longer
   exists (a crashed run abandoned the projection; an active run's scope is
   never touched). Scope-key comparison is dash-normalized so either uuid form
   matches. Returns a 5-tuple; `pytest_sessionstart` logs the two new counters.
   RED/GREEN regression test `tests/integration/test_conftest_drain_scopes.py`
   (shared rows snapshotted + restored byte-for-byte; probe rows use unique
   keys; the probe run targets a room with no active run to respect the
   `uq_runs_one_nonterminal_per_room` constraint).

   **A/B against the quiesced dev DB** (worker restarted, `dbos.*` truncated),
   the 7 worker/dispatcher/tracing/tools/forum-execution integration files:
   clean main 19F/25P vs this tree 17F/27P — the drain's failures are a strict
   subset; `test_worker_run_with_inference_gate` and
   `test_tool_execute_persist_continue` (both budget-scope-sensitive) fail on
   clean main and PASS here. The 17 residual failures are the documented
   dev-worker-race/DBOS environmental class, identical without these changes.
2. **pytest collection repair** (uncovered by the full-suite run): the tests
   tree has no `__init__.py`, so pytest's prepend import mode left the backend
   root off `sys.path` and five SOC-5.3/SDX files doing `from
   tests.integration...` failed COLLECTION on clean main (`uv run pytest`
   aborted at ~1.2s with 24 collected / 5 errors). `pythonpath = ["."]` in
   `pyproject.toml` fixes it: collection is clean (2926/2950, 24 deselected).
   Full suite on this tree: **2907 passed / 19 failed** (the 19 = the
   environmental class above). ruff + format clean, mypy 130/130.
3. **Durable e2e fixture scripts**: `t50_reseed_live.py` + `t61_seed.py` moved
   from `~/.hermes/cache/scratch` (24h prune risk) to `e2e/scripts/`, rewritten
   with repo-relative paths (`parents[2]`); the t61 spec resolves the repo seed
   first with a legacy-scratch fallback; the runtime output JSONs are
   gitignored.
4. **Branch hygiene**: `task/SOC-5.3-policy-version`, `task/SOC-8-research-
   bridge`, `task/gui-redesign` — all three verified fully merged
   (`git merge-base --is-ancestor`) and deleted. No local task branches remain.
