# SOC-2 Handoff — additive migration `soc1` (social schema substrate)

**Commit:** branch `task/SOC-2-migration-soc1`, merged to `main`.
**Gate:** SOC-1 core pure policies complete; ADR-0061 migration plan.
**Files:** `backend/migrations/versions/soc1_soc_social_schema.py`,
`backend/src/agora/db/models.py` (24 new model classes + 7 extended),
`backend/tests/integration/test_schema.py`.

## What exists now (SOC-2 surface)

Migration **`soc1`** (down_revision `p98fix`), house idempotent-guarded
pattern (p97cons template):

- **24 NEW tables** (SOC 5.3 / Map B), dependency-ordered:
  `forum_charter_versions`, `forum_policy_versions`,
  `agent_interest_versions`, `subscriptions`, `social_notifications`,
  `social_attention`, `agent_read_cursors`, `social_checkpoints`,
  `post_reactions`, `proposals`, `proposal_versions`, `ballots`,
  `ballot_electorate`, `ballot_votes`, `ballot_vote_history`,
  `research_authorizations`, `research_launches`,
  `research_launch_exposures`, `research_publications`,
  `forum_session_summaries`, `social_moderation_actions`,
  `resource_budget_scopes`, `reservation_allocations`,
  `launch_budget_envelopes`.
- **2 cycle-breaking deferred FKs** (after both sides exist):
  `proposals.active_ballot_id`/`last_completed_ballot_id` → `ballots`;
  `research_authorizations.consumed_launch_id` → `research_launches`.
- **31 column-adds** on 7 existing tables (SOC 5.2 / Map A):
  `rooms` (5: charter/policy version refs, `renewal_hold_reason`,
  `last_session_run_id`, `archived_at`), `runs` (2: `kind` default
  `research_protocol`, `forum_policy_snapshot`), `run_members` (1:
  `forum_participation`), `threads` (7: persistent, tags, intent, locked,
  hidden, last_visible_activity, tsv), `posts` (7: intent, tags,
  moderation_state, causal_root/depth, origin_session_run_id, tsv),
  `wake_items` (6: social_attention, causal_root/depth, eligible/expiry,
  session_run_id), `agent_notes` (3: scope_type default `global_legacy`,
  scope_ref, provenance).
- **9 new indexes**: 2 partial uniques
  (`uq_ballots_one_open_per_proposal`,
  `uq_research_launches_one_nonterminal_per_authorization`) + lookups
  (subscriptions target, notifications recipient/state, attention eligible,
  proposals room/state, ballots state/deadline, auths expiry/state) + 2 FTS
  GIN (`ix_posts_tsv`, `ix_threads_tsv`).

**No column adds** on `activations`/`context_bundles`/`budget_reservations`:
their SOC linkage is via the NEW tables + versioned JSONB manifest content
(SOC 5.2), not new columns.

## Invariants honored

- SOC 5.4 expand/backfill/validate — no historical row rewritten; existing
  runs read `research_protocol`; base research lifecycle untouched.
- ORM = single source of truth (T1.1 `create_all` and `soc1` converge); the
  migration guards every object so a create_all'd disposable DB and a
  pre-SOC-head chain both reach the same schema.
- Downgrade drops only the new objects (new tables + SOC-added columns); a
  populated social schema is NOT downgraded in place (forward fix/restore).

## Tests

`tests/integration/test_schema.py`:
- table count 45→69 (ORM assertion + disposable-DB assertion).
- `test_make_migrate_idempotent` head `p98fix`→`soc1`.
- NEW `test_soc_partial_uniques_exist` (2 partial uniques are partial+unique).
- NEW `test_soc_fts_gin_indexes_exist` (2 GIN).
- Disposable cycle `test_disposable_downgrade_upgrade`: upgrade→69,
  downgrade base→0, upgrade→head.

**Gate:** 35/35 schema tests; full canonical **2105 passed / 18 deselected**
(2103 SOC-1 + 2 new; zero regressions); ruff check + format + mypy (97 files)
clean. No :8090. Dev DB (podman) only — packaged docker stack untouched.

## Open questions / next (SOC-3+)

- **SOC-3** (sessions + controls): `services/forum_sessions.py` +
  `services/forum_controls.py` on the new schema; drives
  `rooms.renewal_hold_reason`/`archived_at`, `runs.kind=forum_session`,
  `forum_session_summaries`.
- `db/repo/social.py` repository layer (Map F: `db/repo/` is currently an
  empty package — the repo pattern is NEW; record the convention here when
  SOC-3 lands it).
- `context_bundles` manifest version bump (attention snapshot ref) is
  content-level, SOC-5 (attention/scheduler) — not a column.
- ADR-0039 `OPEN_FORUM` retirement is code-side (enum + permissions row +
  `runtime/open_forum.py`), NOT part of this schema substrate — tracked at
  SOC-3 (Option A already approved at SOC-G0).
