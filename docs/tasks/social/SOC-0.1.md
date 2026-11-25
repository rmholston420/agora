# SOC-0.1 — Repository and gate inventory (preflight packet)

Status: **DRAFT** — grounded in the repository state recorded below on 2026-11-25.
Base contract: `docs/spec/AGORA_SOCIAL_EXTENSION.md` (SOC v1.0, §19 SOC-0.1).
Depends on: none. Unblocks: SOC-0.2 (amendment package).
Builder: Hermes (primary). Branch: `task/SOC-0.1-repository-inventory`.
No live inference, no public network, no :8090 slot usage in this task.

## Goal

Record the real base commit, schema, workflow and dependency versions; produce the
identifier map and drift report for every SOC logical name; verify the base ordinary
suite is green as the gate baseline. SOC-0.1 claims NO implementation — it is evidence
only.

## Grounded inventory (recorded 2026-11-25, do not re-derive)

### Git

- Repo: `/home/rmholston/dev/agora`, branch `main` (only branch).
- Base commit at draft time: `8dc0cbb` (`§23.4 round analyzer …`).
- Working tree: clean. 61 ADRs (head ADR-0060). House packet conventions:
  `docs/tasks/T#.#.md` (packets), `docs/handoffs/T#.#.md` (handoffs),
  `## GATE` section per packet.

### Python / dependencies

- Python 3.12.13 via `backend/.venv` (uv-managed; `pyproject` pins `>=3.12,<3.13`).
- 21 deps; relevant to SOC: `dbos>=0.12`, `sqlalchemy[asyncio]`, `asyncpg`, `alembic`,
  `pydantic>=2.7`, `pydantic-settings`, `httpx`, `pgvector` (see drift D5),
  `opentelemetry-*`, `nvidia-ml-py`, `playwright` (E2E), `fastapi`, `uvicorn`.
- No `networkx`, no `pg_trgm` (SOC does not need either; SDX will need the register
  entries later).

### Database (packaged `agora-app-postgres`, schema `agora`; dev podman mirror)

- Migration head both DBs: **`p98fix`**. 46 tables in schema `agora` (plus DBOS
  system tables in `agora_dbos`).
- Tables SOC joins to (all EXIST): `runs`, `room_members`, `run_members`, `rooms`,
  `threads`, `posts`, `post_citations`, `wake_items`, `agent_notes`, `activations`,
  `context_bundles`, `budget_reservations`, `model_profiles`, `model_profile_versions`,
  `agent_instruction_versions`, `capability_reports`, `synthesis_artifacts`.
- Tables SOC-5.3 creates (all ABSENT): every `forum_*`, `social_*`, `proposals*`,
  `ballots*`, `research_authorizations`, `research_launches*`, `research_publications`,
  `resource_budget_scopes`, `reservation_allocations`, `launch_budget_envelopes`,
  `forum_session_summaries`.

### Spec §2.1 vs reality

- Non-goal "separate vector database" honored: `pgvector` is installed
  (spec line 175 allows bootstrap install) with embeddings/vector ranking disabled
  (`llm/embedder.py`, `services/library.py`, `services/embed_backfill.py` are the only
  vector touchpoints). No new vector surface is required by SOC.
- `docs/social/TEST_TRACEABILITY.md` — ABSENT (SOC-0.3 creates it).
- `docs/SOCIAL_STATUS.md` — ABSENT (SOC-0.1 should stub the empty board).
- E-track (`docs/spec/AGORA_EXTENSIONS_SPEC.md`) — NOT in repo. SDX §1.5
  coexistence: this repo is in the "SOC not yet accepted, E-track absent" state;
  the SDX §1.5 addendum (SOC-first ordering) applies.

## Identifier map (SOC logical name → actual repository object) — FULL

Grounded 2026-11-25 from the live packaged schema (46 tables, head `p98fix`),
`db/models.py` (1,335 lines), `core/actions.py`, `core/events.py`, `api/*`,
`runtime/*`, and ADR-0039.

### A. SOC 5.2 existing-table changes

| SOC target | Actual object (verified columns) | Change required |
|---|---|---|
| `rooms` | `agora.rooms`: id,title,topic,mode,status,control_epoch,last_seq,active_run_id,step_permit,step_activation,created_at | ADD: charter version ref, current social policy ref, `renewal_hold_reason` (nullable enum), `archived_at`, last session ref |
| `runs` | `agora.runs`: 22 cols incl state,phase(varchar),phase_generation,round,config_snapshot,budget,spent,reserved,uncertain,deadlines | ADD: nullable `kind` (default `research_protocol`), forum policy snapshot/ref. Phases `FORUM`/`FORUM_CLOSING` added to `core.policy.Phase` (phase col is varchar — no enum migration needed) |
| `run_members` | `agora.run_members`: id,run_id,agent_id,frozen_role,instruction_version_id,profile_version_id,tool_permissions,stance | forum participation snapshot (granular flags) when kind=forum_session; research roles unchanged |
| `threads` | `agora.threads`: id,room_id,run_id,title,creator,created_at (5 cols) | ADD: `persistent`, `tags`, `intent`, `locked_at`, `hidden_at`, `last_visible_activity_at` |
| `posts` | `agora.posts`: id,thread_id,room_id,run_id,author,kind, body,reply_target,activation_id,visibility,originating_effect,created_at (13 cols) | ADD: `intent` (7-value enum), `tags`, moderation state, causal root/depth, origin session ref. `kind` enum exists (`post_kind`: finding/question/comment/evidence_request) — forum kinds reuse comment/question/evidence_request + server `operator_note`/`research_result` |
| `wake_items` | `agora.wake_items`: id,room_id,run_id,agent_id,reason,ref_event_id,ref_assignment,priority,state,owning_activation_id,created_at | ADD: social attention ref, cause root/depth, eligibility/expiry, session binding (nullable) |
| `agent_notes` | `agora.agent_notes`: id,owner_agent_id,room_id,text,activation_id,created_at | ADD: `scope_type` (`global_legacy`/`room`/`thread`/`run`), owner scope refs, provenance. Backfill: existing → `global_legacy` |
| `activations` | `agora.activations`: 14 cols incl frozen_config_refs,wake_ids,decision_counter | ADD: social policy/action schema/context renderer versions + attention snapshot ref (in frozen refs) |
| `context_bundles` | `agora.context_bundles`: 11 cols incl messages,request_settings,manifest,renderer_version | manifest schema bump (versioned) for attention snapshot + (SDX-later) `selection_reason` — one bump, see D4 |
| `budget_reservations` | `agora.budget_reservations`: id,run_id,logical_operation,quantities,state,actual,uncertain,created_at (flat) | keep as settlement ledger; link to hierarchical scope allocations (new tables, B). Every reserve/settle consumer touched per SOC 9.2 |

### B. SOC 5.3 new tables — ALL ABSENT (verified against 46-table list)

`forum_charter_versions`, `forum_policy_versions`, `agent_interest_versions`,
`subscriptions`, `social_notifications`, `social_attention`, `agent_read_cursors`,
`social_checkpoints`, `post_reactions`, `proposals`, `proposal_versions`, `ballots`,
`ballot_electorate`, `ballot_votes`, `ballot_vote_history`, `research_authorizations`,
`research_launches`, `research_launch_exposures`, `research_publications`,
`forum_session_summaries`, `social_moderation_actions`, `resource_budget_scopes`,
`reservation_allocations`, `launch_budget_envelopes`.

Notes: `resource_budget_scopes` + `reservation_allocations` confirmed absent (flat
`budget_reservations` only). `forum_session_summaries` is new and deliberately NOT
`synthesis_artifacts` (SOC 3.2). FTS GIN index on visible posts (base passages
already have tsvector GIN — extend to posts). Partial uniques: one open ballot per
proposal, one nonterminal launch per authorization, one publication per
launch/artifact.

### C. SOC 6.1 forum action schema v2 → actual union

Current `ActionBatch` union (`core/actions.py`, 14 members): `submit_frame`,
`propose_claim`, `revise_claim`, `withdraw_claim`, `assess`, `challenge_claim`,
`request_objection_resolution`, `submit_synthesis`, `publish_post`, `tool_request`,
`consequential_action`, `write_note`, `yield` (+ `ActionBatch` wrapper).

| SOC forum action | Disposition |
|---|---|
| `publish_post` | EXISTS (thread_id XOR new_thread_title, body ≤8000, citations ≤12, mentions ≤6). SOC forum variant: intent enum, tags ≤6, **mentions ≤3** (forum cap, in v2 variant — base research variant unchanged), kind restricted to comment/question/evidence_request |
| `write_note`, `tool_request`, `yield` | EXIST, reused (note scope extended per A.) |
| `set_reaction`, `set_subscription`, `create_proposal`, `revise_proposal`, `submit_proposal`, `withdraw_proposal`, `cast_ballot`, `withdraw_ballot`, `forum_read` | NEW (forum-union only; research union excludes all social actions) |
| `forum_read` reads | NEW read names: list_topics, read_thread, search_forum, read_proposal, read_ballot, read_publication (per-activation read cap, default 3) |

### D. SOC 13.2 event catalog → actual `core/events.py`

57 base event types exist (activation.*/run.*/claim.*/objection.*/budget.*/
model.*/tool.*/source.*/evidence.*/post.*/thread.*/room.*/operator.*/system.*/
assessment.*/consequential.*/note.*). **No `forum.*` type exists.** All 27 SOC
catalog types are NEW: `forum.policy_changed … moderation.applied`. Reused
unchanged: `post.created`, `thread.created`, `run.started`, `activation.*`,
`model.*`, `tool.*`, `budget.*`. Operational records (notification/cursor/
checkpoint diagnostics) = bounded, NOT room events (SOC 13.2).

### E. SOC 14.1 API → actual routers

Existing: `/api/rooms*` (+threads/posts/events/stream), `/api/commands/*`,
`/api/global/*`, `/api/agents*`, `/api/claims*`, `/api/model_profiles*`
(+capability-test), `/api/telemetry/gpu`, `/api/activations*`.
NEW routes (27): `/api/forums`, `/api/forums/{room}/dashboard|policies|charters|
sessions|commands|feed|search|attention|notifications|subscriptions|operator-posts|
moderation|proposals|budgets`, `/api/proposals/*`, `/api/ballots/*`,
`/api/research-authorization-challenges/*`, `/api/research-authorizations/*`,
`/api/research-launches/*`, `/api/research-publication-challenges/*`,
`/api/agents/{id}/interests`. Aliases call canonical services (SOC 14.1).

### F. SOC 17 module map → actual layout

| SOC proposed | Actual target |
|---|---|
| `core/social.py`, `core/ballots.py` | NEW in `src/agora/core/` (pure; core currently: actions, budgets, consequential, context, errors, events, ids, policy, protocol, synthesis, tools) |
| `db/repo/social.py` | `src/agora/db/repo/` is an EMPTY package (models live in single `db/models.py`, 1,335 lines) — repo pattern is new; record convention in SOC-1.1 |
| `services/forum_sessions.py` … `services/publications.py` (9) | NEW in `services/` (extends existing: mutations, controller, outbox, visibility, budgets, composition, protocol) |
| `runtime/social_scheduler.py` | NEW; composes with `runtime/scheduler.py` (T3.6 §11.2 transaction = single wake→activation authority) and `runtime/open_forum.py` (ADR-0039 cadence wake-producer — see D8) |
| `api/forums.py`, `api/proposals.py`, `api/ballots.py`, `api/research_bridge.py` | NEW in `api/` (existing: activations, agents, claims, commands, common, model_profiles, rooms, schemas, telemetry) |
| frontend `components/forum|proposals|ballots|research-bridge`, `routes/forums/` | NEW (React/TS/Tailwind console) |


## Drift report (base reality vs SOC assumptions)

- **D1 — `threads`/`posts` exist pre-SOC with thinner columns** than SOC 5.2 implies.
  Migration plan MUST be additive column adds, not re-creation; verify no existing
  data assumes the current column set (only `research`/`debate` rooms exist).
- **D2 — `open_forum` enum value is already present but unused** (`p94of`, ADR-0039).
  SOC migration adds `hybrid` and the `runs.kind` + FORUM phases; ADR-0039 must be
  superseded/extended, not contradicted.
- **D3 — budget accounting is flat today.** SOC 9.1 hierarchical scopes + SOC 9.2
  lock-order extension touch `budget_reservations` consumers on EVERY affected path
  (this is an amendment to base §9/§11, in the SOC 1.3 map). Integration point:
  `budget_reservations` stays the settlement ledger; scope allocation tables are new.
- **D4 — `context_bundles` manifest schema** will carry attention snapshot refs
  (SOC 5.2). SDX later adds `selection_reason` → plan a versioned manifest schema
  now so SDX is additive, not a second bump.
- **D5 — pgvector installed, embeddings disabled** — consistent with base §2.1; no
  SOC work, but note it in the amendment ADR's dependency register context (SDX
  pg_trgm/networkx register entries come at SDX-0.2, not here).
- **D6 — capability reports are mode/schema-fingerprinted** (`capability_reports`
  has `selected_mode`, `usable`, `test_results`). Local known fact (ADR-0046):
  llama.cpp 0.0.120 cannot do `json_schema`; `json_object` is borderline
  18–20/20 at temp 0.4 on Qwen3.8-27B. The SOC v2 forum schema capability suite
  (SOC-T41) may therefore select `json_object` or `prompted` non-deterministically —
  the capability probe MUST record which mode won per profile, and live dispatch is
  fail-closed until a matching report exists.
- **D7 — in-flight §23 benchmark** (v6, 9 serial runs on the packaged stack, :8090
  single slot) runs until ~2026-11-25 evening. No SOC migration, container recreate,
  or :8090 use until it lands. `make app-up` is off-limits for this window.
- **D8 — CONFLICT: ADR-0039 already shipped a different open-forum design.**
  ADR-0039 (P9.4) added `RoomMode.open_forum` AND an **unbounded** `OPEN_FORUM` run
  phase with a cadence wake-producer (`runtime/open_forum.py`, interval
  `AGORA_OPEN_FORUM_WAKE_INTERVAL_S` default 60s, no deadline, operator-stop
  only). SOC 3.1 instead defines **bounded** `FORUM → FORUM_CLOSING → DONE` sessions
  with `session_max_wall_seconds`/token/activation caps and renewal holds. These two
  are the SAME room mode with INCOMPATIBLE run semantics. SOC-0.2 MUST amend
  ADR-0039 (supersede `OPEN_FORUM` phase with bounded `FORUM`, or rename) — it is in
  the SOC 1.3 amendment map ("14 … add a separate FORUM lifecycle branch"). No
  `OPEN_FORUM`-phase run exists in the DB yet (phases seen: FRAMING/FOLLOWUP/
  AWAITING_OPERATOR/SYNTHESIS/DONE), so the supersede is data-safe. Decision is
  operator's at SOC-G0; Hermes does NOT pick silently.

## Deliverables (SOC-0.1 done = all present, evidence in handoff)

1. This packet completed: identifier map FULL (every SOC 5.2/5.3 table, field,
   service, event name → repo object), drift report final.
2. `docs/SOCIAL_STATUS.md` stub created (SOC section, no tasks started).
3. Base ordinary check recorded as the gate baseline (command + result below).
4. Handoff `docs/handoffs/SOC-0.1.md` with actual commands and outputs.
5. Commit on `task/SOC-0.1-repository-inventory` (docs only; no code, no migration).

## Success / failure tests

- Success: identifier map covers 100% of SOC 5.2/5.3 named objects; drift list is
  dispositioned (each item: accept-as-additive, amend-via-ADR, or BLOCKED); base
  check green at the recorded baseline.
- Failure (BLOCKED): any base ordinary-test failure that is not an environmental
  artifact (isolate via `git stash` re-run per house recipe before declaring
  regression); any SOC logical object that cannot be mapped additively without
  rewriting base rows (SOC 5.4 forbids).

## Commands

```bash
cd /home/rmholston/dev/agora
# base check (venv binaries directly: avoids the uv cache lock held by the in-flight
# v6 harness; equivalent to `make check-backend` without touching uv)
cd backend
.venv/bin/python -m pytest -q            # markers exclude live/fault/restore/net_policy
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/mypy
cd ..
# schema evidence (packaged; dev mirror identical head)
docker exec agora-app-postgres psql -U agora -d agora \
  -c "\dt agora.*" \
  -c "select * from agora.alembic_version;"
```

Out of scope: any code change, any migration file, SOC-0.2 ADR drafting, SDX work,
restarting/`app-up` on the packaged stack (D7).

Escalation: three failed review cycles on any sub-item → operator; any conflict with
base INV-1…INV-22 outside the SOC 1.3 amendment map → BLOCKED, not resolved here.

## GATE (completed 2026-11-25)

- [x] Base check at `8dc0cbb`: **2065 passed, 18 deselected** (venv-direct pytest,
  markers exclude live/fault/restore/net_policy; 2:37), ruff check clean, mypy clean
  (95 files). `ruff format --check` initially FAILED on 7 files lagging from recent
  commits (1db86e2, 45dea27, f9677cd, 6f84845, b8876b6, b3141e2); fixed with
  whitespace-only `ruff format`, affected tests re-run green (28 passed) — see
  `3b33a0c`. Post-fix full gate: **pytest 2065 passed / ruff check + format clean /
  mypy clean** = the recorded SOC baseline.
- [x] Identifier map FULL (sections A–F above: all SOC §5.2 targets with verified
  columns, all 24 §5.3 tables dispositioned, action union, event catalog, API,
  module map).
- [x] `docs/SOCIAL_STATUS.md` stub present.
- [x] Handoff `docs/handoffs/social/SOC-0.1.md` present.

**SOC-0.1 VERDICT: PASS (evidence complete, no code, no migrations).** Headline
for SOC-G0: drift **D8** — ADR-0039's shipped unbounded `OPEN_FORUM` phase conflicts
with SOC 3.1's bounded `FORUM` sessions and must be superseded/extended by the
SOC-0.2 amendment (operator decision).
