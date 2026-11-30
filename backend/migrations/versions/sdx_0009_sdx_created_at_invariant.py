"""SDX Phase S3 (ADR-SDX-007): house created_at invariant on S3 tables.

House invariant (test_every_table_has_created_at): every agora table carries
a ``created_at`` column. The S3 tables introduced in sdx_0005..sdx_0008 were
materialized on the dev database before that column was added to the models,
so this additive migration backfills it. On a fresh chain (T1.1 create_all
or the guarded CREATE TABLEs) the column already exists and every statement
is a no-op via IF NOT EXISTS.

Revision ID: sdx_0009
Revises: sdx_0008
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "sdx_0009"
down_revision: str = "sdx_0008"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None

_TABLES = (
    "sdx_dynamics_metrics",
    "sdx_dynamics_alerts",
    "sdx_interaction_edges",
    "sdx_dynamics_effects",
)


def upgrade() -> None:
    conn = op.get_bind()
    for table in _TABLES:
        conn.execute(
            sa.text(
                f"ALTER TABLE agora.{table} "
                "ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL "
                "DEFAULT now()"
            )
        )


def downgrade() -> None:
    # Dev schema is disposable (spec section 18 — rollback is the feature
    # flag, not a downgrade). Drop the backfilled column, guarded.
    conn = op.get_bind()
    for table in reversed(_TABLES):
        conn.execute(
            sa.text(f"ALTER TABLE agora.{table} DROP COLUMN IF EXISTS created_at")
        )
