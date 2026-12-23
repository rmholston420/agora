"""Native operator drain: the mutating counterpart of the backlog check.

``POST /api/operator/drain`` performs the pre-burn drain the operator used
to do by ad-hoc SQL (``UPDATE activations SET state='failed'`` for orphaned
queued rows, ``wake_items`` pending/claimed -> consumed, and optionally a
today's ``global_social`` budget reset). Fail-closed by construction:

* ``dry_run`` defaults to True — report what would change, write nothing.
* Mutation requires ``dry_run=False`` AND ``confirm=True`` (router rejects
  otherwise with 400).
* Refuses (409) while any activation is RUNNING — never drain a live run.
* Refuses when any targeted count exceeds ``max_rows`` (default 1000) —
  a bulk update that large is a bug, not a drain.

Budget reset is opt-in (default False): it forgives a day of soak spend,
so it is never implied by a drain. Queued activations are marked ``failed``
(not ``cancelled``): that is the state the orphan reconciler and the
wedge-class recipe use, and the only terminal state the enum guarantees
for rows that never started.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core.budget_scopes import SCOPE_GLOBAL_SOCIAL
from agora.db.models import (
    Activation,
    ActivationState,
    ResourceBudgetScope,
    WakeItem,
    WakeState,
)

DEFAULT_MAX_ROWS = 1000


@dataclass(frozen=True)
class DrainOptions:
    dry_run: bool = True
    fail_queued_activations: bool = True
    consume_open_wakes: bool = True
    reset_today_budgets: bool = False
    max_rows: int = DEFAULT_MAX_ROWS


def plan_drain(
    *,
    running_activations: int,
    queued_activations: int,
    wake_pending: int,
    wake_claimed: int,
    today_scope_exists: bool,
    opts: DrainOptions,
) -> dict[str, Any]:
    """Pure decision: what a drain would do, and whether it may run."""
    actions: dict[str, Any] = {
        "fail_queued_activations": {
            "enabled": opts.fail_queued_activations,
            "count": queued_activations,
            "applied": False,
        },
        "consume_open_wakes": {
            "enabled": opts.consume_open_wakes,
            "count": wake_pending + wake_claimed,
            "applied": False,
        },
        "reset_today_budgets": {
            "enabled": opts.reset_today_budgets,
            "count": 1 if today_scope_exists else 0,
            "applied": False,
        },
    }
    refusals: list[str] = []
    if running_activations > 0:
        refusals.append(f"{running_activations} activation(s) are running — refusing to drain a live run")
    for name, action in actions.items():
        if action["enabled"] and action["count"] > opts.max_rows:
            refusals.append(f"{name}: {action['count']} rows exceeds max_rows={opts.max_rows}")
    return {
        "dry_run": opts.dry_run,
        "applied": False,
        "refusals": refusals,
        "actions": actions,
    }


async def _count_where(session: AsyncSession, model: Any, **conditions: Any) -> int:
    return int(
        (await session.execute(select(func.count()).select_from(model).filter_by(**conditions))).scalar_one()
    )


async def drain(session: AsyncSession, *, opts: DrainOptions) -> dict[str, Any]:
    """Plan + (unless dry_run) execute a drain in one transaction."""
    queued = await _count_where(session, Activation, state=ActivationState.queued)
    running = await _count_where(session, Activation, state=ActivationState.running)
    pending = await _count_where(session, WakeItem, state=WakeState.pending)
    claimed = await _count_where(session, WakeItem, state=WakeState.claimed)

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

    plan = plan_drain(
        running_activations=running,
        queued_activations=queued,
        wake_pending=pending,
        wake_claimed=claimed,
        today_scope_exists=scope is not None,
        opts=opts,
    )
    if opts.dry_run or plan["refusals"]:
        return plan

    if opts.fail_queued_activations and queued:
        await session.execute(
            update(Activation)
            .where(Activation.state == ActivationState.queued)
            .values(state=ActivationState.failed)
        )
        plan["actions"]["fail_queued_activations"]["applied"] = True
    if opts.consume_open_wakes and (pending + claimed):
        await session.execute(
            update(WakeItem)
            .where(WakeItem.state.in_((WakeState.pending, WakeState.claimed)))
            .values(state=WakeState.consumed)
        )
        plan["actions"]["consume_open_wakes"]["applied"] = True
    if opts.reset_today_budgets and scope is not None:
        scope.spent = {}
        scope.reserved = {}
        session.add(scope)
        plan["actions"]["reset_today_budgets"]["applied"] = True
    plan["applied"] = True
    return plan


__all__ = ["DEFAULT_MAX_ROWS", "DrainOptions", "drain", "plan_drain"]
