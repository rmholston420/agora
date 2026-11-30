"""SDX Phase S3 (ADR-SDX-007): intervention application log.

Spec §10.1 ``sdx_intervention_applications`` — IMMUTABLE per-decision log:
each time the intervention engine evaluates an open alert against the room's
current approved policy, one row records the decision.

* ``applied`` is ``true`` when the intervention took effect and
  ``false`` (``would_apply``) in shadow mode — or on the "off" half of an
  alternating A/B session (spec §9.3 / ADR-SDX-007: interventions are
  computed and logged either way; the A/B harness compares applied vs
  would_apply sessions).
* ``targets`` carries the deterministic target set (agent ids, thread ids,
  the waking agent, ...) so the decision is replayable without the room's
  live state.
* ``session_id`` is the forum session the decision belongs to (the
  alternating mode alternates by forum session, spec §9.3).

No UPDATE/DELETE path: a wrong decision is corrected by a NEW policy
version, not by editing the log.

Additive; guarded (soc1/sdx_0001 convention).

Revision ID: sdx_0007
Revises: sdx_0006
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "sdx_0007"
down_revision: str = "sdx_0006"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None

_CREATE_TABLE = """
CREATE TABLE agora.sdx_intervention_applications (
    id             UUID NOT NULL,
    room_id        UUID NOT NULL,
    policy_version INTEGER NOT NULL,
    alert_id       UUID,
    intervention_key VARCHAR(48) NOT NULL,
    applied        BOOLEAN NOT NULL,
    targets        JSONB NOT NULL DEFAULT '{}',
    session_id     UUID,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (id),
    CONSTRAINT ck_sdx_intervention_key CHECK (intervention_key ~
            '^[a-z0-9_]+$'),
    CONSTRAINT uq_sdx_intervention_decision UNIQUE (room_id, policy_version,
            alert_id, intervention_key, session_id)
)
"""

_CREATE_INDEX = """
CREATE INDEX ix_sdx_interv_applications_room
ON agora.sdx_intervention_applications (room_id, created_at)
"""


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
    if not _has_table(conn, "sdx_intervention_applications"):
        conn.execute(sa.text(_CREATE_TABLE))
    if not conn.execute(
        sa.text("SELECT 1 FROM pg_indexes WHERE indexname = :i"),
        {"i": "ix_sdx_interv_applications_room"},
    ).first():
        conn.execute(sa.text(_CREATE_INDEX))


def downgrade() -> None:
    # Dev schema is disposable (spec §18 — rollback is the feature flag,
    # not a downgrade). Drop the new objects, guarded.
    conn = op.get_bind()
    if conn.execute(
        sa.text("SELECT 1 FROM pg_indexes WHERE indexname = :i"),
        {"i": "ix_sdx_interv_applications_room"},
    ).first():
        conn.execute(sa.text("DROP INDEX agora.ix_sdx_interv_applications_room"))
    if _has_table(conn, "sdx_intervention_applications"):
        conn.execute(sa.text('DROP TABLE agora."sdx_intervention_applications" CASCADE'))
