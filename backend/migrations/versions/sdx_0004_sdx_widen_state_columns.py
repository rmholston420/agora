"""SDX Phase S2 (ADR-SDX-003): widen ballot/proposal state columns.

``sdx_0003`` added ``no_decision_lineage`` (18 chars) to the CHECK
constraints on ``ballots.outcome`` and ``proposals.lifecycle_state``, but
both columns are still VARCHAR(16) — a guard-closed ballot cannot be
stored ("value too long for type character varying(16)"). This revision
widens both columns to VARCHAR(32), matching the ORM
(``String(32)``), so the ADR-SDX-003 closure branch is persistable.

Idempotent (sdx_0001/0003 convention): each ALTER is guarded on the
current width; the dev schema is disposable (spec §18).

Revision ID: sdx_0004
Revises: sdx_0003
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "sdx_0004"
down_revision: str = "sdx_0003"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def _column_width(conn: sa.engine.Connection, table: str, column: str) -> int | None:
    row = conn.execute(
        sa.text(
            "SELECT character_maximum_length FROM information_schema.columns "
            "WHERE table_schema = 'agora' AND table_name = :t AND column_name = :c"
        ),
        {"t": table, "c": column},
    ).first()
    return row[0] if row is not None else None


def upgrade() -> None:
    conn = op.get_bind()
    if (_column_width(conn, "ballots", "outcome") or 0) < 32:
        conn.execute(sa.text("ALTER TABLE agora.ballots ALTER COLUMN outcome TYPE VARCHAR(32)"))
    if (_column_width(conn, "proposals", "lifecycle_state") or 0) < 32:
        conn.execute(
            sa.text("ALTER TABLE agora.proposals ALTER COLUMN lifecycle_state TYPE VARCHAR(32)")
        )


def downgrade() -> None:
    # A populated SDX dev DB holding a no_decision_lineage row would violate
    # the narrower type — the dev schema is disposable (spec §18); downgrade
    # only restores the SRC-1.0 widths when the column already fits.
    conn = op.get_bind()
    for table, column in (("ballots", "outcome"), ("proposals", "lifecycle_state")):
        if (_column_width(conn, table, column) or 0) > 16:
            conn.execute(
                sa.text(
                    f"ALTER TABLE agora.{table} ALTER COLUMN {column} TYPE VARCHAR(16)"
                )
            )
