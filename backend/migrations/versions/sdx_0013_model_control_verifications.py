"""ADR-0079 (behavioral-diversity spec v2 §30): sampling-control verification
records — the evidence-write surface that opens the ADR-0078 fail-closed gate.

ADR-0078 made a profile's ``required_verified_controls`` block dispatch
(``sampling_control_unverified``) until every required control is classified
``verified`` — but shipped no way to RECORD verification evidence, so the
gate's default (empty verified-set) was a permanent block with no open path.
This migration adds the durable home for that evidence:

* ``model_control_verifications`` — one row per (profile_version, control,
  run): the behavioral A/B verdict (``verified`` / ``not_verified``), the
  reason, the full A/B evidence payload (JSONB — exactly the shape
  ``ops/capability/verify_sampling_controls.py`` emits), and the lane/model
  the evidence was measured on.

Design decisions (ADR-0079):

* **``verified`` is the only verdict that opens the gate.** A
  ``not_verified`` record is stored (audit trail of what does NOT work) but
  never contributes to the verified-set.
* **Lane/model transfer rule**: a record opens a control for a profile
  version only if the record's ``lane`` matches the version's ``endpoint``
  and ``model`` matches its ``model_id`` (case-insensitive, trailing-slash
  normalized). Effect is a property of the served endpoint + model, not of
  the field name — evidence measured elsewhere never transfers.
* **Fingerprint drift re-verification for free**: ``ModelProfileVersion``
  rows are immutable — a profile patch mints a NEW version row (new
  fingerprint). A new version has no verification records, so the gate
  blocks it until re-measured. No TTL, no explicit invalidation.
* **Fail-closed everywhere**: no records -> the verified-set is empty -> a
  required control blocks (the ADR-0078 CFG-005 default is preserved).

Idempotent (sdx_0010/0011/0012 convention): the CREATE TABLE is guarded by
an ``information_schema`` check; the downgrade drops the table (dev schema
is disposable — the records ARE the feature).

Revision ID: sdx_0013
Revises: sdx_0012
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "sdx_0013"
down_revision: str = "sdx_0012"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def _has_table(conn: sa.engine.Connection, table: str) -> bool:
    return (
        conn.execute(
            sa.text(
                "SELECT 1 FROM information_schema.tables"
                " WHERE table_schema = 'agora' AND table_name = :t"
            ),
            {"t": table},
        ).scalar()
        is not None
    )


def upgrade() -> None:
    conn = op.get_bind()
    if _has_table(conn, "model_control_verifications"):
        return
    conn.execute(
        sa.text(
            """
            CREATE TABLE agora.model_control_verifications (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                profile_version_id UUID NOT NULL
                    REFERENCES agora.model_profile_versions (id) ON DELETE CASCADE,
                control VARCHAR(128) NOT NULL,
                verdict VARCHAR(16) NOT NULL,
                reason TEXT NOT NULL,
                evidence JSONB NOT NULL DEFAULT '{}'::jsonb,
                lane VARCHAR(512) NOT NULL,
                model VARCHAR(255) NOT NULL,
                run_utc VARCHAR(32) NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                CONSTRAINT ck_mcv_verdict
                    CHECK (verdict IN ('verified', 'not_verified'))
            )
            """
        )
    )
    conn.execute(
        sa.text(
            "CREATE INDEX ix_mcv_profile_control"
            " ON agora.model_control_verifications (profile_version_id, control)"
        )
    )


def downgrade() -> None:
    conn = op.get_bind()
    if not _has_table(conn, "model_control_verifications"):
        return
    conn.execute(sa.text("DROP INDEX IF EXISTS agora.ix_mcv_profile_control"))
    conn.execute(sa.text("DROP TABLE IF EXISTS agora.model_control_verifications"))
