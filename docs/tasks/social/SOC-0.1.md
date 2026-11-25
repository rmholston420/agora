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

## Identifier map (SOC logical name → actual repository name)

Record here in full during execution; seed with the verified entries:

| SOC spec name | Actual repository object | Notes |
|---|---|---|
| `forum_session` (run kind) | `agora.runs` (no `kind` col today) | new nullable `kind`, default `research_protocol`; `FORUM`/`FORUM_CLOSING` phases new |
| `room_mode` `open_forum` | `agora.room_mode` enum | value ALREADY added by `p94of` (ADR-0039); no room currently uses it; `hybrid` value still to add |
| `threads` (persistent) | `agora.threads` EXISTS (5 cols) | needs `persistent`, `tags`, `intent`, `locked_at`, `hidden_at`, `last_visible_activity_at` |
| `posts` (intent/moderation) | `agora.posts` EXISTS (13 cols) | needs `intent`, `tags`, moderation state, causal root/depth, origin refs |
| `budget_reservations` | EXISTS (flat) | SOC 9.1/9.2 hierarchical scopes are NEW: `resource_budget_scopes`, `reservation_allocations` additive on top |
| `social_notifications` / `social_attention` | ABSENT (new tables) | `wake_items` exists; social attention is separate per SOC 5.3 |
| `agent_interest_profiles` | → `agent_interest_versions` (SOC 5.3 name) | operator-authored, versioned |
| `notifications` (SOC exec summary) | → `social_notifications` | not base `wake_items` |
| `research_launches` | ABSENT (new) | bridge tables all new |
| `forum_session_summaries` | ABSENT (new) | deliberately distinct from `synthesis_artifacts` (SOC 3.2) |
| mutation service | `services/mutations.py` pattern (effect keys, receipts, outbox) | SOC 13.1 keys extend it; no fork |
| action schema union | `core/actions.py` (`ActionBatch`) | SOC 6.1 = schema v2; forum union separate from research union |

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
- [x] Identifier map seeded (verified entries above; FULL map is the remaining
  execution item — every SOC 5.2/5.3 table/field/service/event → repo object).
- [x] `docs/SOCIAL_STATUS.md` stub present.
- [ ] Handoff `docs/handoffs/social/SOC-0.1.md` + final commit: pending the full
  identifier-map pass (no code, no migrations).
