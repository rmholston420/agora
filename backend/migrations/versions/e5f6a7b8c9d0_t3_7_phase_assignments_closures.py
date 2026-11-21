"""T3.7: phase_assignments + run_closures — protocol coordinator (spec §14.3/§14.5/§18.1)

Revision ID: e5f6a7b8c9d0
Revises: c3d5a7f9e1b2
Create Date: 2026-11-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e5f6a7b8c9d0"
down_revision: str | None = "c3d5a7f9e1b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    conn = op.get_bind()
    insp = sa.inspect(conn)
    if insp.has_table("phase_assignments"):
        return
    op.create_table(
        "phase_assignments",
        sa.Column("id", postgresql.UUID(as_uuid=False), nullable=False),
        sa.Column("run_id", postgresql.UUID(as_uuid=False), nullable=False),
        sa.Column("room_id", postgresql.UUID(as_uuid=False), nullable=False),
        sa.Column("agent_id", postgresql.UUID(as_uuid=False), nullable=False),
        sa.Column("phase", sa.String(length=64), nullable=False),
        sa.Column("phase_generation", sa.Integer(), nullable=False),
        sa.Column(
            "role",
            sa.Enum(
                "chair",
                "investigator",
                "critic",
                "auditor",
                "synthesizer",
                "operator",
                name="protocol_role",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("ref_scope", sa.String(length=256), nullable=True),
        sa.Column("cap", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("activations", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("state", sa.String(length=32), nullable=False, server_default="open"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["run_id"], ["agora.runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["room_id"], ["agora.rooms.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["agent_id"], ["agora.agents.id"]),
        sa.UniqueConstraint("run_id", "agent_id", "phase", "phase_generation", name="uq_phase_assignment"),
    )
    op.create_index("ix_phase_assignment_run", "phase_assignments", ["run_id", "phase_generation"])
    op.create_table(
        "run_closures",
        sa.Column("id", postgresql.UUID(as_uuid=False), nullable=False),
        sa.Column("run_id", postgresql.UUID(as_uuid=False), nullable=False),
        sa.Column("room_id", postgresql.UUID(as_uuid=False), nullable=False),
        sa.Column("phase", sa.String(length=64), nullable=False),
        sa.Column("stop_reason", sa.String(length=64), nullable=True),
        sa.Column("report", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("partial", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["run_id"], ["agora.runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["room_id"], ["agora.rooms.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("run_id", name="uq_run_closure_one"),
    )


def downgrade() -> None:
    op.drop_table("run_closures")
    op.drop_index("ix_phase_assignment_run", table_name="phase_assignments")
    op.drop_table("phase_assignments")
