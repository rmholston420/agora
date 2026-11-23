"""P9.7 / ADR-0042: external consequential actions — three additive tables

Creates the operator catalog, the exact-call approval ledger, and the audit
trail:

* ``consequential_actions`` — operator-registered external actions (SEC-8).
  The agent may name a ``handle`` and fill ``args``; it can never supply the
  endpoint, method, or path. ``handle`` is unique; ``method`` is GET/POST.
* ``consequential_approvals`` — the exact-call approval ledger (SEC-7, the
  core). Unique (handle, fingerprint, run, agent) caps one pending approval
  per exact call per scope; ``state`` is pending/consumed/expired/revoked.
* ``consequential_invocations`` — the audit trail (SEC-10): one row per
  attempt (executed or denied), with the decision and external HTTP status.

Additive-only: no enum/data change to existing tables, no existing row
touched. All three tables carry ``created_at`` (the §6.1 rule).

Idempotent: the dev schema is disposable and the initial ``create_all``
migration shares one schema — it already materializes these three tables from
the ORM. So the upgrade guards every object (type / table / index) against a
prior create_all or re-run, and creates them (with the matching enum type) on
a chain that started from the pre-P9.7 schema.

Revision ID: p97cons
Revises: p96ext
Create Date: 2026-11-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "p97cons"
down_revision: str | None = "p96ext"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ENUM = "consequential_approval_state"

# (table, CREATE TABLE DDL) in dependency order (parent -> child).
_CREATE_TABLES: tuple[tuple[str, str], ...] = (
    (
        "consequential_actions",
        """
        CREATE TABLE consequential_actions (
            id           UUID PRIMARY KEY,
            handle       VARCHAR(64) NOT NULL,
            description  TEXT,
            method       VARCHAR(8) NOT NULL,
            base_url     VARCHAR(512) NOT NULL,
            path         VARCHAR(512) NOT NULL,
            arg_schema   JSONB NOT NULL,
            created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_consequential_action_handle UNIQUE (handle),
            CONSTRAINT ck_consequential_action_method CHECK (method IN ('GET', 'POST'))
        )
        """,
    ),
    (
        "consequential_approvals",
        """
        CREATE TABLE consequential_approvals (
            id                   UUID PRIMARY KEY,
            action_handle        VARCHAR(64) NOT NULL
                REFERENCES consequential_actions (handle) ON DELETE CASCADE,
            args_fingerprint     VARCHAR(64) NOT NULL,
            run_id               UUID,
            agent_id             VARCHAR(128) NOT NULL,
            room_id              UUID,
            state                consequential_approval_state NOT NULL,
            expires_at           TIMESTAMPTZ,
            consumed_effect_key  VARCHAR(256),
            consumed_at          TIMESTAMPTZ,
            issued_by            VARCHAR(128) NOT NULL,
            created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT fk_consequential_approval_run
                FOREIGN KEY (run_id) REFERENCES runs (id) ON DELETE SET NULL,
            CONSTRAINT fk_consequential_approval_room
                FOREIGN KEY (room_id) REFERENCES rooms (id) ON DELETE SET NULL,
            CONSTRAINT uq_consequential_approval_exact
                UNIQUE (action_handle, args_fingerprint, run_id, agent_id),
            CONSTRAINT ck_consequential_approval_state
                CHECK (state IN ('pending', 'consumed', 'expired', 'revoked'))
        )
        """,
    ),
    (
        "consequential_invocations",
        """
        CREATE TABLE consequential_invocations (
            id                UUID PRIMARY KEY,
            action_handle     VARCHAR(64) NOT NULL,
            args_fingerprint  VARCHAR(64) NOT NULL,
            args              JSONB NOT NULL DEFAULT '{}',
            room_id           UUID,
            run_id            UUID,
            agent_id          VARCHAR(128) NOT NULL,
            approval_id       UUID,
            outcome           VARCHAR(32) NOT NULL,
            denial_code       VARCHAR(64),
            external_status   INTEGER,
            created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT fk_consequential_invocation_room
                FOREIGN KEY (room_id) REFERENCES rooms (id) ON DELETE SET NULL,
            CONSTRAINT fk_consequential_invocation_run
                FOREIGN KEY (run_id) REFERENCES runs (id) ON DELETE SET NULL,
            CONSTRAINT fk_consequential_invocation_approval
                FOREIGN KEY (approval_id) REFERENCES consequential_approvals (id) ON DELETE SET NULL
        )
        """,
    ),
)

# (index, CREATE INDEX DDL)
_CREATE_INDEXES: tuple[tuple[str, str], ...] = (
    (
        "ix_consequential_approval_scope",
        "CREATE INDEX ix_consequential_approval_scope "
        "ON consequential_approvals (action_handle, args_fingerprint, run_id, agent_id, state)",
    ),
    (
        "ix_consequential_invocation_run",
        "CREATE INDEX ix_consequential_invocation_run "
        "ON consequential_invocations (run_id, created_at)",
    ),
    (
        "ix_consequential_invocation_handle",
        "CREATE INDEX ix_consequential_invocation_handle "
        "ON consequential_invocations (action_handle)",
    ),
)

# Drop order in downgrade: children first.
_TABLES_DROP_ORDER = ("consequential_invocations", "consequential_approvals", "consequential_actions")


def _has_table(conn: sa.engine.Connection, table: str) -> bool:
    row = conn.execute(
        sa.text("SELECT 1 FROM information_schema.tables WHERE table_name = :t"),
        {"t": table},
    ).first()
    return row is not None


def _has_column(conn: sa.engine.Connection, table: str, col: str) -> bool:
    row = conn.execute(
        sa.text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_name = :t AND column_name = :c"
        ),
        {"t": table, "c": col},
    ).first()
    return row is not None


def _has_index(conn: sa.engine.Connection, idx: str) -> bool:
    row = conn.execute(
        sa.text("SELECT 1 FROM pg_indexes WHERE indexname = :i"), {"i": idx}
    ).first()
    return row is not None


def _has_type(conn: sa.engine.Connection, name: str) -> bool:
    row = conn.execute(sa.text("SELECT 1 FROM pg_type WHERE typname = :t"), {"t": name}).first()
    return row is not None


def upgrade() -> None:
    conn = op.get_bind()
    if not _has_type(conn, _ENUM):
        conn.execute(
            sa.text(
                f"CREATE TYPE {_ENUM} AS ENUM ('pending', 'consumed', 'expired', 'revoked')"
            )
        )
    for table, ddl in _CREATE_TABLES:
        if _has_table(conn, table):
            continue  # already materialized (create_all / prior run)
        conn.execute(sa.text(ddl))
    for idx, ddl in _CREATE_INDEXES:
        if _has_index(conn, idx):
            continue
        conn.execute(sa.text(ddl))
    # The dev DB may have the invocations table (from an earlier p97cons
    # apply) without the audit `args` column; add it idempotently so the
    # ORM and the migration converge.
    if _has_table(conn, "consequential_invocations") and not _has_column(
        conn, "consequential_invocations", "args"
    ):
        conn.execute(
            sa.text(
                "ALTER TABLE consequential_invocations "
                "ADD COLUMN args JSONB NOT NULL DEFAULT '{}'"
            )
        )


def downgrade() -> None:
    # The dev schema is disposable; the initial migration's downgrade
    # drop_all-CASCADEs everything else. Drop these three (children first) and
    # the enum type. Guarded: a partially-downgraded disposable DB must not
    # hard-fail here.
    conn = op.get_bind()
    for t in _TABLES_DROP_ORDER:
        if _has_table(conn, t):
            conn.execute(sa.text(f'DROP TABLE agora."{t}" CASCADE'))
    conn.execute(sa.text(f"DROP TYPE IF EXISTS {_ENUM}"))
