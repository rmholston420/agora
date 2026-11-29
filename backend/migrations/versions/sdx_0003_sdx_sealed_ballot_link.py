"""SDX Phase S2 (ADR-SDX-003/006): sealed-stance ballot link + lineage outcome.

Additive objects (spec §4.3 / §6.3):

* ``sdx_stances.ballot_id`` — the ballot a SEALED stance was committed to
  (ADR-SDX-006 commit–reveal). Non-null only for sealed stances; the reveal
  mutation flips every row of the ballot to visible in ONE transaction
  (T-SDX-14).
* ``ck_ballot_outcome`` — gains ``no_decision_lineage`` (ADR-SDX-003: the
  optional lineage quorum guard closure branch).
* ``ck_proposal_state`` — gains ``no_decision_lineage``: a guard-closed
  ballot is a CLOSURE, not a deferral (ADR-SDX-003 §4) — the proposal leaves
  BALLOT_OPEN exactly like any other terminal closure and carries "no
  recommendation" (identical handling to ``expired``).

Idempotent (soc1/sdx_0001 convention): every object is guarded; the dev
schema is disposable (spec §18 — rollback is the feature flag, not a
downgrade).

Revision ID: sdx_0003
Revises: sdx_0002
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "sdx_0003"
down_revision: str = "sdx_0002"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def _has_column(conn: sa.engine.Connection, table: str, column: str) -> bool:
    row = conn.execute(
        sa.text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_schema = 'agora' AND table_name = :t AND column_name = :c"
        ),
        {"t": table, "c": column},
    ).first()
    return row is not None


def _constraint_text(conn: sa.engine.Connection, constraint: str) -> str | None:
    row = conn.execute(
        sa.text(
            "SELECT pg_get_constraintdef(c.oid) FROM pg_constraint c "
            "JOIN pg_class r ON r.oid = c.conrelid "
            "WHERE r.relname = :r AND c.conname = :c"
        ),
        {"r": "ballots", "c": constraint},
    ).first()
    return row[0] if row is not None else None


def upgrade() -> None:
    conn = op.get_bind()
    if not _has_column(conn, "sdx_stances", "ballot_id"):
        conn.execute(
            sa.text(
                "ALTER TABLE agora.sdx_stances ADD COLUMN ballot_id UUID "
                "REFERENCES agora.ballots(id) ON DELETE CASCADE"
            )
        )
    conn.execute(
        sa.text(
            "CREATE INDEX IF NOT EXISTS ix_sdx_stances_ballot "
            "ON agora.sdx_stances (ballot_id)"
        )
    )
    # Lineage-guard outcome (ADR-SDX-003).
    cur = _constraint_text(conn, "ck_ballot_outcome")
    if cur is None or "no_decision_lineage" not in cur:
        conn.execute(sa.text("ALTER TABLE agora.ballots DROP CONSTRAINT ck_ballot_outcome"))
        conn.execute(
            sa.text(
                "ALTER TABLE agora.ballots ADD CONSTRAINT ck_ballot_outcome "
                "CHECK (outcome IN ('recommended', 'rejected', 'expired', "
                "'no_decision_lineage'))"
            )
        )
    # The guard-closed proposal terminal state (ADR-SDX-003 §4).
    cur = _constraint_text(conn, "ck_proposal_state")
    if cur is None or "no_decision_lineage" not in cur:
        conn.execute(sa.text("ALTER TABLE agora.proposals DROP CONSTRAINT ck_proposal_state"))
        conn.execute(
            sa.text(
                "ALTER TABLE agora.proposals ADD CONSTRAINT ck_proposal_state "
                "CHECK (lifecycle_state IN ('draft', 'discussion', 'ballot_open', "
                "'recommended', 'rejected', 'expired', 'withdrawn', "
                "'no_decision_lineage'))"
            )
        )


def downgrade() -> None:
    # Dev schema is disposable; a populated SDX schema is NOT downgraded in
    # place (spec §18). Drop the new objects, guarded.
    conn = op.get_bind()
    for idx in ("ix_sdx_stances_ballot",):
        if conn.execute(sa.text("SELECT 1 FROM pg_indexes WHERE indexname = :i"), {"i": idx}).first():
            conn.execute(sa.text(f"DROP INDEX agora.{idx}"))
    if _has_column(conn, "sdx_stances", "ballot_id"):
        conn.execute(sa.text("ALTER TABLE agora.sdx_stances DROP COLUMN ballot_id"))
    # Restore the SRC-1.0 constraints (guarded: only when the SDX values are
    # not present in the data — a populated SDX dev DB is disposable).
    cur = _constraint_text(conn, "ck_ballot_outcome")
    if cur is not None and "no_decision_lineage" in cur:
        conn.execute(sa.text("ALTER TABLE agora.ballots DROP CONSTRAINT ck_ballot_outcome"))
        conn.execute(
            sa.text(
                "ALTER TABLE agora.ballots ADD CONSTRAINT ck_ballot_outcome "
                "CHECK (outcome IN ('recommended', 'rejected', 'expired'))"
            )
        )
    cur = _constraint_text(conn, "ck_proposal_state")
    if cur is not None and "no_decision_lineage" in cur:
        conn.execute(sa.text("ALTER TABLE agora.proposals DROP CONSTRAINT ck_proposal_state"))
        conn.execute(
            sa.text(
                "ALTER TABLE agora.proposals ADD CONSTRAINT ck_proposal_state "
                "CHECK (lifecycle_state IN ('draft', 'discussion', 'ballot_open', "
                "'recommended', 'rejected', 'expired', 'withdrawn'))"
            )
        )
