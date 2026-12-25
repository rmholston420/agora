"""ADR-0093: GAL evidence layer schema (additive only).

Revision ID: ev0093
Revises: ev0092
Create Date: 2026-12-25

- evidence_relation gains GAL values: contradicts, nondiagnostic, mixed,
  unclear (challenges retained as legacy; existing rows untouched).
- assessments gain appraisal-profile columns (all nullable/defaulted).
- New tables: rubric_versions, dependency_edges, model_definitions,
  model_runs. No destructive changes; rollback = flag off.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ev0093"
down_revision: str | None = "ev0092"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _has_table(conn: sa.engine.Connection, table: str) -> bool:
    row = conn.execute(
        sa.text("SELECT 1 FROM information_schema.tables WHERE table_name = :t"),
        {"t": table},
    ).first()
    return row is not None


def _has_column(conn: sa.engine.Connection, table: str, column: str) -> bool:
    row = conn.execute(
        sa.text("SELECT 1 FROM information_schema.columns WHERE table_name = :t AND column_name = :c"),
        {"t": table, "c": column},
    ).first()
    return row is not None


def upgrade() -> None:
    conn = op.get_bind()
    # ALTER TYPE ... ADD VALUE cannot take bind parameters and cannot run
    # inside a transaction block (PostgreSQL), so use literals in autocommit.
    with op.get_context().autocommit_block():
        for value in ("contradicts", "nondiagnostic", "mixed", "unclear"):
            op.execute(f"ALTER TYPE evidence_relation ADD VALUE IF NOT EXISTS '{value}'")
    for column, ddl in (
        ("rubric_version", "VARCHAR(64)"),
        ("profile", "JSONB"),
        ("scope_claim_ids", "JSONB"),
        ("critical_flags", "JSONB"),
        ("blind", "BOOLEAN NOT NULL DEFAULT FALSE"),
        ("adjudication", "JSONB"),
    ):
        if not _has_column(conn, "assessments", column):
            conn.execute(sa.text(f"ALTER TABLE assessments ADD COLUMN {column} {ddl}"))
    if not _has_table(conn, "rubric_versions"):
        conn.execute(
            sa.text(
                """
                CREATE TABLE rubric_versions (
                    id         UUID PRIMARY KEY,
                    name       VARCHAR(128) NOT NULL,
                    version    VARCHAR(64) NOT NULL,
                    kind       VARCHAR(32) NOT NULL,
                    definition JSONB NOT NULL,
                    status     VARCHAR(32) NOT NULL DEFAULT 'draft',
                    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                    CONSTRAINT uq_rubric_version UNIQUE (name, version)
                )
                """
            )
        )
    if not _has_table(conn, "dependency_edges"):
        conn.execute(
            sa.text(
                """
                CREATE TABLE dependency_edges (
                    id           UUID PRIMARY KEY,
                    room_id      UUID NOT NULL REFERENCES rooms (id) ON DELETE CASCADE,
                    edge_type    VARCHAR(64) NOT NULL,
                    source_type  VARCHAR(32) NOT NULL,
                    source_id    VARCHAR(64) NOT NULL,
                    target_type  VARCHAR(32) NOT NULL,
                    target_id    VARCHAR(64) NOT NULL,
                    basis        JSONB,
                    verified     BOOLEAN NOT NULL DEFAULT FALSE,
                    assessor     VARCHAR(64) NOT NULL DEFAULT 'operator',
                    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
                )
                """
            )
        )
        conn.execute(sa.text("CREATE INDEX ix_dependency_edges_room ON dependency_edges (room_id)"))
    if not _has_table(conn, "model_definitions"):
        conn.execute(
            sa.text(
                """
                CREATE TABLE model_definitions (
                    id               UUID PRIMARY KEY,
                    plugin_id        VARCHAR(128) NOT NULL,
                    version          VARCHAR(64) NOT NULL,
                    approval_status  VARCHAR(32) NOT NULL DEFAULT 'unapproved',
                    input_schema     JSONB NOT NULL,
                    output_schema    JSONB NOT NULL,
                    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
                    CONSTRAINT uq_model_definition UNIQUE (plugin_id, version)
                )
                """
            )
        )
    if not _has_table(conn, "model_runs"):
        conn.execute(
            sa.text(
                """
                CREATE TABLE model_runs (
                    id            UUID PRIMARY KEY,
                    room_id       UUID NOT NULL REFERENCES rooms (id) ON DELETE CASCADE,
                    run_id        UUID NOT NULL REFERENCES runs (id) ON DELETE CASCADE,
                    definition_id UUID NOT NULL REFERENCES model_definitions (id),
                    manifest      JSONB NOT NULL,
                    status        VARCHAR(32) NOT NULL DEFAULT 'queued',
                    seed          INTEGER,
                    results       JSONB,
                    diagnostics   JSONB,
                    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
                )
                """
            )
        )


def downgrade() -> None:
    op.drop_table("model_runs")
    op.drop_table("model_definitions")
    op.drop_table("dependency_edges")
    op.drop_table("rubric_versions")
    for column in (
        "adjudication",
        "blind",
        "critical_flags",
        "scope_claim_ids",
        "profile",
        "rubric_version",
    ):
        op.drop_column("assessments", column)
    # Enum value removal is not supported by PostgreSQL; legacy values
    # contradicts/nondiagnostic/mixed/unclear remain in the type.
