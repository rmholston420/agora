"""ADR-0078 (behavioral-diversity spec v2 §7/§8/§16/§30): the inference-profile
sampling lattice + per-attempt effective-settings recording.

Additive, all-NULLABLE columns — the migration adds schema without touching
any existing row's data or any existing profile's behavior:

* ``model_profile_versions`` — the §7 sampling lattice:
  ``top_k``, ``min_p``, ``repeat_penalty``, ``presence_penalty``,
  ``frequency_penalty``, ``seed`` (native samplers, each NULL = "not set"),
  ``chat_template_kwargs`` (JSONB: Jinja template switches, e.g.
  ``enable_thinking``/``reasoning_effort``/``preserve_thinking``) and
  ``required_verified_controls`` (JSONB list: the fail-closed gate — controls
  this profile version REQUIRES to be behaviorally verified before dispatch).
* ``model_calls`` — ``effective_settings`` (JSONB): the EXACT outbound request
  settings sent to the wire for each attempt (spec CFG-001: "recorded
  effective == outbound request"). The REQUESTED settings already live on
  ``context_bundles.request_settings``; this is the post-mode-envelope value.

Why all-nullable (ADR-0078): a NULL lattice column is "not set" —
``model_settings_for`` omits it from the outbound payload, so every existing
profile (all lattice NULL) keeps a byte-identical wire request AND a
byte-identical fingerprint (the fingerprint skips None), keeping its §21.5
capability report and dispatch gate valid. Nothing is asserted on the wire
that was not requested (spec §3.9).

Idempotent (sdx_0010/0011 convention): every column is guarded by a
``_has_column`` check, so re-running on a schema that already has the columns
is a no-op. The dev schema is disposable (spec §18 — rollback is the feature
flag, not a downgrade); the downgrade drops the nullable columns.

Revision ID: sdx_0012
Revises: sdx_0011
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "sdx_0012"
down_revision: str = "sdx_0011"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None

# (table, column, DDL type) — the additive lattice + effective-settings columns.
_PROFILE_VERSION_COLS: list[tuple[str, str]] = [
    ("top_k", "INTEGER"),
    ("min_p", "DOUBLE PRECISION"),
    ("repeat_penalty", "DOUBLE PRECISION"),
    ("presence_penalty", "DOUBLE PRECISION"),
    ("frequency_penalty", "DOUBLE PRECISION"),
    ("seed", "INTEGER"),
    ("chat_template_kwargs", "JSONB"),
    ("required_verified_controls", "JSONB"),
]
_MODEL_CALL_COLS: list[tuple[str, str]] = [
    ("effective_settings", "JSONB"),
]


def _has_column(conn: sa.engine.Connection, table: str, column: str) -> bool:
    return (
        conn.execute(
            sa.text(
                "SELECT 1 FROM information_schema.columns"
                " WHERE table_schema = 'agora' AND table_name = :t"
                " AND column_name = :c"
            ),
            {"t": table, "c": column},
        ).scalar()
        is not None
    )


def upgrade() -> None:
    conn = op.get_bind()
    for column, ddl_type in _PROFILE_VERSION_COLS:
        if _has_column(conn, "model_profile_versions", column):
            continue
        conn.execute(sa.text(f"ALTER TABLE agora.model_profile_versions ADD COLUMN {column} {ddl_type}"))
    for column, ddl_type in _MODEL_CALL_COLS:
        if _has_column(conn, "model_calls", column):
            continue
        conn.execute(sa.text(f"ALTER TABLE agora.model_calls ADD COLUMN {column} {ddl_type}"))


def downgrade() -> None:
    # Dev schema is disposable; a populated schema rolls back by dropping the
    # nullable lattice columns (their values are the feature being rolled
    # back — no existing-row data is lost).
    conn = op.get_bind()
    for column, _ddl_type in reversed(_MODEL_CALL_COLS):
        conn.execute(sa.text(f"ALTER TABLE agora.model_calls DROP COLUMN IF EXISTS {column}"))
    for column, _ddl_type in reversed(_PROFILE_VERSION_COLS):
        conn.execute(sa.text(f"ALTER TABLE agora.model_profile_versions DROP COLUMN IF EXISTS {column}"))
