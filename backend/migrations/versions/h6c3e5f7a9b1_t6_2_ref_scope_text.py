"""T6.2: version-bound review assignments — widen phase_assignments.ref_scope

§14.6: "Review assignments bind claim versions so stale reviews cannot
satisfy new-version obligations." CROSS_EXAM/FOLLOWUP PhaseAssignment rows
now carry the round baseline as JSON (``{"round": <run.round>,
"claim_versions": {claim_id: current_version, ...}}``). With several claims
that document exceeds the legacy VARCHAR(256), so the column becomes
unbounded TEXT (dev schema: the type change is a plain ALTER).

Revision ID: h6c3e5f7a9b1
Revises: g5b2d4e6f7a8
Create Date: 2026-11-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "h6c3e5f7a9b1"
down_revision: str | None = "g5b2d4e6f7a8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE phase_assignments ALTER COLUMN ref_scope TYPE TEXT")


def downgrade() -> None:
    # Truncate-on-shrink would destroy baselines; the dev schema is
    # disposable (drop + recreate via the initial create_all migration).
    op.execute("ALTER TABLE phase_assignments ALTER COLUMN ref_scope TYPE VARCHAR(256)")
