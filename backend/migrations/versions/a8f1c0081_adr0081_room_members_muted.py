"""ADR-0081: add room_members.muted (per-member mute for forum rooms)

A muted member is present (counts toward composition / the >=3 floor) but is
excluded from social wake eligibility — never woken, never posts, never grabs
a role. Opt-in default FALSE: every existing row and every existing room-
creation caller is byte-identical to pre-ADR-0081.

Revision ID: a8f1c0081
Revises: sdx_0013
Create Date: 2026-12-08
"""

from typing import Sequence, Union

from alembic import op

revision: str = "a8f1c0081"
down_revision: Union[str, None] = "sdx_0013"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A NOT NULL column with a server default is transaction-safe to add
    # (PostgreSQL backfills existing rows with the default in one pass).
    # IF NOT EXISTS (the sdx_0009 house pattern): the T1.1 initial migration
    # runs Base.metadata.create_all from the CURRENT ORM models, so a freshly
    # created scratch DB already carries `muted` — the plain ALTER would then
    # double-fire ("already exists") and abort the whole scratch setup. On a
    # legacy DB created before ADR-0081 the column is absent and this adds it.
    op.execute(
        "ALTER TABLE room_members "
        "ADD COLUMN IF NOT EXISTS muted BOOLEAN NOT NULL DEFAULT FALSE"
    )


def downgrade() -> None:
    # The flag is additive and never load-bearing for pre-ADR-0081 behavior,
    # so dropping it is safe. (In-place downgrade is only ever exercised on a
    # disposable database, matching the ADR-0003 enum precedent.)
    op.execute("ALTER TABLE room_members DROP COLUMN IF EXISTS muted")
