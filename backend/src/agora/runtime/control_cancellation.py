"""§15.1/§15.5 post-commit workflow cancellation + progress (G1 / ADR-0075).

The control commands (pause / stop / global-kill) commit a durable *fencing*
effect: the room is paused/terminated, the control epoch is bumped, and old-
epoch research effects can no longer commit. Spec §15.1: "After commit, request
workflow and HTTP cancellation. The pause response returns committed control
state and cancellation progress separately. It must not claim all server-side
generation is already stopped."

This module supplies the two halves §15.1/§15.5 require:

* **A deterministic progress snapshot** (in-flight activation counts at fence
  time) that is computed INSIDE the command's transaction and stored in the
  durable command receipt — so an idempotent replay (T2.2 "byte-identical to
  the wire response") returns the EXACT original response, including
  ``cancellation_progress``, without re-running any side effect.
* **A post-commit side effect** that REQUESTS the actual DBOS workflow
  cancellation cross-process (§15.1 "After commit, request workflow …
  cancellation"). It does NOT converge app state itself — that is the worker's
  ``reconcile_dead`` job: a cancelled ``act:<id>`` workflow row is
  dead-immediately, so the running activation finalizes on the next 0.5s tick.
  Queued activations stay held by the pause fence (the epoch bump rejects
  them on dispatch) — the house invariant is that a pause emits exactly one
  ``run.paused`` event and does not itself finalize queued work.

Design facts (verified in T0.5 + grounded):

* **The API process owns no live DBOS context** — only the worker launches it.
  So the API issues cancellation *cross-process* through the installed
  ``DBOSClient`` (dbos 3.6), which "talks only to the system database …
  without registering or running any workflow code itself". T0.5: a fresh
  process with no DBOS context built a client and cancelled ``act:<id>``
  workflows — a non-terminal row flips to CANCELLED, a terminal one is left
  alone (guarded, idempotent).
* The guarded ``SystemDatabase.cancel_workflows`` UPDATE only touches
  non-terminal rows and matches zero rows for an id with no workflow, so it is
  safe to issue the whole in-flight set in one batch.
* **Honest progress** — the snapshot reports how many activations were in
  flight (running: their model call drains to the next step boundary, then
  aborts on the epoch fence; queued: held by the fence). It never claims
  everything is already stopped.
* **Degrades safely** — if the DBOS system database is unreachable the side
  effect degrades to no-op (``mode: "no_client"``); the durable fence +
  ``reconcile_dead`` are the guarantee. A cancellation failure never fails the
  already-committed control command.
"""

from __future__ import annotations

import contextlib
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.db.models import Activation, ActivationState

#: App-state activation states that are still in flight (capacity-gated) and
#: therefore subject to a cancel request.
_IN_FLIGHT = (ActivationState.queued, ActivationState.running)


def _wf_id(activation: Activation) -> str:
    return activation.workflow_id or f"act:{activation.id}"


@dataclass
class CancellationService:
    """§15.1/§15.5 cancellation: in-transaction progress snapshot + post-commit
    DBOS cancel request (API-side, cross-process).

    ``dbos_client`` is the shared cross-process ``DBOSClient`` (built once in
    :func:`agora.main.create_app`); ``None`` degrades the side effect to a
    no-op (the durable fence + ``reconcile_dead`` still guarantee convergence).
    ``session_factory`` opens a read-only session for the snapshot/live read.
    """

    session_factory: Any
    dbos_client: Any

    # --- in-transaction progress snapshot (for the durable receipt) -----------

    async def _in_flight_in_txn(self, session: AsyncSession, room_ids: list[str]) -> list[Activation]:
        stmt = select(Activation).where(
            Activation.room_id.in_(room_ids),
            Activation.state.in_(_IN_FLIGHT),
        )
        return list((await session.execute(stmt)).scalars().all())

    async def room_snapshot(self, session: AsyncSession, room_id: str, *, command: str) -> dict[str, Any]:
        """Room-scoped progress snapshot, computed INSIDE the command transaction
        (before the receipt is stored, so an idempotent replay returns the same
        bytes). Called by the pause/stop apply closures."""
        mode = "dbos_cancelled" if self.dbos_client is not None else "no_client"
        items = await self._in_flight_in_txn(session, [room_id])
        running = sum(1 for a in items if a.state is ActivationState.running)
        return {
            "mode": mode,
            "requested": len(items),
            "in_flight": running,
            "queued": len(items) - running,
            "reason": f"room {command}",
        }

    async def global_snapshot(self, session: AsyncSession) -> dict[str, Any]:
        """Global-kill progress snapshot, computed INSIDE the kill transaction
        (before the hold + pause are applied, so the per-room counts reflect the
        in-flight work the kill fences). Called by ``apply_global_kill`` with its
        own session so the snapshot commits with the receipt."""
        mode = "dbos_cancelled" if self.dbos_client is not None else "no_client"
        rows = (
            await session.execute(
                select(Activation.room_id, Activation.state).where(Activation.state.in_(_IN_FLIGHT))
            )
        ).all()
        per_room: dict[str, dict[str, int]] = {}
        for room_id, state in rows:
            c = per_room.setdefault(room_id, {"in_flight": 0, "queued": 0})
            c["in_flight" if state is ActivationState.running else "queued"] += 1
        return {"mode": mode, "per_room": per_room}

    # --- post-commit side effect: REQUEST the DBOS cancel ----------------------

    async def _request_cancel(self, session: AsyncSession, room_ids: list[str]) -> int:
        """Issue the cross-process DBOS cancel for the in-flight ``act:<id>``
        workflows of the given rooms. Returns the number of workflow ids
        requested. A failure never surfaces (the durable fence +
        ``reconcile_dead`` are the guarantee)."""
        if self.dbos_client is None:
            return 0
        items = await self._in_flight_in_txn(session, room_ids)
        if not items:
            return 0
        wids = list(dict.fromkeys(_wf_id(a) for a in items))
        # The guarded UPDATE only touches non-terminal rows and matches zero
        # rows for an id with no workflow, so it is safe to issue for every
        # in-flight activation in one batch. The async variant offloads the sync
        # sys-db UPDATE to a thread so the API event loop never blocks.
        with contextlib.suppress(Exception):  # best-effort; reconcile_dead backstop
            await self.dbos_client.cancel_workflows_async(wids)
        return len(wids)

    async def run_room_side_effect(self, room_id: str) -> None:
        try:
            async with self.session_factory() as session:
                await self._request_cancel(session, [room_id])
        except Exception:  # noqa: BLE001 — never fail the already-committed command
            pass

    async def run_global_side_effect(self) -> None:
        try:
            async with self.session_factory() as session:
                rows = (
                    await session.execute(select(Activation.room_id).where(Activation.state.in_(_IN_FLIGHT)))
                ).scalars()
                room_ids = list(dict.fromkeys(rows.all()))
                if room_ids:
                    await self._request_cancel(session, room_ids)
        except Exception:  # noqa: BLE001 — the durable hold is the guarantee
            pass

    # --- live progress read (GET /api/global/state, §16.2) ----------------------

    async def live_progress(self) -> dict[str, Any]:
        """Live in-flight view per room (queued + running) right now.
        ``mode: "idle"`` (empty map) means nothing is draining — cancellation is
        complete; ``mode: "draining"`` means some in-flight model calls are still
        running to their next step boundary."""
        try:
            async with self.session_factory() as session:
                rows = (
                    await session.execute(
                        select(Activation.room_id, Activation.state).where(Activation.state.in_(_IN_FLIGHT))
                    )
                ).all()
            per_room: dict[str, dict[str, int]] = {}
            for room_id, state in rows:
                c = per_room.setdefault(room_id, {"in_flight": 0, "queued": 0})
                c["in_flight" if state is ActivationState.running else "queued"] += 1
            return {"mode": "draining" if per_room else "idle", "per_room": per_room}
        except Exception:  # noqa: BLE001
            return {"mode": "error", "per_room": {}}


__all__ = ["CancellationService"]
