"""T3.5: model_responses — persisted parsed decision (spec §9.3)

Revision ID: c3d5a7f9e1b2
Revises: b7c9d2e4f6a8
Create Date: 2026-11-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c3d5a7f9e1b2"
down_revision: str | None = "b7c9d2e4f6a8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # §9.3: "A completed parsed decision persisted in the application database
    # is reused after replay, even if its DBOS step checkpoint was not yet
    # written." One row per (activation, decision, repair) — the durable
    # decision that the commit step replays from without re-dispatching the
    # model. T1.1 builds fresh schemas from Base.metadata.create_all, so on a
    # disposable database the table already exists — guard with has_table.
    conn = op.get_bind()
    if sa.inspect(conn).has_table("model_responses"):
        return
    op.create_table(
        "model_responses",
        sa.Column("id", postgresql.UUID(as_uuid=False), nullable=False),
        sa.Column("activation_id", postgresql.UUID(as_uuid=False), nullable=False),
        sa.Column("decision_number", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("repair_number", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("logical_key", sa.String(length=256), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("batch_json", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["activation_id"], ["agora.activations.id"], ondelete="CASCADE"),
        sa.UniqueConstraint(
            "activation_id", "decision_number", "repair_number", name="uq_model_response_identity"
        ),
        sa.UniqueConstraint("logical_key", name="uq_model_response_logical"),
    )
    op.create_index("ix_model_responses_activation", "model_responses", ["activation_id"])


def downgrade() -> None:
    conn = op.get_bind()
    if not sa.inspect(conn).has_table("model_responses"):
        return
    op.drop_index("ix_model_responses_activation", table_name="model_responses")
    op.drop_table("model_responses")
