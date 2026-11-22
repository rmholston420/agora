"""T6.3: budgets and deadlines — runs.uncertain + pause/wall timing columns

§11.5/§11.6: the run's budget projections gain an ``uncertain`` map (per-
dimension charge for missing/interrupted usage, conservatively charged) and
explicit pause-aware wall timing. The default wall budget counts ACTIVE
execution only: operator pause suspends the timer (``paused_at`` set),
resume folds the pause span into ``paused_seconds_total``; the raw elapsed
wall time is tracked separately in ``wall_elapsed_seconds`` for
observability.

All four columns are additive with server-side defaults, so existing rows
upgrade cleanly. Idempotent (the dev schema is disposable, but the initial
create_all migration and alembic share one schema — guard the columns).

Revision ID: i7d4e6f8a9c2
Revises: h6c3e5f7a9b1
Create Date: 2026-11-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "i7d4e6f8a9c2"
down_revision: str | None = "h6c3e5f7a9b1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ADDED = [
    ("uncertain", postgresql.JSONB(), "{}"),
    ("paused_at", sa.DateTime(timezone=True), None),
    ("paused_seconds_total", sa.Float(), "0.0"),
    ("wall_elapsed_seconds", sa.Float(), "0.0"),
]


def _has_column(table: str, column: str) -> bool:
    bind = op.get_bind()
    rows = bind.execute(
        sa.text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_name = :t AND column_name = :c"
        ),
        {"t": table, "c": column},
    ).fetchall()
    return bool(rows)


def upgrade() -> None:
    for name, type_, default in _ADDED:
        if not _has_column("runs", name):
            op.add_column(
                "runs",
                sa.Column(name, type_, nullable=name == "paused_at", server_default=default),
            )


def downgrade() -> None:
    # Additive-only columns; the dev schema is disposable (drop + recreate).
    for name, _, _ in reversed(_ADDED):
        op.drop_column("runs", name)
