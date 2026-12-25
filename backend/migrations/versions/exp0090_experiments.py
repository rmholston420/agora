"""ADR-0090: debate-triggered experiments — proposals + runs.

Creates ``experiment_proposals`` (pre-registered plan payload + feasibility
denials + freeze hash) and ``experiment_runs`` (validated executions of a
frozen proposal). Additive-only, 0 enum types (state/status are plain
VARCHAR with CHECK-free storage; the ORM enums own the vocabulary).
Idempotent guards like f6cons: the initial create_all migration may
already materialize these tables from the ORM.

Revision ID: exp0090
Revises: seatbrief1
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "exp0090"
down_revision: str | None = "seatbrief1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CREATE_TABLES: tuple[tuple[str, str], ...] = (
    (
        "experiment_proposals",
        """
        CREATE TABLE experiment_proposals (
            id           UUID PRIMARY KEY,
            room_id      UUID NOT NULL REFERENCES rooms (id) ON DELETE CASCADE,
            run_id       UUID NOT NULL REFERENCES runs (id) ON DELETE CASCADE,
            claim_id     UUID NOT NULL REFERENCES claims (id) ON DELETE CASCADE,
            author       UUID NOT NULL REFERENCES agents (id) ON DELETE CASCADE,
            state        VARCHAR(32) NOT NULL DEFAULT 'proposed',
            plan         JSONB NOT NULL,
            feasibility  JSONB NOT NULL DEFAULT '{}',
            plan_hash    VARCHAR(64),
            created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """,
    ),
    (
        "experiment_runs",
        """
        CREATE TABLE experiment_runs (
            id            UUID PRIMARY KEY,
            proposal_id   UUID NOT NULL REFERENCES experiment_proposals (id) ON DELETE CASCADE,
            plan_hash     VARCHAR(64) NOT NULL,
            status        VARCHAR(32) NOT NULL,
            measurements  JSONB NOT NULL DEFAULT '{}',
            evidence_refs JSONB NOT NULL DEFAULT '[]',
            decision      VARCHAR(32),
            created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """,
    ),
)

_CREATE_INDEXES: tuple[tuple[str, str], ...] = (
    (
        "ix_experiment_proposals_claim",
        "CREATE INDEX ix_experiment_proposals_claim ON experiment_proposals (claim_id)",
    ),
    (
        "ix_experiment_runs_proposal",
        "CREATE INDEX ix_experiment_runs_proposal ON experiment_runs (proposal_id)",
    ),
)


def _has_table(conn: sa.engine.Connection, table: str) -> bool:
    row = conn.execute(
        sa.text("SELECT 1 FROM information_schema.tables WHERE table_name = :t"),
        {"t": table},
    ).first()
    return row is not None


def _has_index(conn: sa.engine.Connection, idx: str) -> bool:
    row = conn.execute(sa.text("SELECT 1 FROM pg_indexes WHERE indexname = :i"), {"i": idx}).first()
    return row is not None


def upgrade() -> None:
    conn = op.get_bind()
    for table, ddl in _CREATE_TABLES:
        if _has_table(conn, table):
            continue
        conn.execute(sa.text(ddl))
    for idx, ddl in _CREATE_INDEXES:
        if _has_index(conn, idx):
            continue
        conn.execute(sa.text(ddl))


def downgrade() -> None:
    conn = op.get_bind()
    for idx, _ddl in _CREATE_INDEXES:
        if _has_index(conn, idx):
            conn.execute(sa.text(f'DROP INDEX agora."{idx}"'))
    for table in ("experiment_runs", "experiment_proposals"):
        if _has_table(conn, table):
            conn.execute(sa.text(f'DROP TABLE agora."{table}" CASCADE'))
