"""T8.2: seed the system_state singleton row (§6.2)

The ``system_state`` singleton (fixed id ``00000000-0000-7000-8000-000000000000``)
is the §7.3 lock-order anchor and the worker's startup-hold gate
(``reconcile_on_startup`` reads it with ``scalar_one``). The table is created
by the T1.1 ``create_all`` migration, but NO migration ever seeded the row:
the dev database's row came from an early manual bootstrap, so a
cleanly-migrated database (packaged deployment, scratch restore target)
has the table EMPTY and the worker crash-loops at startup with
``NoResultFound``.

Seed the row idempotently (INSERT ... ON CONFLICT DO NOTHING) so every
migration-driven database has the singleton; the dev database's existing
row is left untouched (its current ``scheduling_hold``/``kill_generation``
state is preserved).

Revision ID: k1f5a6b7c8d9
Revises: j8e5f7a9c1d3
Create Date: 2026-11-22
"""

from collections.abc import Sequence

from alembic import op

revision: str = "k1f5a6b7c8d9"
down_revision: str | Sequence[str] | None = "j8e5f7a9c1d3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SYSTEM_STATE_ID = "00000000-0000-7000-8000-000000000000"


def upgrade() -> None:
    op.execute(
        "INSERT INTO agora.system_state (id, scheduling_hold, kill_generation, thermal_hold, config_version)"
        f" VALUES ('{_SYSTEM_STATE_ID}', false, 0, false, 1)"
        " ON CONFLICT (id) DO NOTHING"
    )


def downgrade() -> None:
    """Documented no-op: the row may hold operator-set state (scheduling_hold,
    kill_generation) that outlives this revision, and the singleton is
    required by the §7.3 lock order on every prior revision. The dev schema
    is disposable (drop and recreate via the initial create_all migration)."""
