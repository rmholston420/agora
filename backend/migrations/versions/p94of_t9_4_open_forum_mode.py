"""p9.4 open forum (ADR-0039): add 'open_forum' to agora.room_mode

Revision ID: p94of
Revises: p91emb
Create Date: 2026-11-22
"""

from collections.abc import Sequence

from alembic import op

revision: str = "p94of"
down_revision: str | None = "p91emb"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ADD VALUE on an existing enum type is transaction-safe (no in-transaction
    # default usage) since PG 12. The value is not *used* within this
    # migration (ADR-0039 migration plan).
    op.execute("ALTER TYPE agora.room_mode ADD VALUE IF NOT EXISTS 'open_forum'")


def downgrade() -> None:
    # PostgreSQL cannot DROP a value from an enum type. Downgrading PAST this
    # revision is only ever exercised on a disposable database (drop/recreate
    # via the initial create_all migration); there the surviving enum value is
    # irrelevant. No-op is the spec-faithful choice (ADR-0039); in-place
    # downgrade to p91emb is not supported.
    return
