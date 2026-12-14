"""Motion 03-F6 / ADR-0015 option (c): the F6-config-c code-version checkpoint
table.

Creates ``code_checkpoints`` — one row per durable activation workflow step
execution, keyed on ``(activation_id, step_key, ordinal)``, carrying the
code-version hash and the step's normalized code-signature hash that the step
was checkpointed under (the flag basis for the option (c) boundary policy: a
mid-run code-version change is hash-detectable, so recovery re-executes ONLY
the flagged step; non-flagged steps' store authority stands).

Additive-only: 1 table + 1 unique index + 1 lookup index, 0 enum types
(``code_version`` / ``signature_hash`` are plain VARCHAR hex). No existing
table touched. The table carries ``created_at`` (the §6.1 house invariant).

Idempotent: the dev schema is disposable and the initial ``create_all``
migration shares one schema — it already materializes this table from the ORM.
So the upgrade guards every object (table / index) against a prior create_all
or re-run, and creates them on a chain that started from the pre-F6 schema.

Note on the down-revision: the task brief named ``sdx_0008`` as the head, but
the actual alembic head of this tree is ``b9c7a2e4d1f0`` (ADR-0083
``room_members.seat``); this migration chains from the REAL head so
``alembic upgrade head`` advances validly. (``alembic heads`` confirmed
``b9c7a2e4d1f0 (head)`` at 2026-12-14.)

Revision ID: f6cons
Revises: b9c7a2e4d1f0
Create Date: 2026-12-14
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f6cons"
down_revision: str | None = "b9c7a2e4d1f0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "code_checkpoints"

# (table, CREATE TABLE DDL) — no child tables (activation_id is a plain FK,
# so no child-table drop order is needed beyond the table itself).
_CREATE_TABLES: tuple[tuple[str, str], ...] = (
    (
        _TABLE,
        """
        CREATE TABLE code_checkpoints (
            id               UUID PRIMARY KEY,
            activation_id    UUID NOT NULL
                REFERENCES activations (id) ON DELETE CASCADE,
            step_name        VARCHAR(128) NOT NULL,
            step_key         VARCHAR(128) NOT NULL,
            ordinal          INTEGER NOT NULL,
            code_version     VARCHAR(64),
            signature_hash   VARCHAR(64),
            created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_code_checkpoint UNIQUE (activation_id, step_key, ordinal)
        )
        """,
    ),
)

# (index, CREATE INDEX DDL)
_CREATE_INDEXES: tuple[tuple[str, str], ...] = (
    (
        "ix_code_checkpoints_activation",
        "CREATE INDEX ix_code_checkpoints_activation ON code_checkpoints (activation_id)",
    ),
)


def _has_table(conn: sa.engine.Connection, table: str) -> bool:
    row = conn.execute(
        sa.text("SELECT 1 FROM information_schema.tables WHERE table_name = :t"),
        {"t": table},
    ).first()
    return row is not None


def _has_column(conn: sa.engine.Connection, table: str, col: str) -> bool:
    row = conn.execute(
        sa.text("SELECT 1 FROM information_schema.columns WHERE table_name = :t AND column_name = :c"),
        {"t": table, "c": col},
    ).first()
    return row is not None


def _has_index(conn: sa.engine.Connection, idx: str) -> bool:
    row = conn.execute(sa.text("SELECT 1 FROM pg_indexes WHERE indexname = :i"), {"i": idx}).first()
    return row is not None


def upgrade() -> None:
    conn = op.get_bind()
    for table, ddl in _CREATE_TABLES:
        if _has_table(conn, table):
            continue  # already materialized (create_all / prior run)
        conn.execute(sa.text(ddl))
    for idx, ddl in _CREATE_INDEXES:
        if _has_index(conn, idx):
            continue
        conn.execute(sa.text(ddl))
    # Convergence: if the table predates the code-version columns (a dev DB
    # that had an earlier code_checkpoints shape), add them idempotently so
    # the ORM and the migration converge.
    if _has_table(conn, _TABLE):
        for col, ddl in (
            ("code_version", "ALTER TABLE code_checkpoints ADD COLUMN code_version VARCHAR(64)"),
            ("signature_hash", "ALTER TABLE code_checkpoints ADD COLUMN signature_hash VARCHAR(64)"),
        ):
            if not _has_column(conn, _TABLE, col):
                conn.execute(sa.text(ddl))


def downgrade() -> None:
    # The dev schema is disposable; the initial migration's downgrade
    # drop_all-CASCADEs everything else. Drop the table (its only index
    # rides with it) and guard: a partially-downgraded disposable DB must
    # not hard-fail here.
    conn = op.get_bind()
    for idx, _ddl in _CREATE_INDEXES:
        if _has_index(conn, idx):
            conn.execute(sa.text(f'DROP INDEX agora."{idx}"'))
    if _has_table(conn, _TABLE):
        conn.execute(sa.text(f'DROP TABLE agora."{_TABLE}" CASCADE'))
