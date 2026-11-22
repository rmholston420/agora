"""T2.4 — Operator control commands and durable command receipts (spec §16.2,
§15.1–§15.6).

DB-level control effects only — runtime cancellation wires in T3.6 and the
evidence fetch in T5.6 (this task persists the durable fencing / command
state and the idempotent receipts; a crash between the durable commit and any
runtime side-effect leaves the fencing in place, which is the T-KILL-1
guarantee).

Room commands (POST /api/rooms/{id}/commands/{command}):
  pause / resume / step / stop / message / nudge / inject-evidence
Global (POST /api/global/kill, /clear-hold; GET /api/global/state).
Durable command status (GET /api/commands/{id}).

All effects flow through MutationService (§7.1) — there is no other write
path. Idempotency: duplicate identical request -> original response; changed
body under the same key -> 409.
"""

from __future__ import annotations

import json
import uuid
from typing import Any, cast

from fastapi import APIRouter, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.api import common
from agora.core.errors import DomainError, ErrorCode
from agora.core.ids import new_id
from agora.db.models import (
    CommandReceipt,
    CommandState,
    EvidenceInjectionJob,
    Post,
    PostKind,
    Room,
    RoomStatus,
    Run,
    RunState,
    SystemState,
    Thread,
    Visibility,
)
from agora.db.session import session_scope
from agora.runtime.fault import arm_if_armed
from agora.services.budgets import active_wall, sync_pause_state
from agora.services.mutations import (
    SYSTEM_STATE_ID,
    MutationRequest,
    MutationService,
)

router = APIRouter(tags=["commands"])


def _svc(request: Request) -> MutationService:
    return cast(MutationService, request.app.state.mutation_service)


def _not_found(entity: str) -> DomainError:
    return common.not_found_http(entity)


def _validation(message: str, details: dict[str, Any] | None = None) -> DomainError:
    return common.validation_http(message, details)


def _control_conflict(message: str, details: dict[str, Any] | None = None) -> DomainError:
    return common.http_error(ErrorCode.control_conflict, message, details)


def _kill_in_progress() -> DomainError:
    return common.http_error(ErrorCode.kill_in_progress, "a global kill is in progress")


# --- room control commands -------------------------------------------------------


@router.post("/api/rooms/{room_id}/commands/{command}", status_code=200)
async def room_command(room_id: str, command: str, request: Request, response: Response) -> Any:
    key = common.require_idempotency_key(request)
    try:
        raw = await request.json()
    except (json.JSONDecodeError, ValueError):
        raw = {}
    if not isinstance(raw, dict):
        raw = {}
    req_hash = common.canonical_json_hash(raw)
    command_kind = f"room.{command}"

    existing = await common.guard_idempotent(
        request.app.state.session_factory,
        command_kind=command_kind,
        idempotency_key=key,
        request_hash=req_hash,
    )
    replay = common.resolve_idempotency(existing, req_hash)
    if replay is not None:
        return replay

    # 404 for a nonexistent room (stable body) before any effect.
    async with session_scope(request.app.state.session_factory) as session:
        room_row = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one_or_none()
        if room_row is None:
            raise _not_found("room")

    effect_key = common.command_effect_key(command_kind, key)
    svc = _svc(request)
    outcome: dict[str, Any] = {}
    # §15.6: the durable job reference is pre-generated so the ACCEPTANCE
    # event (built in the mutation's step 6, before apply() runs) can carry
    # it. apply_inject_evidence reuses this exact id for the job row.
    inject_job_ref: str | None = None
    if command == "inject-evidence":
        inject_job_ref = new_id()

    async def apply_pause(session: AsyncSession) -> None:
        room = (await session.execute(select(Room).where(Room.id == room_id).with_for_update())).scalar_one()
        if room is None or room.status not in (RoomStatus.running, RoomStatus.stepping):
            raise _validation(
                f"pause requires a running room (room is {room.status.value if room else 'missing'})"
            )
        room.status = RoomStatus.paused
        room.control_epoch += 1
        # §11.6: the active wall timer suspends for the room's active run.
        await sync_pause_state(session, room, paused=True)
        # §15.1: invalidate any unused step permit.
        room.step_permit = None
        room.step_activation = None
        outcome.update({"room_id": room.id, "status": "paused", "control_epoch": room.control_epoch})
        await common.store_command_receipt(
            session,
            effect_key=effect_key,
            idempotency_key=key,
            request_hash=req_hash,
            command_kind=command_kind,
            original_response={"status_code": 200, "body": dict(outcome)},
        )

    async def apply_resume(session: AsyncSession) -> None:
        room = (await session.execute(select(Room).where(Room.id == room_id).with_for_update())).scalar_one()
        if room.status != RoomStatus.paused:
            raise _validation(f"resume requires a paused room (room is {room.status.value})")
        # system_state is already locked first in canonical order (7.3), so this
        # read is consistent with the pause/kill fencing: a hold blocks resume.
        system = (
            await session.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID))
        ).scalar_one()
        if system.scheduling_hold:
            raise _kill_in_progress()
        room.status = RoomStatus.running
        room.control_epoch += 1
        # §11.6: the active wall timer resumes for the room's active run.
        await sync_pause_state(session, room, paused=False)
        outcome.update({"room_id": room.id, "status": "running", "control_epoch": room.control_epoch})
        await common.store_command_receipt(
            session,
            effect_key=effect_key,
            idempotency_key=key,
            request_hash=req_hash,
            command_kind=command_kind,
            original_response={"status_code": 200, "body": dict(outcome)},
        )

    async def apply_step(session: AsyncSession) -> None:
        room = (await session.execute(select(Room).where(Room.id == room_id).with_for_update())).scalar_one()
        # §15.3 / T-STEP-1: a live permit or activation means another step is
        # in flight -> control conflict, checked FIRST (a concurrent racer that
        # wins the row lock leaves the room stepping with a permit; the loser
        # must get 409, not the 422 of the stale-status check).
        if room.step_permit is not None or room.step_activation is not None:
            raise _control_conflict("a step is already in flight for this room")
        # Valid only while paused.
        if room.status != RoomStatus.paused:
            raise _validation(f"step requires a paused room (room is {room.status.value})")
        permit_id = new_id()
        room.status = RoomStatus.stepping
        room.control_epoch += 1
        # §11.6: stepping executes agent work — the active wall timer resumes.
        await sync_pause_state(session, room, paused=False)
        room.step_permit = {"id": permit_id, "epoch": room.control_epoch, "consumed": False}
        outcome.update(
            {
                "room_id": room.id,
                "status": "stepping",
                "control_epoch": room.control_epoch,
                "step_permit_id": permit_id,
            }
        )
        await common.store_command_receipt(
            session,
            effect_key=effect_key,
            idempotency_key=key,
            request_hash=req_hash,
            command_kind=command_kind,
            original_response={"status_code": 200, "body": dict(outcome)},
        )

    async def apply_stop(session: AsyncSession) -> None:
        room = (await session.execute(select(Room).where(Room.id == room_id).with_for_update())).scalar_one()
        if room.status not in (RoomStatus.running, RoomStatus.stepping, RoomStatus.paused):
            raise _validation(f"stop requires an active room (room is {room.status.value})")
        # §15.4: graceful stop is not a kill — fence research, preserve partial
        # work, mark the run completed with an operator stop reason.
        room.status = RoomStatus.completed
        room.control_epoch += 1
        room.step_permit = None
        room.step_activation = None
        if room.active_run_id is not None:
            run = (
                await session.execute(select(Run).where(Run.id == room.active_run_id))
            ).scalar_one_or_none()
            if run is not None and run.state in (RunState.active, RunState.awaiting_operator):
                # §11.6: close any open pause span and record the pause-aware
                # active wall time before the run leaves the active set.
                await sync_pause_state(session, room, paused=False)
                if run.started_at is not None:
                    run.wall_elapsed_seconds = active_wall(run)
                run.state = RunState.completed
                run.stop_reason = "operator_stop"
                room.active_run_id = None
        outcome.update({"room_id": room.id, "status": "completed", "control_epoch": room.control_epoch})
        await common.store_command_receipt(
            session,
            effect_key=effect_key,
            idempotency_key=key,
            request_hash=req_hash,
            command_kind=command_kind,
            original_response={"status_code": 200, "body": dict(outcome)},
        )

    async def apply_content(session: AsyncSession) -> None:
        # message / nudge: operator content, audited (15.6). A framing/comment
        # post + the operator event.
        text = str(raw.get("message", raw.get("text", "") or "")).strip()
        if not text:
            raise _validation(f"{command} requires a non-empty 'message'")
        room = (await session.execute(select(Room).where(Room.id == room_id).with_for_update())).scalar_one()
        # T4.3: operator notes live in the room's stable "Operator notes"
        # thread (deterministic uuid5 of the room id, created on demand) so the
        # forum lists them under /api/rooms/{id}/threads like any other thread.
        thread_id = str(uuid.uuid5(uuid.NAMESPACE_OID, f"opnotes-{room.id}"))
        existing = (await session.execute(select(Thread).where(Thread.id == thread_id))).scalars().first()
        if existing is None:
            session.add(Thread(id=thread_id, room_id=room.id, title="Operator notes", creator="operator"))
            await session.flush()
        post = Post(
            room_id=room.id,
            thread_id=thread_id,
            author="operator",
            kind=PostKind.operator_note if command == "message" else PostKind.comment,
            body=text,
            visibility=Visibility.room,
        )
        session.add(post)
        await session.flush()
        outcome.update({"room_id": room.id, "post_id": post.id, "command": command})
        await common.store_command_receipt(
            session,
            effect_key=effect_key,
            idempotency_key=key,
            request_hash=req_hash,
            command_kind=command_kind,
            original_response={"status_code": 200, "body": dict(outcome)},
        )

    async def apply_inject_evidence(session: AsyncSession) -> None:
        # §15.6: inject-evidence is asynchronous bounded work with a durable
        # command/job reference. The job row is created in THIS transaction
        # (the worker claims + processes it — fetch -> evidence version +
        # room grant + completion event), so the operator's HTTP response is
        # 202 and never waits on a network fetch. A duplicate of an identical
        # accepted command replays the original job reference (the command
        # idempotency guard above + the job's unique idempotency key).
        source = str(raw.get("source", raw.get("url", "") or "")).strip()
        if not source:
            raise _validation("inject-evidence requires a non-empty 'source'")
        room = (await session.execute(select(Room).where(Room.id == room_id).with_for_update())).scalar_one()
        job_ref = inject_job_ref
        assert job_ref is not None  # pre-generated above for inject-evidence
        session.add(
            EvidenceInjectionJob(
                id=job_ref,
                room_id=room.id,
                run_id=room.active_run_id,
                idempotency_key=key,
                url=source,
                state="pending",
                attempts=0,
            )
        )
        outcome.update({"room_id": room.id, "job_ref": job_ref, "accepted": True, "state": "accepted"})
        await common.store_command_receipt(
            session,
            effect_key=effect_key,
            idempotency_key=key,
            request_hash=req_hash,
            command_kind=command_kind,
            original_response={"status_code": 202, "body": dict(outcome)},
            state=CommandState.accepted,
            job_ref=job_ref,
        )

    handlers = {
        "pause": (apply_pause, "run.paused"),
        "resume": (apply_resume, "run.resumed"),
        "step": (apply_step, "run.step_requested"),
        "stop": (apply_stop, "run.completed"),
        "message": (apply_content, "operator.message"),
        "nudge": (apply_content, "operator.message"),
        "inject-evidence": (apply_inject_evidence, "operator.evidence_injected"),
    }
    if command not in handlers:
        raise _validation(f"unknown command {command!r}", details={"allowed": sorted(handlers)})
    apply, event_type = handlers[command]

    # §15.6: inject-evidence is async — the ACCEPTANCE event is
    # ``operator.evidence_requested`` (durable job ref + URL). The completion
    # event ``operator.evidence_injected`` (source_version_id + grant_id) is
    # emitted by the worker once the fetch persists.
    if command == "inject-evidence":
        event_type = "operator.evidence_requested"
        event_payload: dict[str, Any] = {
            "job_ref": inject_job_ref,
            "url": str(raw.get("source", raw.get("url", "") or "")),
        }
    else:
        event_payload = {"room_id": room_id, "command": command, "result": dict(outcome)}

    result = await svc.execute(
        MutationRequest(
            room_id=room_id,
            effect_key=effect_key,
            input={"command": command, "body": raw},
            actor_type="operator",
            actor_id="operator",
            event_type=event_type,
            payload=event_payload,
            apply=apply,
        )
    )
    if isinstance(result, DomainError):
        raise result
    # T3.8 (control recovery): crash AFTER the control command's durable effect
    # has committed (receipt + room state), BEFORE the HTTP response returns.
    # The operator re-sends the SAME idempotency key after restart; the
    # receipt-guard replays the original response and the effect is NOT
    # re-applied. No-op unless this point is armed (scoped to this room).
    await arm_if_armed("control", room_id=room_id)
    # §16.2: inject-evidence is async bounded work — 202 Accepted with a durable
    # job reference (the fetch itself wires in T5.6). All other commands are
    # synchronous effects -> 200.
    if command == "inject-evidence":
        response.status_code = 202
    return dict(outcome)


# --- global kill / hold / state --------------------------------------------------


@router.post("/api/global/kill", status_code=200)
async def global_kill(request: Request) -> Any:
    key = common.require_idempotency_key(request)
    req_hash = common.canonical_json_hash({})
    command_kind = "global.kill"
    existing = await common.guard_idempotent(
        request.app.state.session_factory,
        command_kind=command_kind,
        idempotency_key=key,
        request_hash=req_hash,
    )
    replay = common.resolve_idempotency(existing, req_hash)
    if replay is not None:
        return replay
    svc = _svc(request)
    gen = await svc.apply_global_kill(idempotency_key=key, request_hash=req_hash)
    return {"kill_generation": gen, "hold": True}


@router.post("/api/global/clear-hold", status_code=200)
async def global_clear_hold(request: Request) -> Any:
    key = common.require_idempotency_key(request)
    req_hash = common.canonical_json_hash({})
    command_kind = "global.clear_hold"
    existing = await common.guard_idempotent(
        request.app.state.session_factory,
        command_kind=command_kind,
        idempotency_key=key,
        request_hash=req_hash,
    )
    replay = common.resolve_idempotency(existing, req_hash)
    if replay is not None:
        return replay
    svc = _svc(request)
    return await svc.clear_global_hold(idempotency_key=key, request_hash=req_hash)


@router.get("/api/global/state")
async def global_state(request: Request) -> Any:
    async with session_scope(request.app.state.session_factory) as session:
        system = (
            await session.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID))
        ).scalar_one()
    return {
        "scheduling_hold": system.scheduling_hold,
        "kill_generation": system.kill_generation,
        "thermal_hold": system.thermal_hold,
    }


# --- durable command status ------------------------------------------------------


@router.get("/api/commands/{command_id}")
async def command_status(command_id: str, request: Request) -> Any:
    async with session_scope(request.app.state.session_factory) as session:
        receipt = (
            await session.execute(select(CommandReceipt).where(CommandReceipt.id == command_id))
        ).scalar_one_or_none()
        if receipt is None:
            raise _not_found("command")
    return {
        "id": receipt.id,
        "command_kind": receipt.command_kind,
        "idempotency_key": receipt.idempotency_key,
        "state": receipt.state,
        "job_ref": receipt.job_ref,
        "original_response": receipt.original_response,
    }
