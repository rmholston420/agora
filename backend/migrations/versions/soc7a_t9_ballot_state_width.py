"""SOC-7: widen ballots.state to VARCHAR(16) (fixes the 'cancelled' overflow)

The SOC-1 schema declared ``ballots.state VARCHAR(8)`` — but the §10.2
cancelled state is 9 characters, so an operator ``cancel_ballot`` would fail
the INSERT/UPDATE with "value too long for character varying(8)" and roll
back the whole effect (the SOC-7 integration suite hit this on the first
cancel). The other two states ('open'/'closed') fit, which is why the
column looked plausible.

``ALTER COLUMN ... TYPE`` is backward-compatible: every row valid under
VARCHAR(8) is valid under VARCHAR(16), so no existing row is touched.
Idempotent guard: a schema already at >= 16 (e.g. re-created from the ORM
via the initial create_all migration, which now renders String(16)) is a
no-op.

The ORM ``Ballot.state`` is updated in lockstep to String(16).

Revision ID: soc7a
Revises: soc1
Create Date: 2026-11-26
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "soc7a"
down_revision: str | None = "soc1"
branch_labels: None | Sequence[str] = None
depends_on: None | Sequence[str] = None


def _current_len(conn) -> int | None:
    row = conn.execute(
        sa.text(
            """
            SELECT character_maximum_length
            FROM information_schema.columns
            WHERE table_schema = 'agora' AND table_name = 'ballots'
              AND column_name = 'state'
            """
        )
    ).first()
    return row[0] if row is not None else None


def upgrade() -> None:
    conn = op.get_bind()
    current = _current_len(conn)
    if current is None or current >= 16:
        # Already wide enough (ORM-recreated schema) or column absent
        # (should not happen on a valid chain) — no-op, keeps a re-run safe.
        return
    conn.execute(sa.text("ALTER TABLE agora.ballots ALTER COLUMN state TYPE VARCHAR(16)"))


def downgrade() -> None:
    # The dev schema is disposable (the initial migration's downgrade
    # drop_all-CASCADEs everything). Narrowing back to VARCHAR(8) would
    # truncate any 'cancelled' rows — acceptable on the disposable dev DB
    # (no populated social schema is downgraded in place, SOC 5.4).
    conn = op.get_bind()
    current = _current_len(conn)
    if current is None or current <= 8:
        return
    conn.execute(sa.text("ALTER TABLE agora.ballots ALTER COLUMN state TYPE VARCHAR(8)"))
