"""T3.6 — outbox dispatcher (spec §11.4).

Claim eligible outbox rows with a short lease, commit the claim, enqueue with
the stable workflow ID ``act:<activation_id>`` (verified in DBOS 3.6: a
duplicate enqueue of an existing workflow ID is accepted but the workflow
executes exactly once — the T-REC-3 crash window between enqueue and
acknowledge is therefore harmless), then acknowledge.

Dispatch failures retry with bounded exponential backoff (the outbox
service owns the schedule). After ``AGORA_OUTBOX_MAX_ATTEMPTS`` failed
attempts the row is terminally ``failed`` and the dispatcher runs the §11.4
exhaustion protocol: finalize the activation as failed, restore eligible
wake items, and finalize any consumed step permit (room back to paused).
Recovered lease ownership cannot create an unbounded dispatch loop: the
attempts counter is durable and monotonic per row, and only the owner of a
live lease can ack/fail a row.
"""

from __future__ import annotations

import contextlib
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from agora.db.models import (
    Activation,
    ActivationState,
    Outbox,
    OutboxState,
    Room,
    RoomStatus,
    SystemState,
    WakeItem,
    WakeState,
)
from agora.runtime.fault import arm_if_armed
from agora.services.mutations import SYSTEM_STATE_ID, MutationService
from agora.services.outbox import OutboxService
from agora.settings import AgoraSettings

#: Outbox kind produced by the scheduler for activation enqueue.
ACTIVATION_KIND = "activation.enqueue"


@dataclass
class DispatchReport:
    """One dispatch pass summary — assertable in tests."""

    claimed: int = 0
    enqueued: int = 0
    acked: int = 0
    failed: int = 0
    exhausted: list[str] = field(default_factory=list)


class ActivationDispatcher:
    """Bounded outbox -> DBOS queue dispatcher (§11.4).

    ``enqueue_fn`` is the worker's ``enqueue_activation`` (injected so this
    module never imports worker internals); a failing enqueue raises, the
    row is backed off with the error recorded, and exhaustion runs the
    §11.4 protocol.
    """

    def __init__(
        self,
        settings: AgoraSettings,
        session_factory: Callable[[], AsyncSession],
        mutation_service: MutationService,
        enqueue_fn: Callable[[str], Awaitable[None]],
        *,
        owner: str | None = None,
    ) -> None:
        self._settings = settings
        self._session_factory = session_factory
        self._mutation = mutation_service
        self._enqueue_fn = enqueue_fn
        self._outbox = OutboxService(
            session_factory,
            lease_ttl=timedelta(seconds=settings.AGORA_OUTBOX_LEASE_S),
            max_attempts=int(settings.AGORA_OUTBOX_MAX_ATTEMPTS),
        )
        self._owner = owner or "dispatcher"

    async def run_pass(self, *, limit: int | None = None) -> DispatchReport:
        """One bounded dispatch pass: reclaim expired leases, claim, enqueue.

        Reclaiming first makes a crashed dispatcher's expired leases eligible
        again (the §11.4 recovered-lease case) before claiming.
        """
        report = DispatchReport()
        limit = limit if limit is not None else int(self._settings.AGORA_DISPATCH_BATCH)
        # §9.5: never dispatch over a hold. Rows stay pending (claimed=0);
        # the §11.4 backoff schedule is untouched.
        async with self._session_factory() as session:
            held_row = (
                await session.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID))
            ).scalar_one_or_none()
        if held_row is not None and held_row.scheduling_hold:
            return report
        await self._outbox.reclaim_expired(owner=self._owner)
        # P9.7 / ADR-0042: claim ONLY activation intents — the outbox table is
        # shared with the consequential dispatcher, which owns
        # ``consequential.dispatch`` rows. Without the kind filter this pass
        # would claim + ``fail`` a consequential row ("unsupported kind").
        items = await self._outbox.claim_eligible(self._owner, limit=limit, kind=ACTIVATION_KIND)
        report.claimed = len(items)
        for item in items:
            activation_id = str(item.payload.get("activation_id", ""))
            if item.kind != ACTIVATION_KIND or not activation_id:
                # Non-activation intents cannot be dispatched here — fail with
                # a clear error so the exhaustion path surfaces it instead of
                # leaving it pending forever.
                await self._outbox.fail(item.id, self._owner, error=f"unsupported outbox kind {item.kind!r}")
                report.failed += 1
                continue
            try:
                await self._enqueue_fn(activation_id)
            except Exception as exc:  # noqa: BLE001 — any enqueue failure backs off
                await self._outbox.fail(item.id, self._owner, error=str(exc)[:10_000])
                report.failed += 1
                if await self._is_exhausted(item.id):
                    await self._on_exhausted(activation_id, f"enqueue failed: {exc}")
                    report.exhausted.append(activation_id)
                continue
            # T3.8 (T-REC-3): crash AFTER the durable DBOS enqueue, BEFORE the
            # outbox ack — the row is still `leased`. Recovery re-claims the
            # expired lease and re-enqueues the SAME stable workflow ID; DBOS
            # executes the workflow once, so no duplicate activation. No-op
            # unless this point is armed via AGORA_FAULT_POINT (scoped to this
            # activation so a leftover outbox row cannot fire it first).
            await arm_if_armed("enqueued", activation_id=activation_id)
            await self._outbox.ack(item.id, self._owner)
            report.acked += 1
            report.enqueued += 1
        return report

    async def _is_exhausted(self, item_id: str) -> bool:
        """True iff the row is now terminally ``failed`` (attempts exhausted)."""
        async with self._session_factory() as session:
            row = (await session.execute(select(Outbox).where(Outbox.id == item_id))).scalar_one()
            return row.state is OutboxState.failed

    async def _on_exhausted(self, activation_id: str, error: str) -> None:
        """§11.4 exhaustion protocol:

        1. Restore this activation's claimed wake items (eligible again).
        2. Finalize a consumed step permit: stepped room -> paused.
        3. Finalize the activation as failed (idempotent, event-bearing).
        """
        async with self._session_factory() as session:
            activation = (
                (
                    await session.execute(
                        select(Activation).where(Activation.id == activation_id).with_for_update()
                    )
                )
                .scalars()
                .first()
            )
            if activation is None:
                return
            room = (
                await session.execute(select(Room).where(Room.id == activation.room_id).with_for_update())
            ).scalar_one()
            wake_ids = list(activation.wake_ids or [])
            if wake_ids:
                await session.execute(
                    update(WakeItem)
                    .where(
                        WakeItem.id.in_(wake_ids),
                        WakeItem.owning_activation_id == activation.id,
                        WakeItem.state == WakeState.claimed,
                    )
                    .values(state=WakeState.pending, owning_activation_id=None)
                )
            permit = room.step_permit or {}
            permit_consumed = bool(permit) and (
                permit.get("consumed") is True
                or activation.state in (ActivationState.queued, ActivationState.running)
            )
            if room.status is RoomStatus.stepping and permit_consumed:
                room.status = RoomStatus.paused
                room.step_permit = None
                if room.step_activation == activation.id:
                    room.step_activation = None
            decision_counter = activation.decision_counter or 0
            room_id = room.id
            await session.commit()
        # An already-terminal activation (cancelled / rejected_epoch) makes
        # finalize_activation raise ValueError; the wake restore and permit
        # finalization above still apply in that case.
        with contextlib.suppress(ValueError):
            await self._mutation.finalize_activation(
                room_id=room_id,
                activation_id=activation_id,
                state=ActivationState.failed,
                error=f"dispatch_exhausted: {error}"[:2000],
                decision_counter=decision_counter,
            )
