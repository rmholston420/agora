"""SDX Phase S3 (ADR-SDX-007): interaction edge projection.

``sdx_interaction_edges`` (spec §10.1) is the CURRENT weighted edge
projection of the room's interaction graph, maintained incrementally from
committed events and reproducible from scratch by
``scripts/sdx_rebuild_projections.py`` (idempotent, spec §10.3 / T-SDX-45).

One row per ``(room, src, dst, edge_type)``; ``weight`` is the accumulated
weight and ``last_event_seq`` the source event's ``room_seq`` (monotonic,
used to order incremental bumps). Independent-phase child-run content never
enters this projection (INV-5 / T-SDX-24): child-run posts are excluded
until their run is terminal.

Edge types + base weights (spec §7.1): reply 1.0, mention 0.5, reaction
0.25, stance_agree 0.5, citation 0.75. In v1.1 ``citation`` has no post→post
source (forum citations target source passages, not peer posts), so it is
reserved and documented in the reconciliation note — the other four types
are live.

Idempotent (soc1/sdx_0001 convention); the dev schema is disposable (spec
§18 — rollback is the feature flag, not a downgrade).

Revision ID: sdx_0006
Revises: sdx_0005
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "sdx_0006"
down_revision: str = "sdx_0005"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None

_CREATE_TABLES: list[tuple[str, str]] = [
    (
        "sdx_interaction_edges",
        """
        CREATE TABLE agora.sdx_interaction_edges (
            room_id         UUID NOT NULL,
            src_agent_id    UUID NOT NULL,
            dst_agent_id    UUID NOT NULL,
            edge_type       VARCHAR(24) NOT NULL,
            weight          NUMERIC(14, 6) NOT NULL DEFAULT 0,
            last_event_seq  BIGINT NOT NULL DEFAULT 0,
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (room_id, src_agent_id, dst_agent_id, edge_type),
            CONSTRAINT ck_sdx_edge_type CHECK (edge_type IN
                    ('reply', 'mention', 'reaction', 'stance_agree', 'citation')),
            CONSTRAINT ck_sdx_edge_no_self CHECK (src_agent_id <> dst_agent_id)
        )
        """,
    ),
]

_CREATE_INDEXES: list[tuple[str, str]] = [
    ("ix_sdx_edges_room", "CREATE INDEX ix_sdx_edges_room ON agora.sdx_interaction_edges (room_id)"),
    ("ix_sdx_edges_dst", "CREATE INDEX ix_sdx_edges_dst ON agora.sdx_interaction_edges (dst_agent_id)"),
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
    conn = op.get_bind()
    for idx, _ddl in _CREATE_INDEXES:
        if conn.execute(sa.text("SELECT 1 FROM pg_indexes WHERE indexname = :i"), {"i": idx}).first():
            conn.execute(sa.text(f"DROP INDEX agora.{idx}"))
    for table, _ddl in reversed(_CREATE_TABLES):
        if _has_table(conn, table):
            conn.execute(sa.text(f'DROP TABLE agora."{table}" CASCADE'))
