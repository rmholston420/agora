"""ADR-0083 extension (EXP REQ 02): ``room_members.seat_brief`` column.

Adds the optional per-seat standing brief (e.g. the minority-evidence
item) bound to ONE member at room-create. When present with a seat,
the session freezes it into the member's standing participation and
the context loader renders it into that member's role-instructions
line at every activation — visible only to that seat, never in the
shared framing post.

Additive-only: one nullable TEXT column; existing rows / callers are
byte-identical (NULL).

Idempotent (soc11d convention): the T1.1 initial migration
materializes ALL ORM tables via ``Base.metadata.create_all``, so the
downgrade->upgrade acceptance test reaches this revision with the
column already present — the add is guarded.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "seatbrief1"
down_revision: str = "f6cons"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def _has_column(conn: sa.engine.Connection, table: str, col: str) -> bool:
    row = conn.execute(
        sa.text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_schema = 'agora' AND table_name = :t AND column_name = :c"
        ),
        {"t": table, "c": col},
    ).first()
    return row is not None


def upgrade() -> None:
    conn = op.get_bind()
    if not _has_column(conn, "room_members", "seat_brief"):
        op.add_column("room_members", sa.Column("seat_brief", sa.Text(), nullable=True))


def downgrade() -> None:
    conn = op.get_bind()
    if _has_column(conn, "room_members", "seat_brief"):
        op.drop_column("room_members", "seat_brief")
