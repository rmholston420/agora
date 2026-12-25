"""ADR-0092 housekeeping: evidence_watch_alerts.created_at.

The schema invariant (tests/integration/test_schema.py) requires a
created_at column on every table. ADR-0092's migration used only
scanned_at; this adds created_at with a server default so existing
rows backfill. Additive only.
"""

from __future__ import annotations

from alembic import op

revision: str = "ev0094"
down_revision: str | None = "ev0093"
branch_labels: str | tuple[str, ...] | None = None
depends_on: str | tuple[str, ...] | None = None


def upgrade() -> None:
    # IF NOT EXISTS: some harness paths create the schema from ORM
    # metadata first (which already includes created_at) and then run
    # migrations; a plain add_column would fail there.
    op.execute(
        "ALTER TABLE evidence_watch_alerts "
        "ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT now()"
    )


def downgrade() -> None:
    op.drop_column("evidence_watch_alerts", "created_at")
