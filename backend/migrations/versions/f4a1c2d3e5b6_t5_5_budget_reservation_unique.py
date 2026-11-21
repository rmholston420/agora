"""T5.5: budget_reservations unique per logical operation (spec §11.5)

§11.5: "Reservations are unique per logical operation and cannot be
released twice." A recovered step must never reserve a second unit for the
same logical tool call, so the constraint is the database-level guarantee
(the application also reuses the durable ToolCall row before reserving).

Revision ID: f4a1c2d3e5b6
Revises: e5f6a7b8c9d0
Create Date: 2026-11-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f4a1c2d3e5b6"
down_revision: str | None = "e5f6a7b8c9d0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CONSTRAINT = "uq_budget_reservation_logical_operation"


def upgrade() -> None:
    conn = op.get_bind()
    insp = sa.inspect(conn)
    existing = {c["name"] for c in insp.get_unique_constraints("budget_reservations")}
    if _CONSTRAINT not in existing:
        op.create_unique_constraint(
            _CONSTRAINT, "budget_reservations", ["logical_operation"]
        )


def downgrade() -> None:
    conn = op.get_bind()
    insp = sa.inspect(conn)
    existing = {c["name"] for c in insp.get_unique_constraints("budget_reservations")}
    if _CONSTRAINT in existing:
        op.drop_constraint(_CONSTRAINT, "budget_reservations", type_="unique")
