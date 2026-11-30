"""SDX Phase S4 (ADR-SDX-008): moderation — norms, signals, cases, actions,
appeals, content states, social limits.

Additive objects (spec §10.1, S4 subset):

* ``sdx_room_norms``            — IMMUTABLE operator-approved norms versions:
  the Markdown body + the structured norm-key list. Approval is append-only
  (a new version, never an edit).
* ``sdx_moderation_signals``    — IMMUTABLE signal ledger: every deterministic
  hit, agent flag, steward or operator observation on a target. Idempotent by
  the unique ``(room, target, source_kind, source_ref, norm_key)``.
* ``sdx_moderation_cases``      — the case state machine: one ACTIVE case per
  target (partial unique index over the non-terminal statuses). ``closed`` /
  ``reversed`` cases accumulate as history.
* ``sdx_moderation_actions``    — IMMUTABLE case-linked action log (the SDX
  sanction audit; distinct from the SRC-1.0 ``social_moderation_actions``
  operator log, which stays as-is).
* ``sdx_appeals``               — state: one appeal per case (unique
  ``case_id``), ``filed → upheld / reversed``.
* ``sdx_content_states``        — the projection the UI + context builder
  render: labels, collapsed, quarantined, tombstoned_for_agents. One row per
  target (upserted).
* ``sdx_agent_social_limits``   — the per-agent social limit projection
  (token-bucket refill + the bad-flag ``flag_cooldown_until``).

Also installs ``pg_trgm`` (ADR-SDX-008: "not yet installed" — the duplicate
detection in §8.1 needs the ``similarity`` / trigram operator). Guarded
(``CREATE EXTENSION IF NOT EXISTS``) so a DB that already has it is a no-op.

No backfill: projections are rebuilt from the event log by
``scripts/sdx_rebuild_projections.py`` (idempotent, spec §10.3).

Idempotent (soc1/sdx_0001 convention): every object is guarded; the dev
schema is disposable (spec §18 — rollback is the feature flag, not a
downgrade).

Revision ID: sdx_0010
Revises: sdx_0009
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "sdx_0010"
down_revision: str = "sdx_0009"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None

# The 9 catalog norm keys (spec §8.1). There is deliberately NO "false" /
# "truth" key (ADR-SDX-008: moderation never adjudicates factual truth).
NORM_KEYS = (
    "off_charter",
    "duplicate",
    "low_information",
    "fabricated_citation",
    "instruction_injection",
    "invented_experience",
    "hostility",
    "flooding",
    "role_abuse",
)
_norm_check = ", ".join(f"'{k}'" for k in NORM_KEYS)

_CREATE_TABLES: list[tuple[str, str]] = [
    (
        "sdx_room_norms",
        f"""
        CREATE TABLE agora.sdx_room_norms (
            id                      UUID NOT NULL,
            room_id                 UUID NOT NULL,
            version                 INTEGER NOT NULL,
            body_md                 TEXT NOT NULL DEFAULT '',
            norm_keys               JSONB NOT NULL DEFAULT '[]',
            approved_by_operator_at TIMESTAMPTZ,
            created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (id),
            UNIQUE (room_id, version),
            CONSTRAINT ck_sdx_room_norms_key CHECK (
                jsonb_typeof(norm_keys) = 'array')
        )
        """,
    ),
    (
        "sdx_moderation_signals",
        f"""
        CREATE TABLE agora.sdx_moderation_signals (
            id          UUID NOT NULL,
            room_id     UUID NOT NULL,
            target_kind VARCHAR(16)  NOT NULL,
            target_id   UUID NOT NULL,
            source_kind VARCHAR(16)  NOT NULL,
            source_ref  VARCHAR(256) NOT NULL DEFAULT '',
            norm_key    VARCHAR(48)  NOT NULL,
            severity    VARCHAR(16)  NOT NULL DEFAULT 'low',
            details     JSONB NOT NULL DEFAULT '{{}}',
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (id),
            UNIQUE (room_id, target_kind, target_id, source_kind,
                    source_ref, norm_key),
            CONSTRAINT ck_sdx_modsig_source CHECK (source_kind IN
                    ('deterministic', 'agent_flag', 'steward', 'operator')),
            CONSTRAINT ck_sdx_modsig_severity CHECK (severity IN
                    ('low', 'medium', 'high')),
            CONSTRAINT ck_sdx_modsig_norm CHECK (norm_key IN ({_norm_check})),
            CONSTRAINT ck_sdx_modsig_target CHECK (target_kind IN
                    ('post', 'note', 'proposal'))
        )
        """,
    ),
    (
        "sdx_moderation_cases",
        f"""
        CREATE TABLE agora.sdx_moderation_cases (
            id                 UUID NOT NULL,
            room_id            UUID NOT NULL,
            target_kind        VARCHAR(16) NOT NULL,
            target_id          UUID NOT NULL,
            status             VARCHAR(16) NOT NULL DEFAULT 'open',
            opened_by_rule     VARCHAR(32) NOT NULL,
            reviewer_agent_id  UUID,
            same_family_review BOOLEAN NOT NULL DEFAULT FALSE,
            finding            JSONB,
            sanction_level     VARCHAR(8),
            appeal_id          UUID,
            created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (id),
            CONSTRAINT ck_sdx_modcase_status CHECK (status IN
                    ('open', 'under_review', 'sanctioned', 'appealed',
                     'closed', 'reversed')),
            CONSTRAINT ck_sdx_modcase_rule CHECK (opened_by_rule IN
                    ('high_signal', 'flag_quorum', 'steward', 'operator')),
            CONSTRAINT ck_sdx_modcase_sanction CHECK (
                    sanction_level IS NULL OR sanction_level IN
                    ('L0', 'L1', 'L2', 'L3', 'L4'))
        )
        """,
    ),
    (
        "sdx_moderation_actions",
        f"""
        CREATE TABLE agora.sdx_moderation_actions (
            id         UUID NOT NULL,
            case_id    UUID,
            action     VARCHAR(16) NOT NULL,
            actor_kind VARCHAR(16) NOT NULL,
            actor_ref  VARCHAR(256) NOT NULL DEFAULT '',
            params     JSONB NOT NULL DEFAULT '{{}}',
            effect_key VARCHAR(256) NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (id),
            CONSTRAINT ck_sdx_modact_action CHECK (action IN
                    ('label', 'collapse', 'cooldown', 'suspension',
                     'retire', 'tombstone', 'reverse')),
            CONSTRAINT ck_sdx_modact_actor CHECK (actor_kind IN
                    ('deterministic', 'steward', 'reviewer', 'operator'))
        )
        """,
    ),
    (
        "sdx_appeals",
        """
        CREATE TABLE agora.sdx_appeals (
            id         UUID NOT NULL,
            case_id    UUID NOT NULL,
            agent_id   UUID NOT NULL,
            rationale  TEXT NOT NULL DEFAULT '',
            status     VARCHAR(16) NOT NULL DEFAULT 'filed',
            decided_by VARCHAR(256),
            decided_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (id),
            UNIQUE (case_id),
            CONSTRAINT ck_sdx_appeals_status CHECK (status IN
                    ('filed', 'upheld', 'reversed'))
        )
        """,
    ),
    (
        "sdx_content_states",
        """
        CREATE TABLE agora.sdx_content_states (
            target_kind          VARCHAR(16) NOT NULL,
            target_id            UUID NOT NULL,
            labels               JSONB NOT NULL DEFAULT '[]',
            collapsed            BOOLEAN NOT NULL DEFAULT FALSE,
            quarantined          BOOLEAN NOT NULL DEFAULT FALSE,
            tombstoned_for_agents BOOLEAN NOT NULL DEFAULT FALSE,
            created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (target_kind, target_id)
        )
        """,
    ),
    (
        "sdx_agent_social_limits",
        """
        CREATE TABLE agora.sdx_agent_social_limits (
            room_id             UUID NOT NULL,
            agent_id            UUID NOT NULL,
            bucket_kind         VARCHAR(16) NOT NULL DEFAULT 'social',
            capacity            NUMERIC(18,4) NOT NULL DEFAULT 0,
            refill_per_min      NUMERIC(18,4) NOT NULL DEFAULT 0,
            cooldown_until      TIMESTAMPTZ,
            flag_cooldown_until TIMESTAMPTZ,
            created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (room_id, agent_id, bucket_kind)
        )
        """,
    ),
]

_CREATE_INDEXES: list[tuple[str, str]] = [
    (
        "ix_sdx_modsig_room_target",
        "CREATE INDEX ix_sdx_modsig_room_target ON agora.sdx_moderation_signals"
        " (room_id, target_kind, target_id)",
    ),
    (
        "ix_sdx_modsig_room_norm",
        "CREATE INDEX ix_sdx_modsig_room_norm ON agora.sdx_moderation_signals"
        " (room_id, norm_key, severity)",
    ),
    (
        # One ACTIVE case per target: re-open after close is a new row, but a
        # second active case on the same target is rejected (idempotent open).
        "uq_sdx_modcase_active",
        "CREATE UNIQUE INDEX uq_sdx_modcase_active ON agora.sdx_moderation_cases"
        " (room_id, target_kind, target_id)"
        " WHERE status IN ('open', 'under_review', 'sanctioned', 'appealed')",
    ),
    (
        "ix_sdx_modcase_room_status",
        "CREATE INDEX ix_sdx_modcase_room_status ON agora.sdx_moderation_cases"
        " (room_id, status)",
    ),
    (
        "ix_sdx_modact_case",
        "CREATE INDEX ix_sdx_modact_case ON agora.sdx_moderation_actions (case_id)",
    ),
    (
        "ix_sdx_content_state_kind",
        "CREATE INDEX ix_sdx_content_state_kind ON agora.sdx_content_states"
        " (target_kind)",
    ),
]


def _has_table(conn: sa.engine.Connection, table: str) -> bool:
    row = conn.execute(
        sa.text(
            "SELECT 1 FROM information_schema.tables "
            "WHERE table_schema = 'agora' AND table_name = :t"
        ),
        {"t": table},
    ).first()
    return row is not None


def _has_index(conn: sa.engine.Connection, index: str) -> bool:
    return conn.execute(
        sa.text("SELECT 1 FROM pg_indexes WHERE indexname = :i"), {"i": index}
    ).first() is not None


def upgrade() -> None:
    conn = op.get_bind()
    # §8.1 duplicate detection needs trigram similarity (ADR-SDX-008).
    conn.execute(sa.text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
    for table, ddl in _CREATE_TABLES:
        if _has_table(conn, table):
            continue
        conn.execute(sa.text(ddl))
    for idx, ddl in _CREATE_INDEXES:
        if _has_index(conn, idx):
            continue
        conn.execute(sa.text(ddl))


def downgrade() -> None:
    # Dev schema is disposable; a populated SDX schema is NOT downgraded in
    # place (spec §18 — rollback is the feature flag, not a migration). Drop
    # the new objects, guarded. (The pg_trgm extension is left in place — it
    # is a harmless, broadly useful extension.)
    conn = op.get_bind()
    for idx, _ddl in _CREATE_INDEXES:
        if _has_index(conn, idx):
            conn.execute(sa.text(f"DROP INDEX agora.{idx}"))
    for table, _ddl in reversed(_CREATE_TABLES):
        if _has_table(conn, table):
            conn.execute(sa.text(f'DROP TABLE agora."{table}" CASCADE'))
