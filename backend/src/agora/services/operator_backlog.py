"""Native operator backlog diagnostics: the pre-burn drain pre-check that
used to be ad-hoc SQL against the packaged postgres.

``GET /api/operator/backlog`` answers, read-only: what is queued, running,
or nonterminal right now — the exact state the manual drain recipe had to
inspect before a live burn (orphaned queued activations pin global slots;
pending/claimed wake_items keep the scheduler busy; a nonterminal run
blocks a second run per room). It also reports today's ``global_social``
budget spend, the scope a live soak charges.

``ready_for_burn`` is True only when there is nothing queued/running,
nothing pending/claimed, and no nonterminal run. Budget spend is reported,
not gated on: a spent-but-not-exhausted scope is fine, and resetting one
is a separate, explicitly-confirmed mutation (not this endpoint).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core.budget_scopes import SCOPE_GLOBAL_SOCIAL
from agora.db.models import (
    Activation,
    ActivationState,
    ResourceBudgetScope,
    Run,
    RunState,
    WakeItem,
    WakeState,
)

# Nonterminal run states (mirrors the uq_runs_one_nonterminal_per_room
# partial index predicate).
NONTERMINAL_RUN_STATES = (RunState.active, RunState.awaiting_operator)
# Wake states that keep the scheduler working.
OPEN_WAKE_STATES = (WakeState.pending, WakeState.claimed)


def summarize_backlog(
    *,
    activations_queued: int,
    activations_running: int,
    wake_pending: int,
    wake_claimed: int,
    nonterminal_runs: int,
    nonterminal_run_ids: list[str],
    global_social_today: dict[str, Any] | None,
) -> dict[str, Any]:
    """Pure roll-up of raw counts into the JSON-ready backlog report."""
    ready = (
        activations_queued == 0
        and activations_running == 0
        and wake_pending == 0
        and wake_claimed == 0
        and nonterminal_runs == 0
    )
    return {
        "ready_for_burn": ready,
        "activations": {"queued": activations_queued, "running": activations_running},
        "wake_items": {"pending": wake_pending, "claimed": wake_claimed},
        "runs": {"nonterminal": nonterminal_runs, "nonterminal_ids": nonterminal_run_ids},
        "global_social_today": global_social_today,
    }


async def _count(session: AsyncSession, model: Any, *states: Any) -> int:
    return int(
        (
            await session.execute(select(func.count()).select_from(model).where(model.state.in_(states)))
        ).scalar_one()
    )


async def fetch_backlog(session: AsyncSession) -> dict[str, Any]:
    """Read-only counts backing ``GET /api/operator/backlog``."""
    queued = await _count(session, Activation, ActivationState.queued)
    running = await _count(session, Activation, ActivationState.running)
    pending = await _count(session, WakeItem, WakeState.pending)
    claimed = await _count(session, WakeItem, WakeState.claimed)

    run_rows = (
        (await session.execute(select(Run.id).where(Run.state.in_(NONTERMINAL_RUN_STATES)).limit(20)))
        .scalars()
        .all()
    )
    nonterminal_runs = (
        await session.execute(
            select(func.count()).select_from(Run).where(Run.state.in_(NONTERMINAL_RUN_STATES))
        )
    ).scalar_one()

    today_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    scope = (
        (
            await session.execute(
                select(ResourceBudgetScope).where(
                    ResourceBudgetScope.scope_type == SCOPE_GLOBAL_SOCIAL,
                    ResourceBudgetScope.scope_key == "global",
                    ResourceBudgetScope.window_start >= today_start,
                )
            )
        )
        .scalars()
        .first()
    )
    global_social_today = (
        None
        if scope is None
        else {
            "window_start": scope.window_start.isoformat() if scope.window_start else None,
            "ceilings": scope.ceilings,
            "spent": scope.spent,
            "reserved": scope.reserved,
        }
    )

    return summarize_backlog(
        activations_queued=queued,
        activations_running=running,
        wake_pending=pending,
        wake_claimed=claimed,
        nonterminal_runs=int(nonterminal_runs),
        nonterminal_run_ids=list(run_rows),
        global_social_today=global_social_today,
    )
