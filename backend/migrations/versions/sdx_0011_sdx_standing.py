"""SDX Phase S5 (ADR-SDX-011): standing, calibration mappings, operator ratings.

Additive objects (spec §10.1, S5 subset):

* ``sdx_standing_snapshots``  — IMMUTABLE per-(room, agent) contribution
  record: formula version, sliding window, the 7 axis values (counts +
  bounded rates, never a composite score — spec §5.2) and the per-axis
  sample sizes. ``inputs_digest`` is the hash of the ledger inputs +
  window; the unique ``(room, agent, formula_version, inputs_digest)``
  constraint makes a re-run on unchanged state a no-op (spec §11.7,
  T-SDX-11: "recompute twice → identical rows; no duplicates").
* ``sdx_calibration_mappings`` — IMMUTABLE operator-set binary outcome
  mapping per research launch (spec §5.2: "set by the operator at launch
  time... never estimated by a model"). Without a mapping, calibration is
  not computed for that launch's proposals.
* ``sdx_operator_ratings``    — operator 3-point content ratings
  (spec §9.2). Append-only log; the CURRENT rating per target is the
  latest ``rated_at`` (the "current + history" mutability level — history
  is the table itself). Never shown to agents, never feeds standing
  directly; used only for offline evaluation (§9.3).

No backfill (spec §10.3): snapshots are pure functions of the ledger +
formula version and are rebuilt by ``scripts/sdx_rebuild_projections.py``
when it extends to standing.

Idempotent (sdx_0010 convention): every object is guarded; the dev
schema is disposable (spec §18 — rollback is the feature flag, not a
downgrade).

Revision ID: sdx_0011
Revises: sdx_0010
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "sdx_0011"
down_revision: str = "sdx_0010"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None

_CREATE_TABLES: list[tuple[str, str]] = [
    (
        "sdx_standing_snapshots",
        """
        CREATE TABLE agora.sdx_standing_snapshots (
            id              UUID NOT NULL,
            room_id         UUID NOT NULL,
            agent_id        UUID NOT NULL,
            formula_version VARCHAR(32) NOT NULL,
            window_start    TIMESTAMPTZ NOT NULL,
            window_end      TIMESTAMPTZ NOT NULL,
            axes            JSONB NOT NULL DEFAULT '{}',
            sample_sizes    JSONB NOT NULL DEFAULT '{}',
            inputs_digest   VARCHAR(64) NOT NULL,
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (id),
            UNIQUE (room_id, agent_id, formula_version, inputs_digest),
            CONSTRAINT ck_sdx_standing_window CHECK (window_start < window_end),
            CONSTRAINT ck_sdx_standing_formula CHECK (formula_version !~ '\\.'),
            CONSTRAINT fk_sdx_standing_room FOREIGN KEY (room_id)
                REFERENCES agora.rooms (id) ON DELETE CASCADE,
            CONSTRAINT fk_sdx_standing_agent FOREIGN KEY (agent_id)
                REFERENCES agora.agents (id) ON DELETE CASCADE
        )
        """,
    ),
    (
        "sdx_calibration_mappings",
        """
        CREATE TABLE agora.sdx_calibration_mappings (
            id                UUID NOT NULL,
            launch_id         UUID NOT NULL,
            outcome_value     NUMERIC(4, 2) NOT NULL,
            rule_text         TEXT NOT NULL DEFAULT '',
            set_by_operator_at TIMESTAMPTZ NOT NULL,
            created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (id),
            UNIQUE (launch_id),
            CONSTRAINT ck_sdx_calibration_binary CHECK (outcome_value IN (0, 1)),
            CONSTRAINT fk_sdx_calibration_launch FOREIGN KEY (launch_id)
                REFERENCES agora.research_launches (id) ON DELETE CASCADE
        )
        """,
    ),
    (
        "sdx_operator_ratings",
        """
        CREATE TABLE agora.sdx_operator_ratings (
            id           UUID NOT NULL,
            room_id      UUID NOT NULL,
            target_kind  VARCHAR(16) NOT NULL,
            target_id    VARCHAR(64) NOT NULL,
            rating       VARCHAR(16) NOT NULL,
            rated_by     VARCHAR(64) NOT NULL DEFAULT 'operator',
            rated_at     TIMESTAMPTZ NOT NULL,
            created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (id),
            CONSTRAINT ck_sdx_rating_kind CHECK (target_kind IN ('post', 'thread_digest')),
            CONSTRAINT ck_sdx_rating_scale CHECK (rating IN ('not_useful', 'somewhat', 'useful')),
            CONSTRAINT fk_sdx_rating_room FOREIGN KEY (room_id)
                REFERENCES agora.rooms (id) ON DELETE CASCADE
        )
        """,
    ),
]

_CREATE_INDEXES: list[tuple[str, str]] = [
    (
        "ix_sdx_standing_lookup",
        "CREATE INDEX ix_sdx_standing_lookup ON agora.sdx_standing_snapshots"
        " (room_id, agent_id, created_at DESC)",
    ),
    (
        "ix_sdx_rating_current",
        "CREATE INDEX ix_sdx_rating_current ON agora.sdx_operator_ratings"
        " (room_id, target_kind, target_id, rated_at DESC)",
    ),
]


def _has_table(conn: sa.engine.Connection, table: str) -> bool:
    return (
        conn.execute(
            sa.text(
                "SELECT 1 FROM information_schema.tables"
                " WHERE table_schema = 'agora' AND table_name = :t"
            ),
            {"t": table},
        )
        .scalar()
        is not None
    )


def _has_index(conn: sa.engine.Connection, index: str) -> bool:
    return (
        conn.execute(
            sa.text("SELECT 1 FROM pg_indexes WHERE indexname = :i"), {"i": index}
        )
        .first()
        is not None
    )


def upgrade() -> None:
    conn = op.get_bind()
    for table, ddl in _CREATE_TABLES:
        if _has_table(conn, table):
            continue
        conn.execute(sa.text(ddl))
    for idx, ddl in _CREATE_INDEXES:
        if _has_index(conn, idx):
            continue
        conn.execute(sa.text(ddl))


def downgrade() -> None:
    # Dev schema is disposable; a populated SDX schema is NOT downgraded in
    # place (spec §18 — rollback is the feature flag, not a migration).
    conn = op.get_bind()
    for idx, _ddl in _CREATE_INDEXES:
        if _has_index(conn, idx):
            conn.execute(sa.text(f"DROP INDEX agora.{idx}"))
    for table, _ddl in reversed(_CREATE_TABLES):
        if _has_table(conn, table):
            conn.execute(sa.text(f'DROP TABLE agora."{table}" CASCADE'))
