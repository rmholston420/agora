"""T5.6: evidence_injection_jobs (spec §15.6 async evidence injection)

The operator's `inject-evidence` command is asynchronous bounded work with a
durable command/job reference: the command's effect transaction creates the
job row and the HTTP response returns 202 immediately; the worker claims
and processes the job (fetch -> source version + room grant + room event).
Crash-safe: a job left `pending` after a crash is simply claimed on the
next worker tick; the unique idempotency key makes an identical accepted
command replay the original job reference.

The id + FK columns are native `uuid` (matching every other table, which
uses `_uuid()` -> `UUID(as_uuid=False)`). The non-FK id-like columns
(source_id / source_version_id / grant_id) mirror the model's `String(36)`
typing — they carry the referenced uuids but are not constrained.

Revision ID: g5b2d4e6f7a8
Revises: f4a1c2d3e5b6
Create Date: 2026-11-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "g5b2d4e6f7a8"
down_revision: str | None = "f4a1c2d3e5b6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "evidence_injection_jobs"


def upgrade() -> None:
    conn = op.get_bind()
    insp = sa.inspect(conn)
    if insp.has_table(_TABLE):
        return
    op.create_table(
        _TABLE,
        sa.Column("id", postgresql.UUID(as_uuid=False), nullable=False),
        sa.Column("room_id", postgresql.UUID(as_uuid=False), nullable=False),
        sa.Column("run_id", postgresql.UUID(as_uuid=False), nullable=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("state", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("outcome", sa.String(length=32), nullable=True),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("source_id", sa.String(length=36), nullable=True),
        sa.Column("source_version_id", sa.String(length=36), nullable=True),
        sa.Column("grant_id", sa.String(length=36), nullable=True),
        sa.Column("passage_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("event_id", postgresql.UUID(as_uuid=False), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["room_id"], ["agora.rooms.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["run_id"], ["agora.runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["event_id"], ["agora.events.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("idempotency_key", name="uq_evidence_injection_idempotency"),
    )
    op.create_index("ix_evidence_injection_state", _TABLE, ["state", "created_at"])


def downgrade() -> None:
    conn = op.get_bind()
    insp = sa.inspect(conn)
    if insp.has_table(_TABLE):
        op.drop_index("ix_evidence_injection_state", table_name=_TABLE)
        op.drop_table(_TABLE)
