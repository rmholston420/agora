"""SDX §7.3 / ADR-SDX-007: current intervention effects state.

The alert/intervention engine decides, per room, which interventions are
active (and with what deterministic targets). The EFFECTS surface is
what the dashboard builder and the wake scheduler actually read:

* ``cooldown``  — one row per bursting agent: its social token-bucket
  refill is halved for the rest of the session (``target_id`` = agent,
  ``expires_at`` = session close). Applied by the scheduler at token
  refill; event ``dynamics.cooldown_applied``.
* ``hub_cap``   — room row: cap the share of attention items from the
  top thread for non-participants (``value`` = cap fraction, default
  0.4 from the policy).
* ``bridge_quota`` — room row: the required out-of-community attention
  items per dashboard (``value`` = quota, default 1 of 5).
* ``cross_family_pairing`` — room row (value ``true``): wake selection
  for replies / proposal reviews prefers a different-family agent.
* ``fair_share`` — room row (value ``true``): wake selection gives a
  fairness bonus to below-median agents.
* ``scout_wake`` — room row (value = the neglected-question digest
  count): the scout is woken with the digest.

``active`` false = the effect was computed but NOT applied (shadow mode
or the off half of an alternating A/B session — spec §9.3, T-SDX-23);
the dashboard/scheduler read it as a no-op. The decision audit trail
lives in ``sdx_intervention_applications`` (T-SDX-45 reproducible); this
table is the CURRENT effect the live construction reads.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "sdx_0008"
down_revision = "sdx_0007"
branch_labels = None
depends_on = None


def _has_table(conn: sa.engine.Connection, table: str) -> bool:
    row = conn.execute(
        sa.text(
            "SELECT 1 FROM information_schema.tables "
            "WHERE table_schema = 'agora' AND table_name = :t"
        ),
        {"t": table},
    ).first()
    return row is not None


def _has_index(conn: sa.engine.Connection, index: str) -> bool:
    return (
        conn.execute(
            sa.text("SELECT 1 FROM pg_indexes WHERE indexname = :i"), {"i": index}
        ).first()
        is not None
    )


def upgrade() -> None:
    conn = op.get_bind()
    if not _has_table(conn, "sdx_dynamics_effects"):
        conn.execute(
            sa.text(
                """
                CREATE TABLE agora.sdx_dynamics_effects (
                    room_id        UUID NOT NULL,
                    effect_kind    VARCHAR(24) NOT NULL,
                    target_id      UUID,
                    target_key     UUID NOT NULL
                            GENERATED ALWAYS AS (COALESCE(target_id,
                            '00000000-0000-0000-0000-000000000000'::uuid)) STORED,
                    value          JSONB NOT NULL DEFAULT '{}',
                    active         BOOLEAN NOT NULL,
                    policy_version INTEGER NOT NULL,
                    alert_id       UUID,
                    session_run_id UUID,
                    expires_at     TIMESTAMPTZ,
                    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
                    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
                    PRIMARY KEY (room_id, effect_kind, target_key),
                    CONSTRAINT ck_sdx_effect_kind CHECK (effect_kind = ANY
                            (ARRAY['cooldown', 'hub_cap', 'bridge_quota',
                                    'cross_family_pairing', 'fair_share',
                                    'scout_wake']::varchar[]))
                )
                """
            )
        )
    if not _has_index(conn, "ix_sdx_effects_kind"):
        conn.execute(
            sa.text(
                "CREATE INDEX ix_sdx_effects_kind ON agora.sdx_dynamics_effects"
                " (effect_kind, active)"
            )
        )
    if not _has_index(conn, "ix_sdx_effects_target"):
        conn.execute(
            sa.text(
                "CREATE INDEX ix_sdx_effects_target ON agora.sdx_dynamics_effects"
                " (target_id) WHERE effect_kind = 'cooldown'"
            )
        )


def downgrade() -> None:
    conn = op.get_bind()
    if _has_index(conn, "ix_sdx_effects_target"):
        conn.execute(sa.text("DROP INDEX agora.ix_sdx_effects_target"))
    if _has_index(conn, "ix_sdx_effects_kind"):
        conn.execute(sa.text("DROP INDEX agora.ix_sdx_effects_kind"))
    if _has_table(conn, "sdx_dynamics_effects"):
        conn.execute(
            sa.text('DROP TABLE agora."sdx_dynamics_effects" CASCADE')
        )
