"""SOC-8 (8d): add the ``research_result`` post kind to ``post_kind``

Revision ID: soc8d
Revises: soc8a

SOC 1.0 §12 publishes a CHILD research/debate artifact back into the origin
forum as a server-authored ``research_result`` post — a purpose-specific
PROJECTION (provenance, contested findings, material objections, evidence
gaps, resource uncertainty), never the raw child artifact. ``research_result``
is a SERVER post kind (``core.social.SERVER_POST_KINDS``; an agent action can
never create it), but the live ``agora.post_kind`` enum only carries the eight
research-protocol values (finding/question/objection/comment/evidence_request/
operator_note/synthesis/framing) — it was never extended for the forum
server-origin kinds. The shared ``posts`` table is written by both the research
protocol (those eight) and the forum (comment/question/operator_note, which
already exist) + this publication projection (research_result), so the value
must be present on the enum or the publication INSERT fails with
``invalid input value for enum post_kind``.

The value is added the same transaction-safe way ``hybrid`` was added in soc8a
(``ALTER TYPE ... ADD VALUE IF NOT EXISTS`` is transaction-safe since PG 12;
the value is inert until (8d) authors a research_result post).

Every statement is guarded (soc1/soc8a convention): the T1.1 initial migration
materializes ALL ORM tables via ``Base.metadata.create_all`` — the disposable
downgrade→upgrade acceptance test therefore reaches this revision with the enum
already present, and the guard makes the DDL idempotent.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "soc8d"
down_revision: str = "soc8a"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def _enum_has_value(conn: sa.engine.Connection, enum_type: str, value: str) -> bool:
    row = conn.execute(
        sa.text(
            "SELECT 1 FROM pg_enum e "
            "JOIN pg_type t ON e.enumtypid = t.oid "
            "WHERE t.typname = :t AND e.enumlabel = :v"
        ),
        {"t": enum_type, "v": value},
    ).first()
    return row is not None


def upgrade() -> None:
    conn = op.get_bind()
    # §12: the server-origin research_result post kind on the live enum.
    if not _enum_has_value(conn, "post_kind", "research_result"):
        conn.execute(sa.text("ALTER TYPE agora.post_kind ADD VALUE IF NOT EXISTS 'research_result'"))


def downgrade() -> None:
    # Disposable dev schema (the initial migration's downgrade drop_all
    # CASCADEs everything). Dropping a PostgreSQL enum value is NOT supported;
    # the value is inert on a disposable downgraded DB, matching soc8a.
    return
