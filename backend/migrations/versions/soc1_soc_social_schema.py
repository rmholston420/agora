"""SOC-2 / ADR-0061: Social Research Commons — additive social schema

One additive migration (head ``p98fix`` -> ``soc1``) per the ADR-0061
migration plan:

* the 24 NEW tables (SOC 5.3 / Map B): forum charter/policy versions,
  agent interest versions, subscriptions, social notifications/attention,
  read cursors, checkpoints, post reactions, proposals + versions, ballots +
  electorate + votes + vote history, research authorizations + launches +
  exposures + publications, forum session summaries, moderation actions,
  resource budget scopes + reservation allocations + launch envelopes.
* column-adds on the 7 EXISTING tables (SOC 5.2 / Map A):
  ``rooms`` (charter/policy refs, renewal hold, last session, archived_at),
  ``runs`` (``kind`` default ``research_protocol`` + forum policy snapshot),
  ``run_members`` (forum participation snapshot), ``threads``
  (persistent/tags/intent/locked/hidden/last-activity + FTS), ``posts``
  (intent/tags/moderation/causal/origin + FTS), ``wake_items``
  (social attention + causal + eligibility/expiry + session binding),
  ``agent_notes`` (scope_type default ``global_legacy`` + scope ref +
  provenance).

Additive-only: every existing row is untouched; existing runs read as
``research_protocol`` (the ``runs.kind`` default) and the base research
lifecycle is unchanged on that kind. ``activations``/``context_bundles``/
``budget_reservations`` gain NO columns — their SOC linkage is via the NEW
tables (attention/cursors/checkpoints, reservation_allocations,
launch_budget_envelopes) + versioned JSONB manifest content (SOC 5.2), not
new columns.

Two FK cycles are broken with deferred ``ALTER TABLE ... ADD CONSTRAINT``
after both sides exist: ``proposals.active_ballot_id``/``last_completed_
ballot_id`` -> ``ballots``, and ``research_authorizations.consumed_launch_id``
-> ``research_launches`` (mirrors the base T1.1 separate-FK approach).

Idempotent: the dev schema is disposable and the initial ``create_all``
migration (T1.1) already materializes every table and column from the ORM —
it shares one schema with these. So the upgrade guards every object
(table / column / index / FK constraint) against a prior create_all or
re-run, and creates (or backfills) only what a chain that started from the
pre-SOC head lacks.

Downgrade: drops the 24 new tables (children first) and the SOC-added
columns, leaving the pre-``soc1`` schema. Per SOC 5.4 the dev schema is
disposable; a populated social schema is NOT downgraded in place — rollback
uses a compatible forward fix or coordinated restore.

Revision ID: soc1
Revises: p98fix
Create Date: 2026-11-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "soc1"
down_revision: str | None = "p98fix"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# ---------------------------------------------------------------------------
# New tables (SOC 5.3 / Map B) — (name, CREATE TABLE DDL) in dependency order
# (parent before child). ``proposals`` and ``research_authorizations`` omit
# their cycle-crossing FKs here; those are added as deferred constraints
# below after ``ballots`` / ``research_launches`` exist.
# ---------------------------------------------------------------------------
_CREATE_TABLES: tuple[tuple[str, str], ...] = (
    (
        "forum_charter_versions",
        """
        CREATE TABLE forum_charter_versions (
            id          UUID PRIMARY KEY,
            room_id     UUID NOT NULL REFERENCES rooms (id) ON DELETE CASCADE,
            version     VARCHAR(64) NOT NULL,
            title       VARCHAR(256) NOT NULL,
            charter     JSONB NOT NULL,
            sha256      VARCHAR(64) NOT NULL,
            created_by  VARCHAR(128) NOT NULL,
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_forum_charter_version UNIQUE (room_id, version)
        )
        """,
    ),
    (
        "forum_policy_versions",
        """
        CREATE TABLE forum_policy_versions (
            id          UUID PRIMARY KEY,
            room_id     UUID NOT NULL REFERENCES rooms (id) ON DELETE CASCADE,
            version     VARCHAR(64) NOT NULL,
            policy      JSONB NOT NULL,
            sha256      VARCHAR(64) NOT NULL,
            created_by  VARCHAR(128) NOT NULL,
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_forum_policy_version UNIQUE (room_id, version)
        )
        """,
    ),
    (
        "agent_interest_versions",
        """
        CREATE TABLE agent_interest_versions (
            id          UUID PRIMARY KEY,
            agent_id    UUID NOT NULL REFERENCES agents (id) ON DELETE CASCADE,
            version     VARCHAR(64) NOT NULL,
            tags        JSONB NOT NULL DEFAULT '[]',
            topics      JSONB NOT NULL DEFAULT '[]',
            exploration BOOLEAN NOT NULL DEFAULT false,
            sha256      VARCHAR(64) NOT NULL,
            created_by  VARCHAR(128) NOT NULL,
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_agent_interest_version UNIQUE (agent_id, version)
        )
        """,
    ),
    (
        "subscriptions",
        """
        CREATE TABLE subscriptions (
            id              UUID PRIMARY KEY,
            agent_id        UUID NOT NULL REFERENCES agents (id) ON DELETE CASCADE,
            source_room_id  UUID NOT NULL REFERENCES rooms (id) ON DELETE CASCADE,
            target_type     VARCHAR(16) NOT NULL,
            target_id       VARCHAR(128) NOT NULL,
            enabled         BOOLEAN NOT NULL DEFAULT true,
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_subscription
                UNIQUE (agent_id, source_room_id, target_type, target_id),
            CONSTRAINT ck_subscription_target_type
                CHECK (target_type IN ('room', 'thread', 'agent'))
        )
        """,
    ),
    (
        "social_notifications",
        """
        CREATE TABLE social_notifications (
            id              UUID PRIMARY KEY,
            room_id         UUID NOT NULL REFERENCES rooms (id) ON DELETE CASCADE,
            recipient_id    UUID NOT NULL REFERENCES agents (id) ON DELETE CASCADE,
            source_event_id UUID REFERENCES events (id) ON DELETE SET NULL,
            source_room_seq BIGINT,
            group_key       VARCHAR(128) NOT NULL,
            kind            VARCHAR(64) NOT NULL,
            target_type     VARCHAR(16),
            target_id       VARCHAR(128),
            state           VARCHAR(16) NOT NULL DEFAULT 'unread',
            cause           JSONB NOT NULL DEFAULT '{}',
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_social_notification
                UNIQUE (recipient_id, source_event_id, kind, target_id),
            CONSTRAINT ck_social_notification_state
                CHECK (state IN ('unread', 'seen', 'suppressed', 'expired'))
        )
        """,
    ),
    (
        "social_attention",
        """
        CREATE TABLE social_attention (
            id                  UUID PRIMARY KEY,
            room_id             UUID NOT NULL REFERENCES rooms (id) ON DELETE CASCADE,
            agent_id            UUID NOT NULL REFERENCES agents (id) ON DELETE CASCADE,
            group_key           VARCHAR(128) NOT NULL,
            latest_event_seq    BIGINT NOT NULL DEFAULT 0,
            not_before          TIMESTAMPTZ,
            expires_at          TIMESTAMPTZ,
            reason_priority     INTEGER NOT NULL DEFAULT 0,
            state               VARCHAR(16) NOT NULL DEFAULT 'pending',
            owning_activation_id UUID REFERENCES activations (id) ON DELETE SET NULL,
            last_seen_context   JSONB NOT NULL DEFAULT '{}',
            created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_social_attention UNIQUE (room_id, agent_id, group_key),
            CONSTRAINT ck_social_attention_state
                CHECK (state IN ('pending', 'claimed', 'deferred', 'done'))
        )
        """,
    ),
    (
        "agent_read_cursors",
        """
        CREATE TABLE agent_read_cursors (
            id                 UUID PRIMARY KEY,
            room_id            UUID NOT NULL REFERENCES rooms (id) ON DELETE CASCADE,
            agent_id           UUID NOT NULL REFERENCES agents (id) ON DELETE CASCADE,
            thread_id          UUID REFERENCES threads (id) ON DELETE CASCADE,
            last_inspected_seq BIGINT NOT NULL DEFAULT 0,
            created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_agent_read_cursor UNIQUE (room_id, agent_id, thread_id)
        )
        """,
    ),
    (
        "social_checkpoints",
        """
        CREATE TABLE social_checkpoints (
            id              UUID PRIMARY KEY,
            room_id         UUID NOT NULL REFERENCES rooms (id) ON DELETE CASCADE,
            agent_id        UUID NOT NULL REFERENCES agents (id) ON DELETE CASCADE,
            checkpoint_type VARCHAR(32) NOT NULL,
            next_due        TIMESTAMPTZ,
            last_claimed    TIMESTAMPTZ,
            jitter_seed     INTEGER,
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_social_checkpoint
                UNIQUE (room_id, agent_id, checkpoint_type)
        )
        """,
    ),
    (
        "post_reactions",
        """
        CREATE TABLE post_reactions (
            id          UUID PRIMARY KEY,
            room_id     UUID NOT NULL REFERENCES rooms (id) ON DELETE CASCADE,
            post_id     UUID NOT NULL REFERENCES posts (id) ON DELETE CASCADE,
            agent_id    UUID NOT NULL REFERENCES agents (id) ON DELETE CASCADE,
            reaction    VARCHAR(32) NOT NULL,
            enabled     BOOLEAN NOT NULL DEFAULT true,
            last_effect VARCHAR(256),
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_post_reaction UNIQUE (room_id, post_id, agent_id, reaction)
        )
        """,
    ),
    # Cycle side 1: proposals references ballots (active/last ballot) — those
    # two FKs are added after ``ballots`` is created (see _DEFERRED_FKS).
    (
        "proposals",
        """
        CREATE TABLE proposals (
            id                       UUID PRIMARY KEY,
            room_id                  UUID NOT NULL REFERENCES rooms (id) ON DELETE CASCADE,
            origin_thread_id         UUID REFERENCES threads (id) ON DELETE SET NULL,
            author_id                UUID REFERENCES agents (id) ON DELETE SET NULL,
            current_version          INTEGER NOT NULL DEFAULT 1,
            lifecycle_state          VARCHAR(16) NOT NULL DEFAULT 'draft',
            active_ballot_id         UUID,
            last_completed_ballot_id UUID,
            version                  INTEGER NOT NULL DEFAULT 1,
            created_at               TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_proposal_state
                CHECK (lifecycle_state IN
                    ('draft', 'discussion', 'ballot_open', 'recommended',
                     'rejected', 'expired', 'withdrawn'))
        )
        """,
    ),
    (
        "proposal_versions",
        """
        CREATE TABLE proposal_versions (
            id              UUID PRIMARY KEY,
            proposal_id     UUID NOT NULL REFERENCES proposals (id) ON DELETE CASCADE,
            version         INTEGER NOT NULL,
            content         JSONB NOT NULL,
            sha256          VARCHAR(64) NOT NULL,
            origin_context  JSONB NOT NULL DEFAULT '{}',
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_proposal_version UNIQUE (proposal_id, version)
        )
        """,
    ),
    # Cycle side 2: ballots references proposals (no cycle back — the cycle
    # is proposals -> ballots, added as a deferred FK below).
    (
        "ballots",
        """
        CREATE TABLE ballots (
            id              UUID PRIMARY KEY,
            proposal_id     UUID NOT NULL REFERENCES proposals (id) ON DELETE CASCADE,
            proposal_version INTEGER NOT NULL,
            policy_snapshot JSONB NOT NULL,
            opens_at        TIMESTAMPTZ NOT NULL,
            closes_at       TIMESTAMPTZ NOT NULL,
            state           VARCHAR(8) NOT NULL DEFAULT 'open',
            outcome         VARCHAR(16),
            closure_counts  JSONB NOT NULL DEFAULT '{}',
            version         INTEGER NOT NULL DEFAULT 1,
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_ballot_state CHECK (state IN ('open', 'closed', 'cancelled')),
            CONSTRAINT ck_ballot_outcome CHECK (outcome IN ('recommended', 'rejected', 'expired'))
        )
        """,
    ),
    (
        "ballot_electorate",
        """
        CREATE TABLE ballot_electorate (
            id                   UUID PRIMARY KEY,
            ballot_id            UUID NOT NULL REFERENCES ballots (id) ON DELETE CASCADE,
            agent_id             UUID NOT NULL REFERENCES agents (id) ON DELETE CASCADE,
            profile_version_id   UUID REFERENCES model_profile_versions (id) ON DELETE SET NULL,
            instruction_version_id UUID REFERENCES agent_instruction_versions (id) ON DELETE SET NULL,
            eligible             BOOLEAN NOT NULL DEFAULT true,
            voting_role          JSONB NOT NULL DEFAULT '{}',
            created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_ballot_electorate UNIQUE (ballot_id, agent_id)
        )
        """,
    ),
    (
        "ballot_votes",
        """
        CREATE TABLE ballot_votes (
            id          UUID PRIMARY KEY,
            ballot_id   UUID NOT NULL REFERENCES ballots (id) ON DELETE CASCADE,
            agent_id    UUID NOT NULL REFERENCES agents (id) ON DELETE CASCADE,
            choice      VARCHAR(16) NOT NULL,
            rationale   TEXT,
            revision    INTEGER NOT NULL DEFAULT 1,
            active      BOOLEAN NOT NULL DEFAULT true,
            last_effect VARCHAR(256),
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_ballot_vote UNIQUE (ballot_id, agent_id),
            CONSTRAINT ck_ballot_vote_choice CHECK (choice IN ('approve', 'reject', 'abstain'))
        )
        """,
    ),
    (
        "ballot_vote_history",
        """
        CREATE TABLE ballot_vote_history (
            id          UUID PRIMARY KEY,
            ballot_id   UUID NOT NULL REFERENCES ballots (id) ON DELETE CASCADE,
            agent_id    UUID NOT NULL REFERENCES agents (id) ON DELETE CASCADE,
            revision    INTEGER NOT NULL,
            choice      VARCHAR(16) NOT NULL,
            rationale   TEXT,
            last_effect VARCHAR(256),
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_ballot_vote_history UNIQUE (ballot_id, agent_id, revision),
            CONSTRAINT ck_ballot_vote_history_choice
                CHECK (choice IN ('approve', 'reject', 'abstain', 'withdrawn'))
        )
        """,
    ),
    # Cycle side 3: research_authorizations references research_launches
    # (consumed_launch_id) — that FK is added after ``research_launches``
    # is created (see _DEFERRED_FKS).
    (
        "research_authorizations",
        """
        CREATE TABLE research_authorizations (
            id               UUID PRIMARY KEY,
            room_id          UUID NOT NULL REFERENCES rooms (id) ON DELETE CASCADE,
            proposal_id      UUID NOT NULL REFERENCES proposals (id) ON DELETE CASCADE,
            proposal_version INTEGER NOT NULL,
            ballot_id        UUID REFERENCES ballots (id) ON DELETE SET NULL,
            launch_payload   JSONB NOT NULL,
            payload_sha256   VARCHAR(64) NOT NULL,
            expires_at       TIMESTAMPTZ,
            state            VARCHAR(16) NOT NULL DEFAULT 'pending',
            operator_actor   VARCHAR(128) NOT NULL,
            consumed_launch_id UUID,
            created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_research_authorization_state
                CHECK (state IN ('pending', 'consumed', 'revoked', 'expired'))
        )
        """,
    ),
    (
        "research_launches",
        """
        CREATE TABLE research_launches (
            id               UUID PRIMARY KEY,
            authorization_id UUID NOT NULL
                REFERENCES research_authorizations (id) ON DELETE CASCADE,
            origin_room_id   UUID REFERENCES rooms (id) ON DELETE SET NULL,
            origin_thread_id UUID REFERENCES threads (id) ON DELETE SET NULL,
            origin_proposal_id UUID REFERENCES proposals (id) ON DELETE SET NULL,
            child_room_id    UUID REFERENCES rooms (id) ON DELETE SET NULL,
            child_run_id     UUID REFERENCES runs (id) ON DELETE SET NULL,
            status           VARCHAR(16) NOT NULL DEFAULT 'requested',
            payload_sha256   VARCHAR(64) NOT NULL,
            errors           JSONB NOT NULL DEFAULT '{}',
            created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_research_launch_status
                CHECK (status IN ('requested', 'launched', 'failed', 'cancelled'))
        )
        """,
    ),
    (
        "research_launch_exposures",
        """
        CREATE TABLE research_launch_exposures (
            id                UUID PRIMARY KEY,
            launch_id         UUID NOT NULL
                REFERENCES research_launches (id) ON DELETE CASCADE,
            agent_id          UUID NOT NULL REFERENCES agents (id) ON DELETE CASCADE,
            known_exposures   JSONB NOT NULL DEFAULT '[]',
            summary           TEXT,
            unknown           BOOLEAN NOT NULL DEFAULT false,
            brief_sha256      VARCHAR(64),
            created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_research_launch_exposure UNIQUE (launch_id, agent_id)
        )
        """,
    ),
    (
        "research_publications",
        """
        CREATE TABLE research_publications (
            id              UUID PRIMARY KEY,
            launch_id       UUID NOT NULL
                REFERENCES research_launches (id) ON DELETE CASCADE,
            artifact_id     UUID NOT NULL
                REFERENCES synthesis_artifacts (id) ON DELETE CASCADE,
            manifest        JSONB NOT NULL,
            manifest_sha256 VARCHAR(64) NOT NULL,
            origin_post_id  UUID REFERENCES posts (id) ON DELETE SET NULL,
            state           VARCHAR(16) NOT NULL DEFAULT 'pending',
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_research_publication UNIQUE (launch_id, artifact_id),
            CONSTRAINT ck_research_publication_state
                CHECK (state IN ('pending', 'published', 'blocked'))
        )
        """,
    ),
    (
        "forum_session_summaries",
        """
        CREATE TABLE forum_session_summaries (
            id                   UUID PRIMARY KEY,
            run_id               UUID NOT NULL REFERENCES runs (id) ON DELETE CASCADE,
            committed_seq        BIGINT NOT NULL,
            payload              JSONB NOT NULL,
            resource_uncertainty JSONB NOT NULL DEFAULT '{}',
            created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_forum_session_summary_run UNIQUE (run_id)
        )
        """,
    ),
    (
        "social_moderation_actions",
        """
        CREATE TABLE social_moderation_actions (
            id          UUID PRIMARY KEY,
            room_id     UUID NOT NULL REFERENCES rooms (id) ON DELETE CASCADE,
            target_type VARCHAR(16) NOT NULL,
            target_id   VARCHAR(128) NOT NULL,
            operator    VARCHAR(128) NOT NULL,
            reason      TEXT NOT NULL,
            action      VARCHAR(32) NOT NULL,
            prior_state JSONB NOT NULL DEFAULT '{}',
            new_state   JSONB NOT NULL DEFAULT '{}',
            last_effect VARCHAR(256),
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """,
    ),
    (
        "resource_budget_scopes",
        """
        CREATE TABLE resource_budget_scopes (
            id           UUID PRIMARY KEY,
            scope_type   VARCHAR(16) NOT NULL,
            scope_key    VARCHAR(128) NOT NULL,
            window_start TIMESTAMPTZ,
            window_end   TIMESTAMPTZ,
            ceilings     JSONB NOT NULL DEFAULT '{}',
            spent        JSONB NOT NULL DEFAULT '{}',
            reserved     JSONB NOT NULL DEFAULT '{}',
            version      INTEGER NOT NULL DEFAULT 1,
            created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_resource_budget_scope
                UNIQUE (scope_type, scope_key, window_start, window_end)
        )
        """,
    ),
    (
        "reservation_allocations",
        """
        CREATE TABLE reservation_allocations (
            id             UUID PRIMARY KEY,
            reservation_id UUID NOT NULL
                REFERENCES budget_reservations (id) ON DELETE CASCADE,
            scope_id       UUID NOT NULL
                REFERENCES resource_budget_scopes (id) ON DELETE CASCADE,
            resource       VARCHAR(32) NOT NULL,
            reserved       BIGINT NOT NULL DEFAULT 0,
            settled        BIGINT NOT NULL DEFAULT 0,
            uncertain      BIGINT NOT NULL DEFAULT 0,
            created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_reservation_allocation
                UNIQUE (reservation_id, scope_id, resource)
        )
        """,
    ),
    (
        "launch_budget_envelopes",
        """
        CREATE TABLE launch_budget_envelopes (
            id               UUID PRIMARY KEY,
            authorization_id UUID NOT NULL
                REFERENCES research_authorizations (id) ON DELETE CASCADE,
            resource         VARCHAR(32) NOT NULL,
            allocated        BIGINT NOT NULL DEFAULT 0,
            spent            BIGINT NOT NULL DEFAULT 0,
            reserved         BIGINT NOT NULL DEFAULT 0,
            created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_launch_budget_envelope
                UNIQUE (authorization_id, resource)
        )
        """,
    ),
)

# Deferred FKs breaking the two cycles (added after both tables exist).
_DEFERRED_FKS: tuple[str, ...] = (
    "ALTER TABLE proposals ADD CONSTRAINT fk_proposal_active_ballot "
    "FOREIGN KEY (active_ballot_id) REFERENCES ballots (id) ON DELETE SET NULL",
    "ALTER TABLE proposals ADD CONSTRAINT fk_proposal_last_completed_ballot "
    "FOREIGN KEY (last_completed_ballot_id) REFERENCES ballots (id) ON DELETE SET NULL",
    "ALTER TABLE research_authorizations ADD CONSTRAINT fk_research_auth_consumed_launch "
    "FOREIGN KEY (consumed_launch_id) REFERENCES research_launches (id) ON DELETE SET NULL",
)

# Column-adds on existing tables (SOC 5.2 / Map A) — (table, column, DDL).
# Each is guarded against a prior create_all / re-run.
_ADD_COLUMNS: tuple[tuple[str, str, str], ...] = (
    # rooms
    (
        "rooms",
        "current_charter_version_id",
        "ADD COLUMN current_charter_version_id UUID "
        "REFERENCES forum_charter_versions (id) ON DELETE SET NULL",
    ),
    (
        "rooms",
        "current_policy_version_id",
        "ADD COLUMN current_policy_version_id UUID REFERENCES forum_policy_versions (id) ON DELETE SET NULL",
    ),
    ("rooms", "renewal_hold_reason", "ADD COLUMN renewal_hold_reason VARCHAR(64)"),
    (
        "rooms",
        "last_session_run_id",
        "ADD COLUMN last_session_run_id UUID REFERENCES runs (id) ON DELETE SET NULL",
    ),
    ("rooms", "archived_at", "ADD COLUMN archived_at TIMESTAMPTZ"),
    # runs — kind backfills existing rows to research_protocol (SOC 5.4).
    ("runs", "kind", "ADD COLUMN kind VARCHAR(32) NOT NULL DEFAULT 'research_protocol'"),
    ("runs", "forum_policy_snapshot", "ADD COLUMN forum_policy_snapshot JSONB"),
    # run_members
    ("run_members", "forum_participation", "ADD COLUMN forum_participation JSONB"),
    # threads
    ("threads", "persistent", "ADD COLUMN persistent BOOLEAN NOT NULL DEFAULT false"),
    ("threads", "tags", "ADD COLUMN tags JSONB NOT NULL DEFAULT '[]'"),
    ("threads", "intent", "ADD COLUMN intent VARCHAR(32)"),
    ("threads", "locked_at", "ADD COLUMN locked_at TIMESTAMPTZ"),
    ("threads", "hidden_at", "ADD COLUMN hidden_at TIMESTAMPTZ"),
    ("threads", "last_visible_activity_at", "ADD COLUMN last_visible_activity_at TIMESTAMPTZ"),
    ("threads", "tsv", "ADD COLUMN tsv TSVECTOR"),
    # posts
    ("posts", "intent", "ADD COLUMN intent VARCHAR(32)"),
    ("posts", "tags", "ADD COLUMN tags JSONB NOT NULL DEFAULT '[]'"),
    ("posts", "moderation_state", "ADD COLUMN moderation_state VARCHAR(16) NOT NULL DEFAULT 'visible'"),
    ("posts", "causal_root_id", "ADD COLUMN causal_root_id UUID"),
    ("posts", "causal_depth", "ADD COLUMN causal_depth INTEGER NOT NULL DEFAULT 0"),
    (
        "posts",
        "origin_session_run_id",
        "ADD COLUMN origin_session_run_id UUID REFERENCES runs (id) ON DELETE SET NULL",
    ),
    ("posts", "tsv", "ADD COLUMN tsv TSVECTOR"),
    # wake_items
    (
        "wake_items",
        "social_attention_id",
        "ADD COLUMN social_attention_id UUID REFERENCES social_attention (id) ON DELETE SET NULL",
    ),
    ("wake_items", "causal_root_id", "ADD COLUMN causal_root_id VARCHAR(128)"),
    ("wake_items", "causal_depth", "ADD COLUMN causal_depth INTEGER NOT NULL DEFAULT 0"),
    ("wake_items", "eligible_at", "ADD COLUMN eligible_at TIMESTAMPTZ"),
    ("wake_items", "expires_at", "ADD COLUMN expires_at TIMESTAMPTZ"),
    (
        "wake_items",
        "session_run_id",
        "ADD COLUMN session_run_id UUID REFERENCES runs (id) ON DELETE SET NULL",
    ),
    # agent_notes — scope_type backfills existing rows to global_legacy.
    ("agent_notes", "scope_type", "ADD COLUMN scope_type VARCHAR(16) NOT NULL DEFAULT 'global_legacy'"),
    ("agent_notes", "scope_ref_id", "ADD COLUMN scope_ref_id VARCHAR(128)"),
    ("agent_notes", "provenance", "ADD COLUMN provenance JSONB NOT NULL DEFAULT '{}'"),
)

# SOC 5.3 indexes — (name, DDL). Partial uniques + lookups + FTS GIN.
_CREATE_INDEXES: tuple[tuple[str, str], ...] = (
    # lookups
    (
        "ix_subscriptions_target",
        "CREATE INDEX ix_subscriptions_target ON subscriptions (target_type, target_id)",
    ),
    (
        "ix_social_notifications_recipient_state",
        "CREATE INDEX ix_social_notifications_recipient_state "
        "ON social_notifications (recipient_id, state, created_at)",
    ),
    (
        "ix_social_attention_eligible",
        "CREATE INDEX ix_social_attention_eligible ON social_attention (room_id, state, reason_priority)",
    ),
    (
        "ix_proposals_room_state",
        "CREATE INDEX ix_proposals_room_state ON proposals (room_id, lifecycle_state)",
    ),
    ("ix_ballots_state_deadline", "CREATE INDEX ix_ballots_state_deadline ON ballots (state, closes_at)"),
    (
        "ix_research_authorizations_expiry_state",
        "CREATE INDEX ix_research_authorizations_expiry_state ON research_authorizations (state, expires_at)",
    ),
    # partial uniques
    (
        "uq_ballots_one_open_per_proposal",
        "CREATE UNIQUE INDEX uq_ballots_one_open_per_proposal ON ballots (proposal_id) WHERE state = 'open'",
    ),
    (
        "uq_research_launches_one_nonterminal_per_authorization",
        "CREATE UNIQUE INDEX uq_research_launches_one_nonterminal_per_authorization "
        "ON research_launches (authorization_id) "
        "WHERE status IN ('requested', 'launched')",
    ),
    # FTS GIN (visible forum post/thread search)
    ("ix_posts_tsv", "CREATE INDEX ix_posts_tsv ON posts USING gin (tsv)"),
    ("ix_threads_tsv", "CREATE INDEX ix_threads_tsv ON threads USING gin (tsv)"),
)

# Drop order in downgrade: children first (new tables only).
_TABLES_DROP_ORDER = (
    "launch_budget_envelopes",
    "reservation_allocations",
    "resource_budget_scopes",
    "social_moderation_actions",
    "forum_session_summaries",
    "research_publications",
    "research_launch_exposures",
    "research_launches",
    "research_authorizations",
    "ballot_vote_history",
    "ballot_votes",
    "ballot_electorate",
    "ballots",
    "proposal_versions",
    "proposals",
    "post_reactions",
    "social_checkpoints",
    "agent_read_cursors",
    "social_attention",
    "social_notifications",
    "subscriptions",
    "agent_interest_versions",
    "forum_policy_versions",
    "forum_charter_versions",
)


def _has_table(conn: sa.engine.Connection, table: str) -> bool:
    row = conn.execute(
        sa.text("SELECT 1 FROM information_schema.tables WHERE table_name = :t"),
        {"t": table},
    ).first()
    return row is not None


def _has_column(conn: sa.engine.Connection, table: str, col: str) -> bool:
    row = conn.execute(
        sa.text("SELECT 1 FROM information_schema.columns WHERE table_name = :t AND column_name = :c"),
        {"t": table, "c": col},
    ).first()
    return row is not None


def _has_index(conn: sa.engine.Connection, idx: str) -> bool:
    row = conn.execute(sa.text("SELECT 1 FROM pg_indexes WHERE indexname = :i"), {"i": idx}).first()
    return row is not None


def _has_constraint(conn: sa.engine.Connection, name: str) -> bool:
    row = conn.execute(sa.text("SELECT 1 FROM pg_constraint WHERE conname = :c"), {"c": name}).first()
    return row is not None


def upgrade() -> None:
    conn = op.get_bind()
    for table, ddl in _CREATE_TABLES:
        if _has_table(conn, table):
            continue  # already materialized (create_all / prior run)
        conn.execute(sa.text(ddl))
    # Cycle-breaking FKs (guarded by constraint name).
    for fk in _DEFERRED_FKS:
        cname = fk.split("CONSTRAINT ")[1].split()[0]
        if _has_constraint(conn, cname):
            continue
        conn.execute(sa.text(fk))
    # Column-adds on existing tables (guarded per column).
    for table, col, ddl in _ADD_COLUMNS:
        if _has_column(conn, table, col):
            continue
        conn.execute(sa.text(f"ALTER TABLE {table} {ddl}"))
    # Indexes (guarded by index name).
    for idx, ddl in _CREATE_INDEXES:
        if _has_index(conn, idx):
            continue
        conn.execute(sa.text(ddl))


def downgrade() -> None:
    # Dev schema is disposable; a populated social schema is NOT downgraded in
    # place (SOC 5.4). Drop the new tables (children first) + SOC-added columns.
    # Guarded: a partially-downgraded disposable DB must not hard-fail here.
    conn = op.get_bind()
    for idx, _ddl in _CREATE_INDEXES:
        if _has_index(conn, idx):
            conn.execute(sa.text(f"DROP INDEX {idx}"))
    for t in _TABLES_DROP_ORDER:
        if _has_table(conn, t):
            conn.execute(sa.text(f'DROP TABLE agora."{t}" CASCADE'))
    # Drop the SOC-added columns (guarded per column).
    for table, col, _ddl in reversed(_ADD_COLUMNS):
        if _has_table(conn, table) and _has_column(conn, table, col):
            conn.execute(sa.text(f"ALTER TABLE {table} DROP COLUMN {col}"))
