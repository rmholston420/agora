"""T8.2 live-run defect fix: widen objections.requested_resolution to 1000

The action schema (``ChallengeClaim.requested_resolution``) permits up to
1000 characters, but the column was ``VARCHAR(64)``. A legitimate ~100-char
model resolution text then failed the INSERT with "value too long for
character varying(64)" and killed the activation (the T8.2 packaged live
run, CROSS_EXAM generations 4-5, died "workflow dead" on exactly this).

``ALTER COLUMN ... TYPE`` is backward-compatible: every row valid under
VARCHAR(64) is valid under VARCHAR(1000), so no existing row is touched.
Idempotent guard: a schema already at 1000 (e.g. re-created from the ORM via
the initial create_all migration) is a no-op.

The ORM ``Objection.requested_resolution`` is updated in lockstep to
String(1000).

Revision ID: p98fix
Revises: p97cons
Create Date: 2026-11-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "p98fix"
down_revision: str | None = "p97cons"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _current_len(conn) -> int | None:
    row = conn.execute(
        sa.text(
            """
            SELECT character_maximum_length
            FROM information_schema.columns
            WHERE table_schema = 'agora' AND table_name = 'objections'
              AND column_name = 'requested_resolution'
            """
        )
    ).first()
    return row[0] if row is not None else None


def upgrade() -> None:
    conn = op.get_bind()
    if _current_len(conn) in (1000, None):
        # Already wide enough (ORM-recreated schema) or column absent
        # (should not happen on a valid chain) — no-op, keeps a re-run safe.
        return
    conn.execute(sa.text("ALTER TABLE agora.objections ALTER COLUMN requested_resolution TYPE VARCHAR(1000)"))


def downgrade() -> None:
    # The dev schema is disposable (the initial migration's downgrade
    # drop_all-CASCADEs everything). Narrowing back to VARCHAR(64) can
    # truncate rows longer than 64 chars — acceptable here because the
    # downgrade-acceptance path runs against the disposable dev DB, and the
    # operation is guarded so a missing column cannot hard-fail the walk.
    conn = op.get_bind()
    if _current_len(conn) == 1000:
        conn.execute(
            sa.text("ALTER TABLE agora.objections ALTER COLUMN requested_resolution TYPE VARCHAR(64)")
        )
