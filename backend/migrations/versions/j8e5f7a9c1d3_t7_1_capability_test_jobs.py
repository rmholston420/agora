"""T7.1: capability test durable jobs + report selected_mode output mode

§21.5: the selected capability output mode is one of
``json_schema``/``tool_call``/``prompted`` — NOT a room protocol mode. The
T1.1 ``capability_reports.selected_mode`` column was typed on the shared
``room_mode`` enum by construction (create_all predates T7.1); the spec
wins, so the column is re-typed to a plain string (the table is empty —
no rows to convert).

Also adds ``capability_test_jobs``: the durable work row for an authorized
asynchronous capability run (§16.2: POST returns 202 + job reference; the
worker claims + processes the job, then stores the fingerprinted
``capability_reports`` row). Same leasing semantics as
``evidence_injection_jobs`` (FOR UPDATE SKIP LOCKED + lease reclaim).

Idempotent (the dev schema is disposable; the initial create_all migration
and alembic share one schema — guard every change).

Revision ID: j8e5f7a9c1d3
Revises: i7d4e6f8a9c2
Create Date: 2026-11-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "j8e5f7a9c1d3"
down_revision: str | None = "i7d4e6f8a9c2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_JOBS_TABLE = "capability_test_jobs"


def _selected_mode_type(conn: sa.engine.Connection) -> str | None:
    row = conn.execute(
        sa.text(
            "SELECT udt_name FROM information_schema.columns "
            "WHERE table_schema = 'agora' AND table_name = 'capability_reports' "
            "AND column_name = 'selected_mode'"
        )
    ).first()
    return row[0] if row else None


def upgrade() -> None:
    conn = op.get_bind()
    insp = sa.inspect(conn)

    # 1. selected_mode: room_mode enum -> VARCHAR(32) output mode (§21.5).
    report_cols = {c["name"] for c in insp.get_columns("capability_reports")}
    if "selected_mode" in report_cols and _selected_mode_type(conn) == "room_mode":
        conn.execute(sa.text("ALTER TABLE agora.capability_reports DROP COLUMN selected_mode"))
        conn.execute(sa.text("ALTER TABLE agora.capability_reports ADD COLUMN selected_mode VARCHAR(32)"))

    # 2. Durable capability test jobs.
    if insp.has_table(_JOBS_TABLE):
        return
    op.create_table(
        _JOBS_TABLE,
        sa.Column("id", postgresql.UUID(as_uuid=False), nullable=False),
        sa.Column(
            "profile_version_id",
            postgresql.UUID(as_uuid=False),
            sa.ForeignKey("model_profile_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("state", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("outcome", sa.String(length=32), nullable=True),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("report_id", postgresql.UUID(as_uuid=False), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key", name="uq_capability_test_idempotency"),
        sa.CheckConstraint(
            "state IN ('pending','processing','completed','failed')",
            name="ck_capability_test_state",
        ),
    )
    op.create_index("ix_capability_test_state", _JOBS_TABLE, ["state", "created_at"])


def downgrade() -> None:
    # Disposable dev schema: documented best-effort. The jobs table drops
    # cleanly; selected_mode stays VARCHAR (the room_mode enum is shared with
    # rooms.mode and cannot be dropped — a full re-scaffold recreates the dev
    # DB via the initial create_all migration).
    op.drop_index("ix_capability_test_state", table_name=_JOBS_TABLE)
    op.drop_table(_JOBS_TABLE)
