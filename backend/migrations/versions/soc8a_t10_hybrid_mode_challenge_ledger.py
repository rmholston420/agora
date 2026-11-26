"""SOC-8: hybrid room mode + research authorization challenge ledger

Revision ID: soc8a
Revises: soc7a

SOC 1.0 §11.1 needs the two-step approval challenge as durable state (the
approval UI / API confirmation flow revalidates everything at confirmation
time and the challenge is single-use) — the challenge table did not exist.
§1.4 / ADR-0061 enable the ``hybrid`` room mode at SOC-G4: the mode value was
never actually present in the live ``agora.room_mode`` enum (ADR-0061's
"already in the type (p94of)" note predates the live DB), so this migration
adds it the same transaction-safe way ``open_forum`` was added in p94of.

``research_launches`` also gains the preallocated child IDs (SOC 11.2:
"preallocate stable child IDs in a persisted effect/intent before
retry-sensitive work" — the launch tx and its replay MUST create the same
child room/run IDs, so they are persisted on the launch row at authorization
consumption time, before the room is created).

Every statement is guarded (soc1 convention): the T1.1 initial migration
materializes ALL ORM tables via ``Base.metadata.create_all`` — the disposable
downgrade→upgrade acceptance test therefore reaches this revision with the
new table/columns already present, and the guards make the DDL idempotent.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "soc8a"
down_revision: str = "soc7a"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None

_CHALLENGE_DDL = """
CREATE TABLE research_challenges (
    id                 UUID PRIMARY KEY,
    room_id            UUID NOT NULL REFERENCES rooms (id) ON DELETE CASCADE,
    proposal_id        UUID NOT NULL REFERENCES proposals (id) ON DELETE CASCADE,
    proposal_version   INTEGER NOT NULL,
    draft_payload      JSONB NOT NULL,
    payload_sha256     VARCHAR(64) NOT NULL,
    state              VARCHAR(16) NOT NULL DEFAULT 'pending',
    operator_actor     VARCHAR(128) NOT NULL,
    authorization_id   UUID,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at         TIMESTAMPTZ NOT NULL,
    confirmed_at       TIMESTAMPTZ,
    CONSTRAINT ck_research_challenge_state
        CHECK (state IN ('pending', 'confirmed', 'expired', 'revoked'))
)
"""

# (index name, DDL) — DDL includes the WHERE clause.
_INDEXES: list[tuple[str, str]] = [
    (
        "uq_research_challenges_one_pending_per_proposal_version",
        """
        CREATE UNIQUE INDEX uq_research_challenges_one_pending_per_proposal_version
            ON research_challenges (proposal_id, proposal_version)
            WHERE state = 'pending'
        """,
    ),
    (
        "ix_research_challenges_room_state",
        "CREATE INDEX ix_research_challenges_room_state ON research_challenges (room_id, state)",
    ),
]


def _has_table(conn: sa.engine.Connection, table: str) -> bool:
    row = conn.execute(
        sa.text("SELECT 1 FROM information_schema.tables WHERE table_name = :t"),
        {"t": table},
    ).first()
    return row is not None


def _has_column(conn: sa.engine.Connection, table: str, col: str) -> bool:
    row = conn.execute(
        sa.text("SELECT 1 FROM information_schema.columns WHERE table_name = :t AND column_name = :c"),
        {"t": table, "c": col},
    ).first()
    return row is not None


def _has_index(conn: sa.engine.Connection, idx: str) -> bool:
    row = conn.execute(sa.text("SELECT 1 FROM pg_indexes WHERE indexname = :i"), {"i": idx}).first()
    return row is not None


def _has_constraint(conn: sa.engine.Connection, name: str) -> bool:
    row = conn.execute(sa.text("SELECT 1 FROM pg_constraint WHERE conname = :c"), {"c": name}).first()
    return row is not None


def upgrade() -> None:
    conn = op.get_bind()
    # §1.4 / ADR-0061: the hybrid mode value on the live enum (ADD VALUE is
    # transaction-safe since PG 12; the value is inert until SOC-G4).
    conn.execute(sa.text("ALTER TYPE agora.room_mode ADD VALUE IF NOT EXISTS 'hybrid'"))

    # §11.1: the two-step approval challenge ledger. draft_payload is the
    # server-canonical EXACT launch payload (resolved agent IDs/versions,
    # child mode, roles, ceilings, grants, brief, origin snapshot seq,
    # publication policy, expiry, schema version) + its immutable SHA-256;
    # confirmation re-resolves everything against live rows and only then
    # creates the authorization from this exact draft.
    if not _has_table(conn, "research_challenges"):
        conn.execute(sa.text(_CHALLENGE_DDL))
    # One PENDING challenge per (proposal, version): a revised proposal
    # supersedes the outstanding challenge (SOC 11.1 — confirmations always
    # target the exact resolved draft; the authorization's proposal_version
    # pins the same value).
    for idx, ddl in _INDEXES:
        if _has_index(conn, idx):
            continue
        conn.execute(sa.text(ddl))
    # SOC 11.2: preallocated stable child IDs — persisted on the launch row
    # at authorization consumption, BEFORE the retry-sensitive child-creation
    # work, so a replay creates the SAME child room/run IDs (no orphaned,
    # unlinked room on retry).
    for col in ("child_room_id_preallocated", "child_run_id_preallocated"):
        if _has_column(conn, "research_launches", col):
            continue
        conn.execute(sa.text(f"ALTER TABLE research_launches ADD COLUMN {col} UUID"))
    # Cycle side: research_challenges.authorization_id -> research_authorizations.
    if not _has_constraint(conn, "fk_research_challenge_authorization"):
        conn.execute(
            sa.text(
                "ALTER TABLE research_challenges ADD CONSTRAINT fk_research_challenge_authorization "
                "FOREIGN KEY (authorization_id) REFERENCES research_authorizations (id) ON DELETE SET NULL"
            )
        )


def downgrade() -> None:
    # Disposable dev schema (the initial migration's downgrade drop_all
    # CASCADEs everything); in-place downgrade is not supported, matching the
    # soc7a convention — but guarded so a partially-downgraded disposable DB
    # (the acceptance test walks to base) never hard-fails.
    conn = op.get_bind()
    if _has_constraint(conn, "fk_research_challenge_authorization"):
        conn.execute(
            sa.text("ALTER TABLE research_challenges DROP CONSTRAINT fk_research_challenge_authorization")
        )
    for col in ("child_run_id_preallocated", "child_room_id_preallocated"):
        if _has_table(conn, "research_launches") and _has_column(conn, "research_launches", col):
            conn.execute(sa.text(f"ALTER TABLE research_launches DROP COLUMN {col}"))
    for idx, _ddl in reversed(_INDEXES):
        if _has_index(conn, idx):
            conn.execute(sa.text(f"DROP INDEX {idx}"))
    if _has_table(conn, "research_challenges"):
        conn.execute(sa.text("DROP TABLE research_challenges"))
    # NOTE: dropping the 'hybrid' enum value is not possible in PostgreSQL;
    # the value is inert on a disposable downgraded DB.
