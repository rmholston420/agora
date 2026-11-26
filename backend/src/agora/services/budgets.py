"""T6.3 — budget reserve/settle accounting (spec §11.5/§11.6).

Session-scoped: the caller holds the room lock (canonical order) in an open
session and passes the locked ``Room``/``Run`` in. The ledger writes ledger
rows and recomputes the run's projections on that same session but does NOT
commit — the caller commits (or rolls back) the surrounding transaction. This
matches the :class:`~agora.services.mutations.MutationService` pattern and
avoids the deadlock of a second session re-locking a room the caller already
holds (the DBOS model step holds the room lock across its whole gateway
dispatch).

The ``budget_reservations`` table is the SOURCE OF TRUTH; ``runs.spent`` /
``runs.reserved`` / ``runs.uncertain`` are PROJECTIONS recomputed from it
(every recompute overwrites the whole map, so they can never drift from the
ledger). T-BUD-1: concurrent reservations serialize on the room lock and each
re-checks availability against the projections that include every in-flight
reservation, so they cannot overspend.

Reservations are unique per logical operation (the table constraint is
authoritative): re-reserving a key is a no-op and cannot release twice.
Settlement maps a reservation to (actual, uncertain) per
:func:`agora.core.budgets.settle_quantity` — missing/interrupted usage is
charged the reserved amount and flagged uncertain (§11.5 "missing or
interrupted usage is explicitly uncertain and conservatively charged").

The writes are accounting-only (the narrow recorder pattern, P3): no domain
effect, no controller. ``budget.*`` events ride the room sequence so the UI
renders reserved/spent/uncertain amounts (§17.2).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core.budget_scopes import (
    SCOPE_TOKENS,
    BudgetScopeRef,
    ScopeCeiling,
    canonical_scope_key,
    fits_ceilings,
    order_scopes,
    scope_ceilings,
    session_scope_refs,
)
from agora.core.budgets import (
    TOKEN_DIM,
    dims_crossing_warn,
    effective_budget,
    overspends,
    settle_quantity,
    usage_tokens,
)
from agora.db.models import (
    Activation,
    ActivationState,
    BudgetReservation,
    BudgetReservationState,
    Event,
    ReservationAllocation,
    ResourceBudgetScope,
    Room,
    Run,
)
from agora.protocol.transitions import SYNTHESIS

#: Reservation resource kinds (namespace prefix + event "operation").
RES_MODEL = "model"
RES_TOOL = "tool"
RES_ACTIVATION = "activation"


def _reservation_key(kind: str, logical_key: str) -> str:
    """Namespaced reservation key: model and tool logical keys share the
    ``act:<id>:d<n>`` prefix space, so the ledger key is namespace-prefixed
    (``budget:model:<...>``) — unique per logical operation, never colliding."""
    return f"budget:{kind}:{logical_key}"


def model_reservation_key(activation_id: str, decision_number: int, repair_number: int = 0) -> str:
    """Ledger reservation key for one model decision/repair (recovery-dedup)."""
    suffix = f":r{repair_number}" if repair_number else ""
    return _reservation_key(RES_MODEL, f"act:{activation_id}:d{decision_number}{suffix}")


def tool_reservation_key(activation_id: str, decision_number: int) -> str:
    """Ledger reservation key for one decision's tool call."""
    return _reservation_key(RES_TOOL, f"act:{activation_id}:d{decision_number}:tool")


def activation_reservation_key(activation_id: str) -> str:
    """Ledger reservation key for one activation (created at scheduling)."""
    return _reservation_key(RES_ACTIVATION, f"act:{activation_id}")


@dataclass
class ReserveDecision:
    """Outcome of one reservation attempt (assertable in tests)."""

    reserved: bool
    #: The dimension that would have overspent (``None`` when reserved).
    denied_resource: str | None = None
    #: Dimensions that crossed the 80% warning because of this reservation.
    warned: list[str] = field(default_factory=list)


class BudgetLedger:
    """Reserve/settle accounting over the ``budget_reservations`` ledger
    (spec §11.5). Every method operates on the caller's open session and does
    not commit — the caller owns the transaction (and the room lock)."""

    # --- projections -------------------------------------------------------

    async def recompute(self, session: AsyncSession, run: Run) -> None:
        """Overwrite ``run.spent`` / ``run.reserved`` / ``run.uncertain``.

        Source per dimension: ``max_tokens`` (model) and ``max_tool_calls``
        (tools) come from the ``budget_reservations`` ledger (tokens have a
        reserve->settle lifecycle; tool_calls are recorded as settled rows by
        the tool executor); ``max_activations`` comes from the live
        activation counts (the scheduler's authoritative enforcement) so the
        UI's reserved/spent surface is real for every numeric dimension. The
        maps are recomputed whole, so they can never drift from the ledger.
        """
        await session.flush()  # make this transaction's reservation rows readable
        rows = (
            await session.execute(
                select(
                    BudgetReservation.state,
                    BudgetReservation.quantities,
                    BudgetReservation.actual,
                    BudgetReservation.uncertain,
                ).where(BudgetReservation.run_id == run.id)
            )
        ).all()
        spent: dict[str, float] = {}
        reserved: dict[str, float] = {}
        uncertain: dict[str, float] = {}
        for state, quantities, actual, is_uncertain in rows:
            if state is BudgetReservationState.reserved:
                for k, v in (quantities or {}).items():
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        reserved[k] = reserved.get(k, 0.0) + float(v)
            else:  # settled
                for k, v in (actual or {}).items():
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        spent[k] = spent.get(k, 0.0) + float(v)
                if is_uncertain:
                    for k in actual or {}:
                        uncertain[k] = uncertain.get(k, 0.0) + float((actual or {}).get(k, 0.0))
        # max_activations: authoritative live counts (created = spent, queued
        # = reserved-in-flight). Overwrites any ledger contribution for the
        # dimension so it stays consistent with the scheduler's enforcement.
        total_activations = (
            await session.execute(
                select(func.count()).select_from(Activation).where(Activation.run_id == run.id)
            )
        ).scalar_one()
        queued_activations = (
            await session.execute(
                select(func.count())
                .select_from(Activation)
                .where(Activation.run_id == run.id, Activation.state == ActivationState.queued)
            )
        ).scalar_one()
        spent["max_activations"] = float(total_activations)
        reserved["max_activations"] = float(queued_activations)
        # Keep every budgeted dimension present (0 where no row) so the UI
        # sees a full reserved/spent/uncertain surface, not a sparse map.
        for key in effective_budget(run.budget, phase_is_synthesis=run.phase == SYNTHESIS):
            spent.setdefault(key, 0.0)
            reserved.setdefault(key, 0.0)
            uncertain.setdefault(key, 0.0)
        run.spent = spent
        run.reserved = reserved
        run.uncertain = uncertain
        await session.flush()  # make the reservation rows visible to the recompute read

    @staticmethod
    def _emit(session: AsyncSession, room: Room, run: Run, event_type: str, payload: dict[str, Any]) -> None:
        room.last_seq += 1
        session.add(
            Event(
                room_id=room.id,
                room_seq=room.last_seq,
                run_id=run.id,
                actor_type="system",
                actor_id="worker",
                event_type=event_type,
                schema_version=1,
                payload=payload,
            )
        )

    # --- reserve (§11.5: before the operation dispatches) -------------------

    async def reserve(
        self,
        session: AsyncSession,
        *,
        room: Room,
        run: Run,
        reservation_key: str,
        quantities: dict[str, float],
    ) -> ReserveDecision:
        """Reserve ``quantities`` for one logical operation on the caller's
        (room-locked) session, or deny when it would overspend availability
        (locked/current, T-BUD-1). Idempotent per reservation key: a replay
        returns the same decision without a second row. Does not commit."""
        existing = (
            await session.execute(
                select(BudgetReservation.state).where(BudgetReservation.logical_operation == reservation_key)
            )
        ).scalar_one_or_none()
        if existing is not None:
            # Re-reservation is a no-op (§11.5: cannot reserve twice for the
            # same logical operation); report the current availability view.
            return ReserveDecision(reserved=existing is BudgetReservationState.reserved)
        # §11.5: warn is evaluated on the PRE-reservation numbers (was below
        # 80%, the reservation pushes it to >= 80%). Research cannot spend the
        # reserved synthesis fraction; SYNTHESIS may (reserve released).
        synth = run.phase == SYNTHESIS
        pre_spent = dict(run.spent or {})
        pre_reserved = dict(run.reserved or {})
        if overspends(run.budget, pre_spent, pre_reserved, quantities, phase_is_synthesis=synth):
            limits = effective_budget(run.budget, phase_is_synthesis=synth)
            denied = sorted(
                k
                for k in quantities
                if _num(pre_spent, k) + _num(pre_reserved, k) + float(quantities[k])
                > limits.get(k, float("inf"))
            )
            resource = denied[0] if denied else "budget"
            self._emit(session, room, run, "budget.exhausted", {"run_id": run.id, "resource": resource})
            return ReserveDecision(reserved=False, denied_resource=resource)
        session.add(
            BudgetReservation(
                run_id=run.id,
                logical_operation=reservation_key,
                quantities=dict(quantities),
                state=BudgetReservationState.reserved,
                uncertain=False,
            )
        )
        warned = dims_crossing_warn(run.budget, pre_spent, pre_reserved, quantities, phase_is_synthesis=synth)
        await self.recompute(session, run)
        for dim in warned:
            self._emit(
                session, room, run, "budget.warning", {"run_id": run.id, "resource": dim, "used_ratio": 0.8}
            )
        self._emit(
            session,
            room,
            run,
            "budget.reserved",
            {"run_id": run.id, "operation": reservation_key, "quantities": dict(quantities)},
        )
        return ReserveDecision(reserved=True, warned=warned)

    # --- settle (§11.5: with actual usage, or conservatively) --------------

    async def settle(
        self,
        session: AsyncSession,
        *,
        room: Room,
        run: Run,
        reservation_key: str,
        usage: dict[str, Any] | None,
        uncertain: bool = False,
    ) -> dict[str, float]:
        """Settle the reservation for ``reservation_key`` on the caller's
        session. ``usage`` is the provider usage dict for the TOKEN dimension
        (``None``/interrupted -> the reserved amount is charged, flagged
        uncertain). Returns the actual charged quantities. A settle without a
        reservation (the request never dispatched) is a no-op returning ``{}``.
        Does not commit."""
        row = (
            await session.execute(
                select(BudgetReservation).where(BudgetReservation.logical_operation == reservation_key)
            )
        ).scalar_one_or_none()
        if row is None:
            return {}
        if row.state is not BudgetReservationState.reserved:
            # Already settled: a replay must not double-charge.
            return dict(row.actual or {})
        token_usage = None if uncertain else usage_tokens(usage)
        actual: dict[str, float] = {}
        for key, qty in (row.quantities or {}).items():
            if key == TOKEN_DIM:
                # §11.5: settle with actual usage; missing/interrupted usage
                # charges the reserved amount, flagged uncertain.
                charged, _ = settle_quantity(float(qty), token_usage)
                actual[key] = charged
            else:
                # Whole-unit dimensions (tool_calls / activations) settle at
                # the reserved unit; interrupted dispatches still charge the
                # unit conservatively (T-BUD-2: repairs/interruptions are
                # accounted for).
                actual[key] = float(qty)
        row.state = BudgetReservationState.settled
        row.actual = actual
        # Uncertain only if the caller said so, or the TOKEN dimension was
        # charged without a usable usage reading (missing/interrupted).
        if TOKEN_DIM in (row.quantities or {}):
            row.uncertain = uncertain or token_usage is None
        await self.recompute(session, run)
        self._emit(
            session,
            room,
            run,
            "budget.settled",
            {
                "run_id": run.id,
                "operation": reservation_key,
                "actual": actual,
                "uncertain": bool(row.uncertain),
            },
        )
        return actual


@dataclass
class ScopeReserveDecision:
    """Outcome of one scope reservation attempt (assertable in tests)."""

    reserved: bool
    #: The blocked scopes (empty when reserved): canonical key + the resources
    #: that would have crossed their ceiling. A non-empty list means NO scope
    #: row and NO allocation was written (atomic all-ceilings-fail, §9.2).
    denials: list[Any] = field(default_factory=list)
    #: The flat-ledger logical_operation backing the scope reservation
    #: (``None`` when denied).
    reservation_key: str | None = None


class ScopeLedger:
    """SOC 9.1/9.2 hierarchical scope reserve/settle accounting.

    The ``resource_budget_scopes`` rows are the durable source of truth for
    the scope projections (``spent``/``reserved``/``uncertain`` maps, keyed by
    the per-scope resource names) and ``reservation_allocations`` link each
    scope slice of a reservation to its scope + resource (no double release).
    The flat ``budget_reservations`` row stays the SETTLEMENT LEDGER for the
    operation (D3): the scope primitive writes a ``scope:<key>`` namespaced
    row so the two ledgers never collide on ``logical_operation``.

    Lock order (§9.2): scope rows are always locked in SORTED CANONICAL-KEY
    order, so two concurrent social reservations on overlapping scopes can
    never deadlock. The first-use scope insert is an atomic
    ``ON CONFLICT DO NOTHING`` upsert on the unique scope key — the conflict
    target is the row the canonical-order lock sequence owns, so it cannot
    interleave out of order.

    Session-scoped like :class:`BudgetLedger`: the caller holds the room lock
    in an open session and owns the commit.
    """

    @staticmethod
    def _emit(session: AsyncSession, room: Room, run: Run, event_type: str, payload: dict[str, Any]) -> None:
        room.last_seq += 1
        session.add(
            Event(
                room_id=room.id,
                room_seq=room.last_seq,
                run_id=run.id,
                actor_type="system",
                actor_id="worker",
                event_type=event_type,
                schema_version=1,
                payload=payload,
            )
        )

    @staticmethod
    async def _ensure_scope(
        session: AsyncSession, ref: BudgetScopeRef, ceilings: dict[str, Any]
    ) -> ResourceBudgetScope:
        """First-use insert (atomic) then a FOR UPDATE lock in canonical
        order. The upsert stamps the policy ceilings on creation; a row that
        already exists keeps its (policy-frozen) ceilings."""
        # FOR UPDATE read of the canonical row (the §9.2 lock). Windowed
        # scopes match on (type, key, window); NON-windowed scopes (the
        # session) have NULL windows — SQL equality never matches NULL, so
        # the match clause uses IS NOT DISTINCT FROM semantics for those.
        match = [
            ResourceBudgetScope.scope_type == ref.scope_type,
            ResourceBudgetScope.scope_key == ref.scope_key,
        ]
        if ref.window_start is not None:
            match.append(ResourceBudgetScope.window_start == ref.window_start)
        else:
            match.append(ResourceBudgetScope.window_start.is_(None))
        row = (
            (await session.execute(select(ResourceBudgetScope).where(*match).with_for_update()))
            .scalars()
            .first()
        )
        if row is not None:
            return row
        # First use: insert inside a SAVEPOINT (a unique-key conflict with a
        # concurrent first-use rolls back ONLY the savepoint, never the
        # caller's transaction; then we re-lock the winner's row).
        async with session.begin_nested():  # SAVEPOINT: isolates the conflict
            session.add(
                ResourceBudgetScope(
                    id=str(uuid4()),
                    scope_type=ref.scope_type,
                    scope_key=ref.scope_key,
                    window_start=ref.window_start,
                    window_end=ref.window_end,
                    ceilings=dict(ceilings),
                    spent={},
                    reserved={},
                    version=1,
                )
            )
            await session.flush()
        # If the SAVEPOINT was rolled back (unique-key conflict with a
        # concurrent first-use), re-lock the winner's row.
        return (
            (await session.execute(select(ResourceBudgetScope).where(*match).with_for_update()))
            .scalars()
            .one()
        )

    async def reserve(
        self,
        session: AsyncSession,
        *,
        room: Room,
        run: Run,
        reservation_key: str,
        quantities: dict[str, Any],
        scope_refs: list[BudgetScopeRef],
        ceilings: dict[str, dict[str, Any]],
    ) -> ScopeReserveDecision:
        """Reserve ``quantities`` across the canonical ``scope_refs`` (§9.1),
        or deny ATOMICALLY when any ceiling would be crossed (§9.2: a
        reservation that cannot fit ALL ceilings fails and no scope row or
        allocation is written).

        ``quantities`` uses the per-scope resource names (``tokens`` /
        ``activations`` / ``tool_calls`` / ``fetch_bytes``); a resource absent
        from a scope's ceiling map is unbounded on that scope. ``ceilings``
        maps canonical scope key -> ceiling map (from
        :func:`agora.core.budget_scopes.scope_ceilings` on the frozen policy).

        Idempotent per ``reservation_key``: a replay returns the original
        decision without touching a scope row. Does not commit.
        """
        scope_key = f"scope:{reservation_key}"
        existing = (
            await session.execute(
                select(BudgetReservation).where(BudgetReservation.logical_operation == scope_key)
            )
        ).scalar_one_or_none()
        if existing is not None:
            return ScopeReserveDecision(
                reserved=existing.state is BudgetReservationState.reserved,
                reservation_key=scope_key,
            )

        ordered = order_scopes(scope_refs)
        rows: list[ResourceBudgetScope] = []
        for ref in ordered:  # §9.2 canonical lock order (insert + FOR UPDATE)
            rows.append(await self._ensure_scope(session, ref, ceilings.get(canonical_scope_key(ref), {})))

        ce_list = [
            ScopeCeiling(
                ref=ref,
                ceilings=ceilings.get(canonical_scope_key(ref), {}),
                spent=dict(row.spent or {}),
                reserved=dict(row.reserved or {}),
            )
            for ref, row in zip(ordered, rows, strict=True)
        ]
        denials = fits_ceilings(ce_list, quantities)
        if denials:
            # Atomic all-ceilings-fail: nothing was written above (the scope
            # rows only gained their first-use insert, which is harmless and
            # idempotent) and NO reservation/allocation row is created.
            resource = denials[0].resources[0] if denials and denials[0].resources else "scope"
            self._emit(
                session,
                room,
                run,
                "budget.scope_exhausted",
                {"run_id": run.id, "denials": [d.scope_key for d in denials], "resource": resource},
            )
            return ScopeReserveDecision(reserved=False, denials=denials)

        res = BudgetReservation(
            run_id=run.id,
            logical_operation=scope_key,
            quantities=dict(quantities),
            state=BudgetReservationState.reserved,
            uncertain=False,
        )
        session.add(res)
        await session.flush()
        for row, _ref in zip(rows, ordered, strict=True):
            for resource, qty in quantities.items():
                q = float(qty)
                row.reserved = {
                    **dict(row.reserved or {}),
                    resource: _num(row.reserved or {}, resource) + q,
                }
                row.version += 1
                session.add(
                    ReservationAllocation(
                        reservation_id=res.id,
                        scope_id=row.id,
                        resource=resource,
                        reserved=int(q),
                        settled=0,
                        uncertain=0,
                    )
                )
        self._emit(
            session,
            room,
            run,
            "budget.scope_reserved",
            {"run_id": run.id, "operation": reservation_key, "quantities": dict(quantities)},
        )
        return ScopeReserveDecision(reserved=True, reservation_key=scope_key)

    async def settle(
        self,
        session: AsyncSession,
        *,
        room: Room,
        run: Run,
        reservation_key: str,
        usage: dict[str, Any] | None,
        uncertain: bool = False,
    ) -> dict[str, float]:
        """Settle the scope reservation (conservative rules, §9.1): the TOKEN
        dimension charges the actual usage when present, else the reserved
        amount flagged uncertain; whole-unit dimensions settle at the reserved
        unit. Returns the actual charged quantities (``{}`` when there is no
        reservation — the attempt never dispatched). No double release: a
        replayed settle is a no-op. Does not commit."""
        scope_key = f"scope:{reservation_key}"
        row = (
            await session.execute(
                select(BudgetReservation).where(BudgetReservation.logical_operation == scope_key)
            )
        ).scalar_one_or_none()
        if row is None:
            return {}
        if row.state is not BudgetReservationState.reserved:
            return dict(row.actual or {})

        token_usage = None if uncertain else usage_tokens(usage)
        res_allocs = (
            (
                await session.execute(
                    select(ReservationAllocation).where(ReservationAllocation.reservation_id == row.id)
                )
            )
            .scalars()
            .all()
        )
        # §9.2: lock the scope rows in canonical order BEFORE any mutation, so
        # concurrent settlements on overlapping scopes serialize (no deadlock).
        scope_ids = sorted({a.scope_id for a in res_allocs})
        ordered_scopes = {
            scope.id: scope
            for scope in (
                (
                    await session.execute(
                        select(ResourceBudgetScope)
                        .where(ResourceBudgetScope.id.in_(scope_ids))
                        .order_by(
                            ResourceBudgetScope.scope_type,
                            ResourceBudgetScope.scope_key,
                            ResourceBudgetScope.window_start,
                        )
                        .with_for_update()
                    )
                )
                .scalars()
                .all()
            )
        }
        allocs = (
            (
                await session.execute(
                    select(ReservationAllocation)
                    .where(ReservationAllocation.reservation_id == row.id)
                    .order_by(ReservationAllocation.scope_id, ReservationAllocation.resource)
                )
            )
            .scalars()
            .all()
        )
        actual: dict[str, float] = {}
        is_uncertain = False
        for alloc in allocs:
            scope = ordered_scopes[alloc.scope_id]
            reserved_qty = float(alloc.reserved)
            if alloc.resource == SCOPE_TOKENS:
                charged, _uncertain = settle_quantity(reserved_qty, token_usage)
                is_uncertain = is_uncertain or _uncertain or uncertain
            else:
                charged = reserved_qty
            alloc.settled = int(charged)
            alloc.uncertain = int(charged) if is_uncertain else 0
            scope.spent = {
                **dict(scope.spent or {}),
                alloc.resource: _num(scope.spent or {}, alloc.resource) + charged,
            }
            scope.reserved = {
                **dict(scope.reserved or {}),
                alloc.resource: max(0.0, _num(scope.reserved or {}, alloc.resource) - reserved_qty),
            }
            scope.version += 1
            # §9.2: allocations across nested scopes are NOT additive
            # expenditure — do not count the same tokens four times. Every
            # scope charges the same actual for this operation (the token
            # charge is the operation's usage; whole units settle at the
            # reserved quantity), so the per-operation actual is taken ONCE,
            # never summed across the scope allocations.
            actual[alloc.resource] = charged
        row.state = BudgetReservationState.settled
        row.actual = actual
        row.uncertain = bool(is_uncertain or uncertain)
        self._emit(
            session,
            room,
            run,
            "budget.scope_settled",
            {
                "run_id": run.id,
                "operation": reservation_key,
                "actual": actual,
                "uncertain": bool(row.uncertain),
            },
        )
        return actual


def _num(mapping: dict[str, Any] | None, key: str) -> float:
    value = (mapping or {}).get(key)
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0


def mark_paused(run: Run, *, now: datetime | None = None) -> None:
    """§11.6: open the run's pause span — the active wall timer suspends.

    Pure mutation on the locked row (the caller commits). Idempotent: an
    already-open pause span is not re-anchored. In-flight requests are NOT
    forgiven — they still settle on completion (the settle path is separate).
    """
    now = now or datetime.now(UTC)
    if run.paused_at is None:
        run.paused_at = now


def mark_resumed(run: Run, *, now: datetime | None = None) -> None:
    """§11.6: close the run's pause span and accumulate the paused time."""
    now = now or datetime.now(UTC)
    if run.paused_at is None:
        return
    paused_at = run.paused_at
    if paused_at.tzinfo is None:
        paused_at = paused_at.replace(tzinfo=UTC)
    run.paused_seconds_total = float(run.paused_seconds_total or 0.0) + (now - paused_at).total_seconds()
    run.paused_at = None


async def sync_pause_state(
    session: AsyncSession, room: Room, *, paused: bool, now: datetime | None = None
) -> None:
    """Apply pause timing to the room's ACTIVE run on the caller's session.

    Called at every room execution-status transition (running/stepping <->
    paused): the active wall timer runs while the room executes and suspends
    while it is paused (§11.6). Idempotent and no-op for a room with no
    active run. Does not commit — the caller owns the transaction."""
    if room.active_run_id is None:
        return
    run = (await session.execute(select(Run).where(Run.id == room.active_run_id))).scalar_one_or_none()
    if run is None:
        return
    if paused:
        mark_paused(run, now=now)
    else:
        mark_resumed(run, now=now)


def active_wall(run: Run, *, now: datetime | None = None) -> float:
    """Active (pause-excluded) elapsed seconds since ``run.started_at``.

    §11.6: the default wall budget counts ACTIVE execution time; operator
    pause suspends that timer. Paused time = the accumulated spans plus any
    currently-open pause span. ``now`` is injectable for tests."""
    if run.started_at is None:
        return 0.0
    now = now or datetime.now(UTC)
    paused = float(run.paused_seconds_total or 0.0)
    if run.paused_at is not None:
        paused += (now - run.paused_at).total_seconds()
    return max(0.0, (now - run.started_at).total_seconds() - paused)


def hard_deadline_crossed(run: Run, *, now: datetime | None = None) -> bool:
    """§11.6: has the run's HARD deadline (absolute wall clock, pause
    included) been crossed?

    Distinct from :func:`research_exhausted` (which judges the ACTIVE-time
    wall budget): the hard deadline is an operator-absolute cap on the whole
    run. Past it, no further inference may be requested anywhere in the run —
    the phase-exit driver completes the transition chain with reserved
    resources, and the closure may only be labeled partial (§18.3)."""
    deadline = run.hard_deadline
    if deadline is None:
        return False
    now = now or datetime.now(UTC)
    if deadline.tzinfo is None:
        deadline = deadline.replace(tzinfo=UTC)
    return now > deadline


# --- SOC-9 (ADR-0061 D3): the reserve/settle consumers cutover -------------------
#
# The dispatch seams (run_model_step, execute_tool) branch on run.kind: a
# FORUM_SESSION run accounts through the hierarchical ScopeLedger (this
# module's ScopeLedger + core/budget_scopes), a research_protocol run keeps
# the flat BudgetLedger byte-for-byte. These helpers are the single source of
# the per-run-kind routing so the two seams stay in lockstep.


@dataclass(frozen=True)
class ScopeLease:
    """One run's social scope-reserve context (the §9.1 four scopes).

    ``None`` for a research_protocol run (the flat path is untouched).
    Carries everything the dispatch seam needs to call ScopeLedger.reserve:
    the canonical-ordered scope refs + the per-scope ceiling maps (the frozen
    §4.1 policy — never re-derived per callsite).
    """

    run_id: str
    scope_refs: tuple[Any, ...]
    ceilings: dict[str, dict[str, Any]]


def social_scope_lease(
    run: Run,
    *,
    room_id: str,
    agent_id: str | None,
    now: datetime,
    global_key: str = "global",
) -> ScopeLease | None:
    """Route a run's dispatch to the scope ledger, or ``None`` for research.

    ``run.kind == forum_session`` builds the §9.1 four-scope lease (agent
    social omitted for a room-level attempt with no acting agent). A
    ``research_protocol`` run returns ``None`` — its reserve/settle stays on
    the flat BudgetLedger (SOC-9 D1: the research path is byte-identical).

    Ceilings come from the FROZEN session snapshot: the §4.1 policy table
    (global/room/agent per-UTC-day) off ``run.forum_policy_snapshot`` and the
    session budget off ``run.config_snapshot["budget"]``.
    """
    from agora.core import social as _soc

    if run.kind != _soc.RunKind.FORUM_SESSION.value:
        return None
    snap = run.forum_policy_snapshot
    policy = dict(snap["policy"]) if snap and isinstance(snap.get("policy"), dict) else _soc.default_policy()
    config = dict(run.config_snapshot or {})
    session_budget = dict(config.get("budget") or {})
    refs = session_scope_refs(
        room_id=room_id,
        agent_id=agent_id,
        session_run_id=run.id,
        now=now,
        global_key=global_key,
    )
    ceilings = {
        canonical_scope_key(ref): scope_ceilings(ref.scope_type, policy=policy, session_budget=session_budget)
        for ref in refs
    }
    return ScopeLease(run_id=run.id, scope_refs=tuple(refs), ceilings=ceilings)


def tool_call_scope_refs(lease: ScopeLease) -> list[Any]:
    """The scopes a forum TOOL CALL charges: agent-social + session only.

    A tool call is the agent's own action, so it does not consume the
    room/global SOCIAL token allowances (those are model-inference scopes).
    The tool_calls dimension lives on the agent_social + session ceilings,
    which is where the cap (default 0 = tools disabled) is enforced."""
    from agora.core.budget_scopes import SCOPE_AGENT_SOCIAL, SCOPE_SESSION

    return [ref for ref in lease.scope_refs if ref.scope_type in (SCOPE_AGENT_SOCIAL, SCOPE_SESSION)]


def scope_report(row: Any, *, uncertain: float = 0.0) -> dict[str, dict[str, float]]:
    """The non-additive §9.2 report for ONE scope row (D4).

    The caller passes the scope row that IS the report's scope — the
    ``room_social`` row for a room report, the ``session`` row for a run
    report. Each operation's charge lands exactly ONCE on that row (the
    hierarchical ledger mirrors the same actual onto the nested scopes, but
    any single row's ``spent``/``reserved`` maps are already the true
    operation-summed projection for that scope), so the report reads the row's
    maps directly — it never sums the nested scopes that share the operation
    (summing would count the same tokens N×, N = scopes crossed; the SOC-6
    invariant "the same tokens are not counted four times").

    ``uncertain`` is the sum of this scope's uncertain operations (pass
    :func:`scope_uncertain_total` over the scope's ``scope:<key>``
    reservations); ``ResourceBudgetScope`` carries no per-row uncertain column
    (uncertainty is per-operation on the reservation), so it is derived and
    folded in here.
    """
    out: dict[str, dict[str, float]] = {}
    for mapping_name in ("spent", "reserved"):
        mapping = getattr(row, mapping_name) or {}
        for resource, value in mapping.items():
            entry = out.setdefault(resource, {"spent": 0.0, "reserved": 0.0, "uncertain": 0.0})
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                continue  # register the resource, skip a malformed value
            entry[mapping_name] = float(value)
    if uncertain:
        for entry in out.values():
            entry["uncertain"] = float(uncertain)
    return out


def scope_uncertain_total(reservations: list[Any]) -> float:
    """Sum of the DISTINCT uncertain operations across a run's scope
    reservations (each ``scope:<key>`` row carries its own uncertain flag
    exactly once — the per-allocation duplication lives in
    ``reservation_allocations.uncertain``, so the flat row is the
    operation-level authority)."""
    total = 0.0
    for res in reservations:
        if getattr(res, "uncertain", False):
            total += _num(getattr(res, "actual", None) or {}, SCOPE_TOKENS)
    return total


def research_exhausted(run: Run, *, now: datetime | None = None) -> str | None:
    """§11.6: which research budget is exhausted on ``run`` right now
    (``"tokens"`` / ``"wall"`` / ``"deadline"``), or ``None``.

    Pure (no DB): the phase-exit driver calls this while holding the run
    (its session already has the room locked). The caller decides the
    response: at research exhaustion enter SYNTHESIS (``research_exhaustion``)
    with the reserved synthesis allowance; at a hard cap that forbids another
    request, render the deterministic partial artifact — never exceed the cap
    for prose."""
    now = now or datetime.now(UTC)
    # Research exhaustion is judged against the RESEARCH token allowance
    # (max_tokens minus the reserved synthesis fraction) — the reserve is not
    # research's to spend (§11.5). The run is still in a research phase here.
    limits = effective_budget(run.budget, phase_is_synthesis=run.phase == SYNTHESIS)
    spent = dict(run.spent or {})
    reserved = dict(run.reserved or {})
    token_used = _num(spent, TOKEN_DIM) + _num(reserved, TOKEN_DIM)
    if limits.get(TOKEN_DIM) is not None and token_used >= limits[TOKEN_DIM]:
        return "tokens"
    if limits.get("max_wall_seconds") is not None and active_wall(run, now=now) >= limits["max_wall_seconds"]:
        return "wall"
    deadline = run.research_deadline
    if deadline is not None:
        if deadline.tzinfo is None:
            deadline = deadline.replace(tzinfo=UTC)
        if now > deadline:
            return "deadline"
    return None


__all__ = [
    "BudgetLedger",
    "ReserveDecision",
    "ScopeLedger",
    "ScopeReserveDecision",
    "RES_MODEL",
    "RES_TOOL",
    "RES_ACTIVATION",
    "model_reservation_key",
    "tool_reservation_key",
    "activation_reservation_key",
    "research_exhausted",
    "hard_deadline_crossed",
    "active_wall",
    "mark_paused",
    "mark_resumed",
    "sync_pause_state",
    "ScopeLease",
    "social_scope_lease",
    "tool_call_scope_refs",
    "scope_report",
    "scope_uncertain_total",
]
