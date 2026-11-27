"""SOC-11 (11d): add the ``family`` action-family column to the capability
suite tables.

Revision ID: soc11d
Revises: soc8d

§21.5 (SOC-11 11d) generalizes the fingerprinted capability suite from the
single research action grammar (``ActionBatch`` / wire schema v1) to TWO
action families: research (the round of record, unchanged) and forum
(``ForumActionBatch`` / wire schema v2, ``core/forum_actions.py``). The same
ten acceptance tests and thresholds run against the forum discriminated union
+ its action grammar.

To distinguish forum capability reports from research ones PER PROFILE
VERSION — so the §21.5 dispatch gate (family-aware) never lets a research
report unblock a forum run, and never the reverse — both capability tables
gain a ``family`` column:

* ``capability_reports.family`` — the grammar the report was tested against.
  The dispatch gate (workflow.py) reads "latest usable report per profile
  version AND family", so a forum run stays blocked until a FORUM-family
  report is usable.
* ``capability_test_jobs.family`` — the family the worker runs the suite
  against when it leases the job; the stored report carries the same value.

Both default to ``research``: every pre-11d report/job is research, so the
round-of-record path and all existing rows are byte-identical (no data
migrate). The column is ``NOT NULL DEFAULT 'research'`` so existing rows are
backfilled in place.

Idempotent (soc1/soc8a/soc8d convention): the T1.1 initial migration
materializes ALL ORM tables via ``Base.metadata.create_all`` — the disposable
downgrade→upgrade acceptance test reaches this revision with the column
already present — so every statement is guarded.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "soc11d"
down_revision: str = "soc8d"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def _has_column(conn: sa.engine.Connection, table: str, col: str) -> bool:
    # Schema-filtered: the capability tables live in the ``agora`` app schema
    # (the T1.1 create_all ran under the ``agora`` user, so unqualified names
    # resolved there). Filter on table_schema so the guard is unambiguous even
    # though the migration connection's search_path is "$user", public.
    row = conn.execute(
        sa.text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_schema = 'agora' AND table_name = :t AND column_name = :c"
        ),
        {"t": table, "c": col},
    ).first()
    return row is not None


def upgrade() -> None:
    conn = op.get_bind()
    # The capability tables live in the ``agora`` schema (the app schema);
    # the migration connection's search_path is "$user", public, so qualify.
    for table in ("capability_reports", "capability_test_jobs"):
        if not _has_column(conn, table, "family"):
            conn.execute(
                sa.text(
                    f"ALTER TABLE agora.{table} "
                    "ADD COLUMN family VARCHAR(16) NOT NULL DEFAULT 'research'"
                )
            )


def downgrade() -> None:
    # Disposable dev schema (the initial migration's downgrade drop_all
    # CASCADEs everything). Drop the additive column; guard so a partially
    # downgraded DB must not hard-fail.
    conn = op.get_bind()
    for table in ("capability_test_jobs", "capability_reports"):
        if _has_column(conn, table, "family"):
            conn.execute(sa.text(f"ALTER TABLE agora.{table} DROP COLUMN family"))
