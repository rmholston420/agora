"""p9.6 external agent adapters (ADR-0041): model_responses.endpoint

Adds the nullable audit column recording the endpoint a model request was
physically dispatched to. Additive-only: pre-P9.6 rows are NULL (= the
boot-time endpoint). No enum change, no data change.

Idempotent: the dev schema is disposable and the initial ``create_all``
migration shares one schema — the column add/drop are guarded.

Revision ID: p96ext
Revises: p94of
Create Date: 2026-11-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "p96ext"
down_revision: str | None = "p94of"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _has_column(conn: sa.engine.Connection, table: str, col: str) -> bool:
    row = conn.execute(
        sa.text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_name = :t AND column_name = :c"
        ),
        {"t": table, "c": col},
    ).first()
    return row is not None


def upgrade() -> None:
    bind = op.get_bind()
    if _has_column(bind, "model_responses", "endpoint"):
        # Already materialized (e.g. disposable create_all ran first).
        return
    # NULLABLE, no server default: existing rows keep NULL (the boot-time
    # endpoint), new rows carry the dispatched URL (ADR-0041 Decision 6).
    op.add_column("model_responses", sa.Column("endpoint", sa.Text(), nullable=True))


def downgrade() -> None:
    # The dev schema is disposable (drop/recreate via the initial
    # create_all migration); dropping the column is the documented no-data
    # path (ADR-0041 migration plan). Guarded: the column may already be
    # gone (drop_all in the initial migration's downgrade runs later in
    # reverse order, but a partially-downgraded disposable DB must not
    # hard-fail here).
    bind = op.get_bind()
    if _has_column(bind, "model_responses", "endpoint"):
        op.drop_column("model_responses", "endpoint")
