"""ADR-0092: evidence watches + scan alerts.

Revision ID: ev0092
Revises: ev0091
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ev0092"
down_revision: str | None = "ev0091"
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
    if not _has_table(conn, "evidence_watches"):
        conn.execute(
            sa.text(
                """
                CREATE TABLE evidence_watches (
                    id             UUID PRIMARY KEY,
                    room_id        UUID NOT NULL REFERENCES rooms (id) ON DELETE CASCADE,
                    seed_queries   JSONB NOT NULL,
                    interval_days  INTEGER NOT NULL DEFAULT 7,
                    enabled        BOOLEAN NOT NULL DEFAULT TRUE,
                    last_scan_at   TIMESTAMPTZ,
                    created_by     VARCHAR(64) NOT NULL DEFAULT 'operator',
                    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
                )
                """
            )
        )
        conn.execute(
            sa.text("CREATE INDEX ix_evidence_watches_room ON evidence_watches (room_id)")
        )
    if not _has_table(conn, "evidence_watch_alerts"):
        conn.execute(
            sa.text(
                """
                CREATE TABLE evidence_watch_alerts (
                    id             UUID PRIMARY KEY,
                    watch_id       UUID NOT NULL REFERENCES evidence_watches (id) ON DELETE CASCADE,
                    job_id         VARCHAR(36),
                    new_unique     INTEGER NOT NULL,
                    total_unique   INTEGER NOT NULL,
                    stopped_reason VARCHAR(32) NOT NULL,
                    acknowledged   BOOLEAN NOT NULL DEFAULT FALSE,
                    scanned_at     TIMESTAMPTZ NOT NULL DEFAULT now()
                )
                """
            )
        )
        conn.execute(
            sa.text("CREATE INDEX ix_evidence_watch_alerts_watch ON evidence_watch_alerts (watch_id)")
        )


def downgrade() -> None:
    conn = op.get_bind()
    for table in ("evidence_watch_alerts", "evidence_watches"):
        if _has_table(conn, table):
            conn.execute(sa.text(f'DROP TABLE agora."{table}" CASCADE'))
