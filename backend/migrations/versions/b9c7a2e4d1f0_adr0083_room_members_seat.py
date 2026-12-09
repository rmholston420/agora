"""ADR-0083: add room_members.seat (optional per-member debate seat label)

B′-platform (platform-enforced seats): an OPTIONAL per-member seat label the
ops debate driver binds at room-create. When present, the session freezes it
into the member's standing participation and the context loader renders it
into the model's role-instructions line at EVERY activation — the seat becomes
the agent's frozen standing identity, not an overridable round-1 nudge (the
prompt-only lever the C-2/04/A-2/ANE-2 draws showed is unreliable).

NULLABLE: every non-debate room and every pre-ADR-0083 caller carries NULL,
so the render (gated on presence) keeps those forums byte-identical. No server
default, no backfill — a new nullable column is always safe to add.

Revision ID: b9c7a2e4d1f0
Revises: a8f1c0081
Create Date: 2026-12-09
"""

from typing import Sequence, Union

from alembic import op

revision: str = "b9c7a2e4d1f0"
down_revision: Union[str, None] = "a8f1c0081"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # IF NOT EXISTS (the sdx_0009 / a8f1c0081 house pattern): the T1.1 initial
    # migration runs Base.metadata.create_all from the CURRENT ORM models, so a
    # freshly created scratch DB already carries `seat` — a plain ALTER would
    # double-fire ("already exists") and abort the whole scratch setup. On a
    # legacy DB created before ADR-0083 the column is absent and this adds it.
    op.execute(
        "ALTER TABLE room_members "
        "ADD COLUMN IF NOT EXISTS seat VARCHAR(64)"
    )


def downgrade() -> None:
    # The column is additive and never load-bearing for pre-ADR-0083 behavior
    # (the render is gated on presence), so dropping it is safe. In-place
    # downgrade is only ever exercised on a disposable database.
    op.execute("ALTER TABLE room_members DROP COLUMN IF EXISTS seat")
