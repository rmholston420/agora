"""SDX Phase S2 (ADR-SDX-005/006): stances, justification, sealed ballots.

Additive objects (spec §10.1/§10.2, S2 subset):

* ``sdx_stances``              — CURRENT stance projection: one row per
  ``(room, agent, target_kind, target_id, role_context)``; ``visibility``
  distinguishes sealed from visible (T-SDX-13 enforcement).
* ``sdx_stance_revisions``     — IMMUTABLE ledger of every declaration and
  revision: position, confidence, rationale, change_basis, the
  deterministic justification check result, ``unjustified_shift``
  (ADR-SDX-005: flagged, never blocked).
* ``sdx_ballot_sealed_phases`` — the optional commit–reveal phase per ballot
  (ADR-SDX-006): sealed window + single idempotent ``revealed_at``
  (T-SDX-14: exactly one ``ballot.stances_revealed``).
* ``posts.role_context``       — additive nullable column (organic/dissent
  duty-post tagging; spec §10.2).

The SDX ballot-policy fields (``min_distinct_families``,
``sealed_first_stance``, ``sealed_window``) live in the forum policy
defaults (ADR-SDX-003/006) and ride the per-session
``forum_policy_snapshot`` jsonb — no DDL on ``ballots``.

No backfill: stances are a new ledger; pre-SDX history has none.

Idempotent (soc1/sdx_0001 convention): every object is guarded; the dev
schema is disposable (spec §18 — rollback is the feature flag, not a
downgrade).

Revision ID: sdx_0002
Revises: sdx_0001
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "sdx_0002"
down_revision: str = "sdx_0001"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None

_CREATE_TABLES: list[tuple[str, str]] = [
    (
        "sdx_stances",
        """
        CREATE TABLE agora.sdx_stances (
            id                        UUID NOT NULL,
            room_id                   UUID NOT NULL,
            agent_id                  UUID NOT NULL,
            target_kind               VARCHAR(32) NOT NULL,
            target_id                 VARCHAR(64) NOT NULL,
            role_context              VARCHAR(16) NOT NULL,
            position                  VARCHAR(32) NOT NULL,
            confidence                NUMERIC(4, 2) NOT NULL,
            rationale                 TEXT NOT NULL,
            evidence_refs             JSONB NOT NULL DEFAULT '[]',
            visibility                VARCHAR(16) NOT NULL,
            current_revision_id       UUID,
            created_at                TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (id),
            UNIQUE (room_id, agent_id, target_kind, target_id, role_context)
        )
        """,
    ),
    (
        "sdx_stance_revisions",
        """
        CREATE TABLE agora.sdx_stance_revisions (
            id                    UUID NOT NULL,
            stance_id             UUID NOT NULL,
            room_id               UUID NOT NULL,
            agent_id              UUID NOT NULL,
            prior_revision_id     UUID,
            position              VARCHAR(32) NOT NULL,
            confidence            NUMERIC(4, 2) NOT NULL,
            rationale             TEXT NOT NULL,
            change_basis          VARCHAR(32) NOT NULL,
            refs                  JSONB NOT NULL DEFAULT '{}',
            justification_check   JSONB NOT NULL DEFAULT '{}',
            unjustified_shift     BOOLEAN NOT NULL DEFAULT false,
            activation_id         UUID,
            effect_key            VARCHAR(256) NOT NULL,
            created_at            TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (id),
            UNIQUE (stance_id, effect_key)
        )
        """,
    ),
    (
        "sdx_ballot_sealed_phases",
        """
        CREATE TABLE agora.sdx_ballot_sealed_phases (
            ballot_id         UUID NOT NULL,
            room_id           UUID NOT NULL,
            sealed_opens_at   TIMESTAMPTZ NOT NULL,
            sealed_closes_at  TIMESTAMPTZ NOT NULL,
            revealed_at       TIMESTAMPTZ,
            created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (ballot_id)
        )
        """,
    ),
]

_CREATE_INDEXES: list[tuple[str, str]] = [
    ("ix_sdx_stances_target", "CREATE INDEX ix_sdx_stances_target ON agora.sdx_stances (target_kind, target_id)"),
    ("ix_sdx_stances_agent", "CREATE INDEX ix_sdx_stances_agent ON agora.sdx_stances (agent_id)"),
    (
        "ix_sdx_stance_revisions_chain",
        "CREATE INDEX ix_sdx_stance_revisions_chain ON agora.sdx_stance_revisions (stance_id, created_at)",
    ),
]

_ADD_COLUMNS: list[tuple[str, str, str]] = [
    (
        "posts",
        "role_context",
        "ALTER TABLE agora.posts ADD COLUMN role_context VARCHAR(16) NOT NULL DEFAULT 'organic'",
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


def _has_column(conn: sa.engine.Connection, table: str, column: str) -> bool:
    row = conn.execute(
        sa.text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_schema = 'agora' AND table_name = :t AND column_name = :c"
        ),
        {"t": table, "c": column},
    ).first()
    return row is not None


def upgrade() -> None:
    conn = op.get_bind()
    for table, ddl in _CREATE_TABLES:
        if _has_table(conn, table):
            continue
        conn.execute(sa.text(ddl))
    for idx, ddl in _CREATE_INDEXES:
        if conn.execute(sa.text("SELECT 1 FROM pg_indexes WHERE indexname = :i"), {"i": idx}).first():
            continue
        conn.execute(sa.text(ddl))
    for table, column, ddl in _ADD_COLUMNS:
        if _has_column(conn, table, column):
            continue
        conn.execute(sa.text(ddl))


def downgrade() -> None:
    # Dev schema is disposable; a populated SDX schema is NOT downgraded in
    # place (spec §18 — rollback is the feature flag, not a migration). Drop
    # the new objects, children first, guarded.
    conn = op.get_bind()
    for table, column, _ddl in reversed(_ADD_COLUMNS):
        if _has_column(conn, table, column):
            conn.execute(sa.text(f"ALTER TABLE agora.{table} DROP COLUMN {column}"))
    for idx, _ddl in _CREATE_INDEXES:
        if conn.execute(sa.text("SELECT 1 FROM pg_indexes WHERE indexname = :i"), {"i": idx}).first():
            conn.execute(sa.text(f"DROP INDEX agora.{idx}"))
    for table, _ddl in reversed(_CREATE_TABLES):
        if _has_table(conn, table):
            conn.execute(sa.text(f'DROP TABLE agora."{table}" CASCADE'))
