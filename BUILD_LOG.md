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
