"""P9.1 / ADR-0036: embeddings + hybrid library search (passage vectors)

Adds the pgvector-backed column the hybrid search ranks over:

* ``CREATE EXTENSION IF NOT EXISTS vector`` — idempotent; the dev database
  already carries it (verified live: ``vector 0.8.7``), §2.1 says it MAY be
  installed at bootstrap.
* ``passages.embedding`` — a ``vector(<dim>)`` column, nullable. Rows that
  are never (or failed to be) embedded stay NULL and are invisible to the
  vector leg only; the FTS leg still covers them. The dimension is an
  operator setting (``AGORA_EMBED_DIM``), so when it is unset (embeddings
  disabled) the column is added as plain ``vector`` (no dim bound) and is
  simply never written — the schema exists, the feature stays off.
* ``ix_passages_embedding`` — HNSW cosine index, created only when the dim
  is known (HNSW requires a fixed dimension); guarded no-op otherwise.

The migration NEVER calls the model endpoint — backfilling vectors is a
separate operator action (``services/embed_backfill.py``), because a
migration must be model-free and idempotent.

Idempotent: the dev schema is disposable and the initial ``create_all``
migration shares one schema — every change is guarded.

Revision ID: p91emb
Revises: k1f5a6b7c8d9
Create Date: 2026-11-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "p91emb"
down_revision: str | None = "k1f5a6b7c8d9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_HNSW = "ix_passages_embedding"
_COL = "embedding"
_EXT = "vector"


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


def _embed_dim() -> int | None:
    """The operator's configured embedding dimension (0/None = disabled)."""
    import os

    raw = os.environ.get("AGORA_EMBED_DIM", "").strip()
    try:
        d = int(raw)
    except ValueError:
        return None
    return d if d > 0 else None


def upgrade() -> None:
    conn = op.get_bind()
    conn.execute(sa.text(f"CREATE EXTENSION IF NOT EXISTS {_EXT}"))
    if _has_column(conn, "passages", _COL):
        return  # already present — idempotent no-op
    dim = _embed_dim()
    col_type = f"vector({dim})" if dim else "vector"
    conn.execute(sa.text(f"ALTER TABLE passages ADD COLUMN {_COL} {col_type}"))
    if dim and not _has_index(conn, _HNSW):
        # CONCURRENTLY cannot run inside a transaction block — alembic
        # wraps migrations in one by default, so open an autocommit block.
        with op.get_context().autocommit_block():
            conn.execute(
                sa.text(
                    "CREATE INDEX CONCURRENTLY IF NOT EXISTS "
                    f"{_HNSW} ON passages USING hnsw ({_COL} vector_cosine_ops) "
                    "WITH (m = 16, ef_construction = 64)"
                )
            )


def downgrade() -> None:
    conn = op.get_bind()
    if _has_index(conn, _HNSW):
        with op.get_context().autocommit_block():
            conn.execute(sa.text(f"DROP INDEX CONCURRENTLY IF EXISTS {_HNSW}"))
    if _has_column(conn, "passages", _COL):
        conn.execute(sa.text(f"ALTER TABLE passages DROP COLUMN IF EXISTS {_COL}"))
    # NOTE: we do NOT drop the extension — other future work may use it and
    # dropping it is destructive; the disposable-DB acceptance path
    # recreates everything from the initial create_all migration instead.
