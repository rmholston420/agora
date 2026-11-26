# SOC-2 — Additive migration `soc1` + repository layer

**Gate:** SOC-G0 passed; SOC-1 core pure policies complete (`580e11b`).
**Branch:** `task/SOC-2-migration-soc1`. One packet, one diff.
**Plan source:** ADR-0061 "Migration plan" — one additive migration
(head `p98fix` → `soc1`): the 24 new tables (SOC 5.3), `runs.kind` default
`research_protocol`, rooms `renewal_hold_reason`/`archived_at`,
`resource_budget_scopes`/`reservation_allocations`, and the
`threads`/`posts` column adds. No edits to applied migrations.

## In-scope

1. **Migration `backend/migrations/versions/soc1_soc_social_schema.py`**
   (down_revision `p98fix`), house idempotent-guarded pattern (p97cons
   template): 24 `CREATE TABLE` (Map B, dependency-ordered), column-adds on
   the 7 tables that gain columns, and the §5.3 indexes / partial uniques.
   - Column-adds (§5.2): `rooms` (charter/policy version refs,
     `renewal_hold_reason`, `archived_at`, last session ref), `runs`
     (`kind` default `research_protocol` + `forum_policy_snapshot`),
     `run_members` (forum participation snapshot), `threads`
     (`persistent`, `tags`, `intent`, `locked_at`, `hidden_at`,
     `last_visible_activity_at`), `posts` (`intent`, `tags`,
     `moderation_state`, causal root/depth, origin session ref),
     `wake_items` (social attention ref, cause root/depth,
     eligibility/expiry, session binding), `agent_notes`
     (`scope_type` default `global_legacy`, scope ref, provenance).
   - No column adds on `activations`/`context_bundles`/
     `budget_reservations`: their SOC linkage is via the NEW tables
     (attention/cursors/checkpoints, reservation_allocations,
     launch_budget_envelopes) + versioned JSONB manifest content (§5.2),
     not new columns.
2. **ORM models** in `db/models.py` (single source of truth): the 24 new
   model classes + the 7 extended models. State columns are `String` +
   `CheckConstraint` (matches `runs.phase`/`synthesis_artifacts.state`);
   PKs `UUID(as_uuid=False)`; agent refs FK `agents.id`; `(scope,version)`
   uniques on the immutable version rows; the three §5.3 partial uniques
   (one open ballot per proposal, one nonterminal launch per authorization,
   one publication per launch/artifact).
3. **Schema test updates** (`tests/integration/test_schema.py`): table count
   45→69 (both the ORM assertion and the disposable-DB assertion),
   `test_make_migrate_idempotent` head `p98fix`→`soc1`, and pin the three
   SOC partial uniques + the FTS GIN.

## Out-of-scope

Repository CRUD (`db/repo/social.py`), services, API, UI, scheduler,
attention, budgets consumers, events. (SOC-3 onward.) The pure policy layer
already exists (SOC-1); this task is the schema substrate only.

## Acceptance

- `alembic upgrade head` on the disposable DB → 69 tables; `downgrade base`
  → 0; `upgrade head` again clean (§5.4 expand/backfill/validate — no
  rewrite of historical rows; existing runs read `research_protocol`).
- `test_schema.py` green: all 69 ORM tables present, created_at on every
  table, the three SOC partial uniques + FTS GIN exist, idempotent re-run.
- Full unit suite green (no regression) + ruff check/format + mypy clean.
- No :8090, no live inference. Dev DB (podman `agora-postgres` :5435) only;
  the packaged docker stack is untouched (round-of-record image).

## Escalation

A §5.3 table that cannot be created additively without rewriting base rows
→ BLOCKED (SOC 5.4). Three failed review cycles → operator.

## GATE — CLOSED (PASS)

- **Migration `soc1` live-verified** on the dev DB (podman `agora-postgres`
  :5435): `alembic upgrade head` → `soc1`; `alembic current` = `soc1`.
  Independent check: 69 tables in schema `agora`; all 9 SOC column-adds
  present on the 7 existing tables.
- **Disposable-DB cycle** (T1.1 acceptance, `test_disposable_downgrade_upgrade`):
  `upgrade head` → 69 tables, `downgrade base` → 0, `upgrade head` again clean.
- **24 new tables** created (Map B, dependency-ordered); **2 cycle-breaking
  deferred FKs** added (proposals→ballots ×2, research_authorizations→
  research_launches); **31 column-adds** on 7 existing tables (SOC 5.2);
  **9 new indexes** (2 partial uniques + lookups + 2 FTS GIN).
- **Partial uniques + GIN verified** by new schema tests
  (`test_soc_partial_uniques_exist`, `test_soc_fts_gin_indexes_exist`).
- **Schema test updates:** table count 45→69 (both ORM + disposable asserts),
  `test_make_migrate_idempotent` head `p98fix`→`soc1`, +2 SOC index tests.
- **Full canonical suite: 2105 passed / 18 deselected** (2103 SOC-1 baseline +
  2 new; zero regressions). ruff check + format + mypy (97 files) clean.
- No :8090, no live inference. Packaged docker stack untouched (round-of-record
  image); dev DB only.

**SOC-2 VERDICT: PASS** — additive social schema substrate in place; the pure
policy layer (SOC-1) + schema (SOC-2) now support SOC-3 (sessions/controls).
