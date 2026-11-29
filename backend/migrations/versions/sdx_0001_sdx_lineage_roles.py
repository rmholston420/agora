"""SDX Phase S1 (ADR-SDX-001/002): model lineage + participation-role tables.

Five additive tables (spec §10.1, S1 subset):

* ``sdx_model_lineages``           — immutable lineage fingerprint per model
  profile version (family operator-declared; ADR-SDX-002).
* ``sdx_role_instruction_versions``— immutable, versioned role duty text.
* ``sdx_role_definitions``         — immutable, versioned role catalog.
* ``sdx_role_assignments``         — append+end time-bounded assignments.
* ``sdx_role_rotation_policies``   — operator-approved rotation policy versions.

Additive-only: no existing table or row is touched. The feature flag
``AGORA_FEATURE_SOCIAL_DYNAMICS`` (default false) keeps these tables unused
until G1 enables a room's SDX surface (spec §10.3).

Idempotent (soc1/soc11d convention): the T1.1 initial migration materializes
every ORM table via ``create_all`` and this dev schema is disposable, so the
upgrade guards every object and creates only what a chain starting from the
pre-SDX head lacks. Downgrade drops the five tables (children first), guarded.

Revision ID: sdx_0001
Revises: soc11d
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "sdx_0001"
down_revision: str = "soc11d"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def _has_table(conn: sa.engine.Connection, table: str) -> bool:
    row = conn.execute(
        sa.text(
            "SELECT 1 FROM information_schema.tables "
            "WHERE table_schema = 'agora' AND table_name = :t"
        ),
        {"t": table},
    ).first()
    return row is not None


_CREATE_TABLES: tuple[tuple[str, str], ...] = (
    (
        "sdx_role_instruction_versions",
        """
        CREATE TABLE sdx_role_instruction_versions (
            id            UUID PRIMARY KEY,
            role_key      VARCHAR(32) NOT NULL,
            body          TEXT NOT NULL,
            hash          VARCHAR(128) NOT NULL,
            created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """,
    ),
    (
        "sdx_model_lineages",
        """
        CREATE TABLE sdx_model_lineages (
            id                    UUID PRIMARY KEY,
            profile_version_id    UUID NOT NULL UNIQUE
                                  REFERENCES model_profile_versions (id) ON DELETE CASCADE,
            family                VARCHAR(64) NOT NULL,
            weights_id            VARCHAR(256) NOT NULL,
            quant                 VARCHAR(32) NOT NULL DEFAULT '',
            runtime               VARCHAR(32) NOT NULL DEFAULT '',
            system_prompt_hash    VARCHAR(128) NOT NULL DEFAULT '',
            sampling_class        VARCHAR(32) NOT NULL DEFAULT 'medium',
            fingerprint           VARCHAR(128) NOT NULL,
            created_at            TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """,
    ),
    (
        "sdx_role_definitions",
        """
        CREATE TABLE sdx_role_definitions (
            id                     UUID PRIMARY KEY,
            role_key               VARCHAR(32) NOT NULL,
            version                INTEGER NOT NULL DEFAULT 1,
            extra_actions          JSONB NOT NULL DEFAULT '[]',
            max_holders            INTEGER NOT NULL DEFAULT 1,
            instruction_version_id UUID REFERENCES sdx_role_instruction_versions (id)
                                   ON DELETE SET NULL,
            created_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_sdx_role_definition UNIQUE (role_key, version)
        )
        """,
    ),
    (
        "sdx_role_assignments",
        """
        CREATE TABLE sdx_role_assignments (
            id                UUID PRIMARY KEY,
            room_id           UUID NOT NULL REFERENCES rooms (id) ON DELETE CASCADE,
            agent_id          UUID NOT NULL REFERENCES agents (id) ON DELETE CASCADE,
            role_key          VARCHAR(32) NOT NULL,
            role_version      INTEGER NOT NULL DEFAULT 1,
            starts_at         TIMESTAMPTZ NOT NULL,
            ends_at           TIMESTAMPTZ,
            assigned_by_kind  VARCHAR(16) NOT NULL,
            assigned_by_ref   VARCHAR(128) NOT NULL DEFAULT '',
            ended_reason      VARCHAR(64),
            created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_sdx_role_assignment_kind
                CHECK (assigned_by_kind IN ('operator', 'policy'))
        )
        """,
    ),
    (
        "sdx_role_rotation_policies",
        """
        CREATE TABLE sdx_role_rotation_policies (
            id                       UUID PRIMARY KEY,
            room_id                  UUID NOT NULL REFERENCES rooms (id) ON DELETE CASCADE,
            role_key                 VARCHAR(32) NOT NULL,
            version                  INTEGER NOT NULL DEFAULT 1,
            rule                     JSONB NOT NULL DEFAULT '{}',
            approved_by_operator_at  TIMESTAMPTZ,
            created_at               TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_sdx_role_rotation_policy UNIQUE (room_id, role_key, version)
        )
        """,
    ),
)

_CREATE_INDEXES: tuple[tuple[str, str], ...] = (
    (
        "ix_sdx_role_assignment_active",
        "CREATE INDEX ix_sdx_role_assignment_active ON sdx_role_assignments (room_id, agent_id)",
    ),
)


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


def downgrade() -> None:
    # Dev schema is disposable; a populated SDX schema is NOT downgraded in
    # place (spec §18 — rollback is the feature flag, not a migration). Drop
    # the new tables, children first, guarded.
    conn = op.get_bind()
    for idx, _ddl in _CREATE_INDEXES:
        if conn.execute(sa.text("SELECT 1 FROM pg_indexes WHERE indexname = :i"), {"i": idx}).first():
            conn.execute(sa.text(f"DROP INDEX {idx}"))
    for table, _ddl in reversed(_CREATE_TABLES):
        if _has_table(conn, table):
            conn.execute(sa.text(f'DROP TABLE agora."{table}" CASCADE'))
