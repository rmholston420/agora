"""ADR-0091: exhaustive evidence gathering — job persistence.

Creates ``evidence_gather_jobs`` (plan + report audit record). Sources
themselves are stored by the existing evidence service
(``record_fetch_result``); this table records *how exhaustive* a gather
was. Additive-only, idempotent guards like f6cons/exp0090.

Revision ID: ev0091
Revises: exp0090
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ev0091"
down_revision: str | None = "exp0090"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _has_table(conn: sa.engine.Connection, table: str) -> bool:
    row = conn.execute(
        sa.text("SELECT 1 FROM information_schema.tables WHERE table_name = :t"),
        {"t": table},
    ).first()
    return row is not None


def upgrade() -> None:
    conn = op.get_bind()
    if not _has_table(conn, "evidence_gather_jobs"):
        conn.execute(
            sa.text(
                """
                CREATE TABLE evidence_gather_jobs (
                    id         UUID PRIMARY KEY,
                    room_id    UUID NOT NULL REFERENCES rooms (id) ON DELETE CASCADE,
                    run_id     UUID NOT NULL REFERENCES runs (id) ON DELETE CASCADE,
                    claim_id   UUID NOT NULL REFERENCES claims (id) ON DELETE CASCADE,
                    state      VARCHAR(32) NOT NULL DEFAULT 'pending',
                    plan       JSONB NOT NULL,
                    report     JSONB,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
                )
                """
            )
        )
        conn.execute(
            sa.text(
                "CREATE INDEX ix_evidence_gather_jobs_claim ON evidence_gather_jobs (claim_id)"
            )
        )


def downgrade() -> None:
    conn = op.get_bind()
    if _has_table(conn, "evidence_gather_jobs"):
        conn.execute(sa.text('DROP TABLE agora."evidence_gather_jobs" CASCADE'))
