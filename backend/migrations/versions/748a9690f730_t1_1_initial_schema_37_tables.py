"""t1.1 initial schema (37 tables)

Revision ID: 748a9690f730
Revises: 
Create Date: 2026-11-20 01:55:22.700768

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "748a9690f730"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

from agora.db.models import Base
from sqlalchemy import text  # noqa: E402


def upgrade() -> None:
    # The schema has FK cycles (agents <-> agent_instruction_versions,
    # rooms <-> runs, rooms/runs <-> activations, rooms <-> posts/...);
    # metadata.create_all resolves them with separate FK statements.
    # The ORM models are the single source of truth for the initial schema;
    # later revisions are plain Alembic diffs.
    conn = op.get_bind()
    conn.execute(text("DROP TABLE IF EXISTS agora_persist_probe"))
    Base.metadata.create_all(bind=conn)


def downgrade() -> None:
    # The schema has FK cycles (rooms<->runs, agents<->instruction versions,
    # model profiles<->profile versions, rooms<->activations), so
    # metadata.drop_all cannot order the drops (upgrade emitted separate FK
    # statements to survive the cycles). Downgrade to base is only meaningful
    # on a disposable database (T1.1 acceptance), so drop all tables with
    # CASCADE — CASCADE removes the cycle-crossing FKs, order is irrelevant.
    # alembic_version is left for Alembic itself.
    conn = op.get_bind()
    rows = conn.execute(
        text(
            "SELECT tablename FROM pg_tables "
            "WHERE schemaname = 'agora' AND tablename <> 'alembic_version'"
        )
    ).fetchall()
    for (name,) in rows:
        conn.execute(text(f'DROP TABLE agora."{name}" CASCADE'))
