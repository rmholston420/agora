"""SDX Phase S3 (ADR-SDX-007): dynamics metrics, alerts, intervention policies.

Additive objects (spec §10.1, S3 subset):

* ``sdx_dynamics_metrics``        — IMMUTABLE metric snapshots: one row per
  ``(room, scope, metric_key, inputs_digest, formula_version)``. The unique
  constraint is the idempotency guard: ``dynamics_recompute`` is a pure
  function of the event log plus formula version (spec §18), so a rerun (or
  a worker restart mid-recompute, T-SDX-42) produces the same
  ``inputs_digest`` and the insert is suppressed.
* ``sdx_dynamics_alerts``         — state table: one row per
  ``(room, alert_type, scope_kind, scope_id)`` with a
  ``open → acknowledged / resolved / expired`` lifecycle. Re-opening after
  resolution is a new row (the lifecycle columns reset), keeping the
  audit trail in the event stream (``dynamics.alert_opened/closed``).
* ``sdx_intervention_policies``   — IMMUTABLE operator-approved policy
  versions: the intervention rule set (thresholds + which responses are
  enabled), the A/B ``evaluation_mode`` (off / shadow / alternating,
  ADR-SDX-007), and the alternating seed. Approval is append-only: a new
  version, never an edit.

No backfill: projections are rebuilt from the event log by
``scripts/sdx_rebuild_projections.py`` (idempotent, spec §10.3).

Idempotent (soc1/sdx_0001 convention): every object is guarded; the dev
schema is disposable (spec §18 — rollback is the feature flag, not a
downgrade).

Revision ID: sdx_0005
Revises: sdx_0004
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "sdx_0005"
down_revision: str = "sdx_0004"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None

_CREATE_TABLES: list[tuple[str, str]] = [
    (
        "sdx_dynamics_metrics",
        """
        CREATE TABLE agora.sdx_dynamics_metrics (
            id              UUID NOT NULL,
            room_id         UUID NOT NULL,
            scope_kind      VARCHAR(16) NOT NULL,
            scope_id        VARCHAR(64) NOT NULL DEFAULT '',
            metric_key      VARCHAR(48) NOT NULL,
            value           JSONB NOT NULL,
            inputs_digest   VARCHAR(64) NOT NULL,
            formula_version VARCHAR(24) NOT NULL,
            computed_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (id),
            UNIQUE (room_id, scope_kind, scope_id, metric_key,
                    inputs_digest, formula_version),
            CONSTRAINT ck_sdx_metrics_scope CHECK (scope_kind IN
                    ('room', 'thread', 'ballot', 'target')),
            CONSTRAINT ck_sdx_metrics_formula CHECK (
                    formula_version ~ '^[a-z0-9_-]+$')
        )
        """,
    ),
    (
        "sdx_dynamics_alerts",
        """
        CREATE TABLE agora.sdx_dynamics_alerts (
            id                  UUID NOT NULL,
            room_id             UUID NOT NULL,
            alert_type          VARCHAR(40) NOT NULL,
            scope_kind          VARCHAR(16) NOT NULL,
            scope_id            VARCHAR(64) NOT NULL DEFAULT '',
            metric_snapshot_ids UUID[] NOT NULL DEFAULT '{}',
            status              VARCHAR(16) NOT NULL DEFAULT 'open',
            recommendation      TEXT NOT NULL DEFAULT '',
            opened_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
            closed_at           TIMESTAMPTZ,
            created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (id),
            UNIQUE (room_id, alert_type, scope_kind, scope_id),
            CONSTRAINT ck_sdx_alerts_status CHECK (status IN
                    ('open', 'acknowledged', 'resolved', 'expired')),
            CONSTRAINT ck_sdx_alerts_scope CHECK (scope_kind IN
                    ('room', 'thread', 'ballot', 'target'))
        )
        """,
    ),
    (
        "sdx_intervention_policies",
        """
        CREATE TABLE agora.sdx_intervention_policies (
            id                     UUID NOT NULL,
            room_id                UUID NOT NULL,
            version                INTEGER NOT NULL,
            rules                  JSONB NOT NULL,
            evaluation_mode        VARCHAR(16) NOT NULL DEFAULT 'off',
            seed                   VARCHAR(24) NOT NULL DEFAULT '',
            approved_by_operator_at TIMESTAMPTZ,
            created_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (id),
            UNIQUE (room_id, version),
            CONSTRAINT ck_sdx_intervention_mode CHECK (evaluation_mode IN
                    ('off', 'shadow', 'alternating'))
        )
        """,
    ),
]

_CREATE_INDEXES: list[tuple[str, str]] = [
    (
        "ix_sdx_metrics_room_key",
        "CREATE INDEX ix_sdx_metrics_room_key ON agora.sdx_dynamics_metrics"
        " (room_id, metric_key, computed_at)",
    ),
    (
        "ix_sdx_metrics_scope",
        "CREATE INDEX ix_sdx_metrics_scope ON agora.sdx_dynamics_metrics (room_id, scope_kind, scope_id)",
    ),
    (
        "ix_sdx_alerts_room_status",
        "CREATE INDEX ix_sdx_alerts_room_status ON agora.sdx_dynamics_alerts (room_id, status, opened_at)",
    ),
]


def _has_table(conn: sa.engine.Connection, table: str) -> bool:
    row = conn.execute(
        sa.text(
            "SELECT 1 FROM information_schema.tables "
            "WHERE table_schema = 'agora' AND table_name = :t"
        ),
        {"t": table},
    ).first()
    return row is not None


def upgrade() -> None:
    conn = op.get_bind()
    for table, ddl in _CREATE_TABLES:
        if _has_table(conn, table):
            continue
        conn.execute(sa.text(ddl))
    for idx, ddl in _CREATE_INDEXES:
        if conn.execute(sa.text("SELECT 1 FROM pg_indexes WHERE indexname = :i"), {"i": idx}).first():
            continue
        conn.execute(sa.text(ddl))


def downgrade() -> None:
    # Dev schema is disposable; a populated SDX schema is NOT downgraded in
    # place (spec §18 — rollback is the feature flag, not a migration). Drop
    # the new objects, guarded.
    conn = op.get_bind()
    for idx, _ddl in _CREATE_INDEXES:
        if conn.execute(sa.text("SELECT 1 FROM pg_indexes WHERE indexname = :i"), {"i": idx}).first():
            conn.execute(sa.text(f"DROP INDEX agora.{idx}"))
    for table, _ddl in reversed(_CREATE_TABLES):
        if _has_table(conn, table):
            conn.execute(sa.text(f'DROP TABLE agora."{table}" CASCADE'))
