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
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from fastapi import APIRouter, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.api import common
from agora.core.consequential import args_fingerprint
from agora.core.errors import DomainError, ErrorCode
from agora.core.ids import new_id
from agora.db.models import (
    CommandReceipt,
    CommandState,
    ConsequentialApproval,
    ConsequentialApprovalState,
    ConsequentialCatalogAction,
    EvidenceInjectionJob,
    Post,
    PostKind,
    Room,
    RoomMode,
    RoomStatus,
    Run,
    RunMember,
    RunState,
    SystemState,
    Thread,
    Visibility,
)
from agora.db.session import session_scope
from agora.runtime.fault import arm_if_armed
from agora.runtime.social_scheduler import emit_attention_intent
from agora.services.budgets import active_wall, sync_pause_state
from agora.services.forum_controls import (
    apply_archive as forum_archive_fx,
)
from agora.services.forum_controls import (
    apply_forum_resume as forum_resume_fx,
)
from agora.services.forum_controls import (
    apply_forum_stop as forum_stop_fx,
)
from agora.services.forum_controls import (
    apply_unarchive as forum_unarchive_fx,
)
from agora.services.mutations import (
    SYSTEM_STATE_ID,
    MutationRequest,
    MutationService,
)
from agora.settings import AgoraSettings, endpoint_in_trust_domain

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
    # SOC-4 (§13.2): secondary room-local events for a control effect. A single
    # command can carry two durable facts (stop = session closed + renewal hold
    # set) — the primary event is the dominant fact, the apply closures append
    # the accompanying events here and the mutation commits them in the SAME
    # transaction (each advancing the room sequence after the primary).
    secondary_events: list[dict[str, Any]] = []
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
        # ADR-0075 (G1) / §15.1: the cancellation_progress snapshot is computed
        # INSIDE this transaction (deterministic in-flight counts at fence time)
        # and stored in the receipt, so an idempotent replay returns the exact
        # original bytes. The DBOS cancel itself is the post-commit side effect.
        outcome.update(
            {
                "room_id": room.id,
                "status": "paused",
                "control_epoch": room.control_epoch,
                "cancellation_progress": await request.app.state.cancellation.room_snapshot(
                    session, room_id, command=command
                ),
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

    # --- SOC 3.3: forum-aware controls (ADR-0061) ---------------------------------
    # The pure eligibility matrix (social.control_eligibility) gates these in
    # the forum_controls service; here only the room-MODE decides forum vs
    # base semantics. open_forum rooms (creation mode-gated until SOC-G2) get
    # the bounded-session controls: stop closes the session deterministically
    # (0 model calls) + persistent operator_stop hold; archive/unarchive are
    # new forum-only commands. A global kill hold is the same fence for all.
    # The ``apply`` below is reassigned per room-mode (the effect closures
    # call the service functions directly).

    async def apply_forum_stop(session: AsyncSession) -> None:
        room = (await session.execute(select(Room).where(Room.id == room_id).with_for_update())).scalar_one()
        result = await forum_stop_fx(session, room)
        outcome.update(result)
        # SOC-4 (§13.2): the primary is the 0-model-call close proof
        # (``forum.session_closed`` — nulls when an idempotent stop found no
        # nonterminal session); the PERSISTENT renewal hold it sets is the
        # accompanying durable fact (``forum.renewal_held`` secondary).
        event_payload.update(
            {
                "run_id": result.get("closed_session_run_id"),
                "summary_id": result.get("closed_summary_id"),
                "reason": "operator_stop",
                "model_call_count": result.get("model_call_count"),
                "duration_seconds": result.get("duration_seconds"),
            }
        )
        secondary_events.append(
            {
                "run_id": result.get("closed_session_run_id"),
                "event_type": "forum.renewal_held",
                "payload": {
                    "room_id": room.id,
                    "reason": "operator_stop",
                    "run_id": result.get("closed_session_run_id"),
                },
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

    async def apply_forum_resume(session: AsyncSession) -> None:
        room = (await session.execute(select(Room).where(Room.id == room_id).with_for_update())).scalar_one()
        result = await forum_resume_fx(session, room)
        outcome.update(result)
        # The dominant primary event type was chosen by the pre-read (held ->
        # ``forum.renewal_released``; ordinary pause -> base ``run.resumed``).
        # When the resume ALSO released a hold it wasn't routed on (the rare
        # raced held+session case), append it as the accompanying secondary.
        if (
            result.get("hold_cleared")
            and result.get("released_hold")
            and event_type != "forum.renewal_released"
        ):
            secondary_events.append(
                {
                    "run_id": result.get("resumed_session_run_id"),
                    "event_type": "forum.renewal_released",
                    "payload": {
                        "room_id": room.id,
                        "released_hold": result["released_hold"],
                        "run_id": result.get("resumed_session_run_id"),
                    },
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

    async def apply_archive(session: AsyncSession) -> None:
        room = (await session.execute(select(Room).where(Room.id == room_id).with_for_update())).scalar_one()
        result = await forum_archive_fx(session, room)
        outcome.update(result)
        event_payload.update({"room_id": room.id, "archived_at": result["archived_at"]})
        # The archived hold is a second durable fact (forum.renewal_held).
        secondary_events.append(
            {
                "run_id": result.get("closed_session_run_id"),
                "event_type": "forum.renewal_held",
                "payload": {
                    "room_id": room.id,
                    "reason": "archived",
                    "run_id": result.get("closed_session_run_id"),
                },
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

    async def apply_unarchive(session: AsyncSession) -> None:
        room = (await session.execute(select(Room).where(Room.id == room_id).with_for_update())).scalar_one()
        result = await forum_unarchive_fx(session, room)
        outcome.update(result)
        event_payload.update({"room_id": room.id})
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
        outcome.update(
            {
                "room_id": room.id,
                "status": "completed",
                "control_epoch": room.control_epoch,
                # ADR-0075 (G1): in-transaction cancellation_progress snapshot,
                # stored in the receipt for byte-identical idempotent replay.
                "cancellation_progress": await request.app.state.cancellation.room_snapshot(
                    session, room_id, command=command
                ),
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
        # ADR-0066f / §7.1: operator demand (nudge) is ACTIVE forum content —
        # it must actually wake the agents. Without this, a nudge on a forum
        # room committed the operator-note post but produced NO wake (the
        # spec's ``operator`` demand path was inert: the post is never a
        # committed *agent* event, and no other producer fired on it).
        # ``operator_assignment`` is the highest attention-priority reason
        # (social.ATTENTION_PRIORITY_ORDER[0]) and the post's committed seq is
        # pre-commit ``last_seq + 1`` (mutations.py step 6 runs after apply()).
        emit_attention_intent(
            session,
            room_id=room.id,
            event_seq=room.last_seq + 1,
            thread_id=thread_id,
            author_agent_id=None,
            reason="operator_assignment",
        )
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

    # --- P9.7 / ADR-0042: external consequential actions --------------------------

    async def apply_consequential_register(session: AsyncSession) -> None:
        # SEC-8: the operator's allowlist. The agent may later NAME this handle;
        # it can never supply the endpoint/method/path (fixed by this row).
        handle = str(raw.get("handle", "") or "").strip()
        if not handle or len(handle) > 64:
            raise _validation("consequential-register requires 'handle' (1-64 chars)")
        method = str(raw.get("method", "POST") or "POST").strip().upper()
        if method not in ("GET", "POST"):
            raise _validation("consequential-register 'method' must be GET or POST")
        base_url = str(raw.get("base_url", "") or "").strip()
        path = str(raw.get("path", "") or "").strip()
        if not base_url or not path:
            raise _validation("consequential-register requires 'base_url' and 'path'")
        # SEC-4 / SEC-8: a public host is rejected at the operator surface —
        # an egress vector must never persist in the catalog (ADR-0042 §1).
        settings = cast(AgoraSettings, request.app.state.settings)
        if not endpoint_in_trust_domain(settings, base_url):
            raise _validation(
                f"consequential-register base_url must be a trust-domain URL "
                f"(loopback or AGORA_TRUSTED_LOCAL_HOSTS): {base_url!r} is not admitted"
            )
        description = raw.get("description")
        arg_schema = raw.get("arg_schema") or {}
        if not isinstance(arg_schema, dict):
            raise _validation("consequential-register 'arg_schema' must be an object")
        existing = (
            await session.execute(
                select(ConsequentialCatalogAction).where(ConsequentialCatalogAction.handle == handle)
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise _validation(f"consequential action handle already registered: {handle}")
        session.add(
            ConsequentialCatalogAction(
                handle=handle,
                description=str(description) if description is not None else None,
                method=method,
                base_url=base_url,
                path=path,
                arg_schema=arg_schema,
            )
        )
        await session.flush()
        # The room event payload is extra-forbid (handle + method only) — the
        # receipt body carries the full row for the operator.
        outcome.update({"handle": handle, "method": method})
        event_payload.update({"handle": handle, "method": method})
        await common.store_command_receipt(
            session,
            effect_key=effect_key,
            idempotency_key=key,
            request_hash=req_hash,
            command_kind=command_kind,
            original_response={"status_code": 200, "body": dict(outcome)},
        )

    async def apply_consequential_approve(session: AsyncSession) -> None:
        # SEC-7: operator consent to ONE exact invocation, scoped to
        # run + agent. The approval is inert until the agent proposes the
        # exact same (handle, args) in that scope — and single-use by
        # construction (the consumption CAS is atomic with the outbox enqueue).
        handle = str(raw.get("handle", "") or "").strip()
        args = raw.get("args")
        if args is None:
            args = {}
        if not isinstance(args, dict):
            raise _validation("consequential-approve 'args' must be an object")
        run_id = raw.get("run_id")
        agent_id = raw.get("agent_id")
        run_id = str(run_id) if run_id else None
        agent_id = str(agent_id) if agent_id else None
        if not run_id or not agent_id:
            raise _validation("consequential-approve requires 'run_id' and 'agent_id' (the scope)")
        run_row = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one_or_none()
        if run_row is None:
            raise _not_found("run")
        member = (
            await session.execute(
                select(RunMember).where(RunMember.run_id == run_id, RunMember.agent_id == agent_id)
            )
        ).scalar_one_or_none()
        if member is None:
            raise _validation(f"agent {agent_id!r} is not a member of run {run_id!r}")
        catalog = (
            await session.execute(
                select(ConsequentialCatalogAction).where(ConsequentialCatalogAction.handle == handle)
            )
        ).scalar_one_or_none()
        if catalog is None:
            raise _not_found(f"consequential action {handle!r}")
        fingerprint = args_fingerprint(args)
        # The unique (handle, fingerprint, run, agent) constraint caps ONE
        # approval per exact call per scope — pre-check for a clear message.
        dup = (
            await session.execute(
                select(ConsequentialApproval).where(
                    ConsequentialApproval.action_handle == handle,
                    ConsequentialApproval.args_fingerprint == fingerprint,
                    ConsequentialApproval.run_id == run_id,
                    ConsequentialApproval.agent_id == agent_id,
                )
            )
        ).scalar_one_or_none()
        if dup is not None:
            raise _control_conflict(
                "an approval for this exact call already exists in this scope",
                details={"approval_id": dup.id, "state": dup.state.value},
            )
        expires_at: datetime | None = None
        ttl = raw.get("ttl_seconds")
        if ttl is not None:
            if not isinstance(ttl, (int, float)) or isinstance(ttl, bool) or ttl <= 0:
                raise _validation("consequential-approve 'ttl_seconds' must be a positive number")
            expires_at = datetime.now(UTC) + timedelta(seconds=float(ttl))
        approval = ConsequentialApproval(
            action_handle=handle,
            args_fingerprint=fingerprint,
            run_id=run_id,
            agent_id=agent_id,
            room_id=room_id,
            state=ConsequentialApprovalState.pending,
            expires_at=expires_at,
            issued_by="operator",
        )
        session.add(approval)
        await session.flush()
        outcome.update(
            {
                "approval_id": approval.id,
                "handle": handle,
                "args_fingerprint": fingerprint,
                "run_id": run_id,
                "agent_id": agent_id,
                "state": "pending",
                "expires_at": expires_at.isoformat() if expires_at is not None else None,
            }
        )
        # Extra-forbid event payload: handle + fingerprint + approval id.
        event_payload.update({"handle": handle, "args_fingerprint": fingerprint, "approval_id": approval.id})
        await common.store_command_receipt(
            session,
            effect_key=effect_key,
            idempotency_key=key,
            request_hash=req_hash,
            command_kind=command_kind,
            original_response={"status_code": 200, "body": dict(outcome)},
        )

    async def apply_consequential_revoke(session: AsyncSession) -> None:
        # Revoke a PENDING approval so a proposed exact call can never
        # consume it. Only pending approvals are revocable: a consumed
        # approval already executed its external effect (revoking it would
        # pretend the effect never happened); an expired/revoked one needs
        # no action.
        run_id = raw.get("run_id")
        agent_id = raw.get("agent_id")
        run_id = str(run_id) if run_id else None
        agent_id = str(agent_id) if agent_id else None
        approval = None
        if raw.get("approval_id"):
            approval = (
                await session.execute(
                    select(ConsequentialApproval).where(
                        ConsequentialApproval.id == str(raw["approval_id"]),
                        ConsequentialApproval.room_id == room_id,
                    )
                )
            ).scalar_one_or_none()
            if approval is None:
                raise _not_found("consequential approval")
        elif run_id and agent_id and raw.get("handle"):
            handle = str(raw["handle"]).strip()
            args = raw.get("args") or {}
            if not isinstance(args, dict):
                raise _validation("consequential-revoke 'args' must be an object")
            fingerprint = args_fingerprint(args)
            approval = (
                await session.execute(
                    select(ConsequentialApproval).where(
                        ConsequentialApproval.action_handle == handle,
                        ConsequentialApproval.args_fingerprint == fingerprint,
                        ConsequentialApproval.run_id == run_id,
                        ConsequentialApproval.agent_id == agent_id,
                        ConsequentialApproval.room_id == room_id,
                    )
                )
            ).scalar_one_or_none()
            if approval is None:
                raise _not_found("consequential approval")
        else:
            raise _validation(
                "consequential-revoke requires 'approval_id' or ('handle' + 'args' + 'run_id' + 'agent_id')"
            )
        if approval is None:  # pragma: no cover — unreachable (raised above)
            raise _not_found("consequential approval")
        if approval.state != ConsequentialApprovalState.pending:
            raise _control_conflict(
                f"only a pending approval can be revoked (it is {approval.state.value})",
                details={"approval_id": approval.id, "state": approval.state.value},
            )
        approval.state = ConsequentialApprovalState.revoked
        await session.flush()
        outcome.update({"approval_id": approval.id, "handle": approval.action_handle, "state": "revoked"})
        event_payload.update(
            {
                "handle": approval.action_handle,
                "args_fingerprint": approval.args_fingerprint,
                "approval_id": approval.id,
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

    handlers = {
        "pause": (apply_pause, "run.paused"),
        "resume": (apply_resume, "run.resumed"),
        "step": (apply_step, "run.step_requested"),
        "stop": (apply_stop, "run.completed"),
        "message": (apply_content, "operator.message"),
        "nudge": (apply_content, "operator.message"),
        "inject-evidence": (apply_inject_evidence, "operator.evidence_injected"),
        # SOC 3.3 (ADR-0061): forum-only room controls. The room-mode check
        # below rejects them for non-forum rooms BEFORE dispatch.
        "archive": (apply_archive, "forum.archived"),
        "unarchive": (apply_unarchive, "forum.unarchived"),
        # P9.7 / ADR-0042: operator consequential-action commands (SEC-7/SEC-8).
        "consequential-register": (apply_consequential_register, "operator.consequential.registered"),
        "consequential-approve": (apply_consequential_approve, "operator.consequential.approved"),
        "consequential-revoke": (apply_consequential_revoke, "operator.consequential.revoked"),
    }
    if command not in handlers:
        raise _validation(f"unknown command {command!r}", details={"allowed": sorted(handlers)})
    apply, event_type = handlers[command]

    # §15.6: inject-evidence is async — the ACCEPTANCE event is
    # ``operator.evidence_requested`` (durable job ref + URL). The completion
    # event ``operator.evidence_injected`` (source_version_id + grant_id) is
    # emitted by the worker once the fetch persists.
    # SOC 3.3: the forum room-mode (read outside the effect transaction for
    # ROUTING only — the effect re-reads under the row lock) decides forum vs
    # base control semantics + the durable event type. open_forum rooms are
    # creation-mode-gated until SOC-G2, so in practice this routing is
    # exercised by the SOC-3 integration suite with the flag enabled.
    forum = False
    async with session_scope(request.app.state.session_factory) as session:
        _mode = (await session.execute(select(Room.mode).where(Room.id == room_id))).scalar_one_or_none()
        forum = _mode is RoomMode.open_forum
    if command == "inject-evidence":
        event_type = "operator.evidence_requested"
        event_payload: dict[str, Any] = {
            "job_ref": inject_job_ref,
            "url": str(raw.get("source", raw.get("url", ""))),
        }
    elif forum and command == "stop":
        # The forum stop's durable event is the 0-model-call close proof
        # (SOC-4 / §13.2: ``forum.session_closed``): reason + the closed
        # session facts (run_id null when an idempotent stop found no
        # nonterminal session); apply() fills the committed ids. The
        # PERSISTENT renewal hold it sets is a second durable fact -> the
        # ``forum.renewal_held`` secondary (apply_forum_stop appends it in
        # the SAME transaction).
        apply = apply_forum_stop
        event_type = "forum.session_closed"
        event_payload = {
            "reason": "operator_stop",
            "run_id": None,
            "summary_id": None,
            "model_call_count": None,
            "duration_seconds": None,
        }
    elif forum and command == "resume":
        # The forum resume's durable event (SOC-4 / §13.2): §13.2 has no
        # forum-resume type, so the DOMINANT fact is routed by pre-resume
        # state (a routing-only pre-read; the effect re-reads under the row
        # lock):
        #  * a HELD (derived ``stopped``) room — the resume CLEARS the
        #    persistent renewal hold -> ``forum.renewal_released``.
        #  * an ordinary PAUSED room (no hold) — the resume brings the
        #    nonterminal session back on a fresh epoch -> base ``run.resumed``
        #    (semantics match; generic envelope, same as the base resume).
        # A rare raced held+session resume still gets its ``
        # forum.renewal_released`` secondary from apply_forum_resume.
        apply = apply_forum_resume
        prev_hold: str | None = None
        async with session_scope(request.app.state.session_factory) as session:
            prev_hold = (
                await session.execute(select(Room.renewal_hold_reason).where(Room.id == room_id))
            ).scalar_one_or_none()
        if prev_hold is not None:
            event_type = "forum.renewal_released"
            event_payload = {"room_id": room_id, "released_hold": prev_hold, "run_id": None}
        else:
            event_type = "run.resumed"
            event_payload = {"room_id": room_id, "command": command, "result": dict(outcome)}
    elif command == "archive":
        if not forum:
            # Archive is forum-only (§3.3): a research/debate room has no
            # bounded-session lifecycle to fence.
            raise _validation("archive requires an open_forum room")
        event_payload = {}
    elif command == "unarchive":
        if not forum:
            raise _validation("unarchive requires an open_forum room")
        event_payload = {}
    elif command in ("consequential-register", "consequential-approve", "consequential-revoke"):
        # P9.7 / ADR-0042: the consequential event payloads are extra-forbid
        # (handle / args_fingerprint / approval_id / method). apply() updates
        # THIS SAME dict (the skill's dynamic-payload rule — the receipt stores
        # req.payload as result), so it must start EMPTY here; a generic
        # room/command/result envelope would leak keys the payload forbids.
        event_payload = {}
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
            # SOC-4 (§13.2): the apply closures appended the accompanying
            # durable facts (renewal hold set/released) to this SAME list
            # during apply; the mutation commits them in the same transaction
            # (each advancing the room sequence after the primary).
            secondary_events=secondary_events,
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
    # ADR-0075 (G1) / §15.1 "After commit, request workflow and HTTP
    # cancellation": pause and stop commit a durable FENCE (epoch bump, permit
    # invalidation) but nothing otherwise stops the in-flight work — a paused
    # room keeps spending model inference until in-flight decisions drain. The
    # cancellation_progress snapshot is ALREADY in the receipt/outcome (computed
    # in-transaction); here, post-commit, we REQUEST the actual DBOS workflow
    # cancellation cross-process + converge app state (best-effort; the durable
    # fence + reconcile_dead are the guarantee). We never claim all generation
    # is already stopped.
    if command in ("pause", "stop"):
        await request.app.state.cancellation.run_room_side_effect(room_id)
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
    # ADR-0075 (G1) / §15.5 "record per-room results": the cancellation_progress
    # snapshot is computed IN-TRANSACTION (via progress_fn) and stored in the
    # durable receipt, so the fresh response below and an idempotent replay are
    # byte-identical.
    gen, cancel = await svc.apply_global_kill(
        idempotency_key=key,
        request_hash=req_hash,
        progress_fn=request.app.state.cancellation.global_snapshot,
    )
    # T-KILL-1 (SOC-11 11f): crash AFTER the global kill's durable effect
    # (hold + kill generation + every running/stepping room paused with its
    # epoch bump + the receipt, all one transaction) has committed, BEFORE the
    # HTTP response returns. The hold persists across the crash; the operator
    # re-sends the SAME idempotency key and the receipt-guard replays the
    # original response without re-bumping the generation. No-op unless armed.
    await arm_if_armed("global_kill")
    # ADR-0075 (G1) / §15.5 "request cancellation": the durable hold is
    # committed; NOW (post-commit) request the DBOS workflow cancellation
    # cross-process + converge app state. Best-effort; the durable hold +
    # reconcile_dead are the guarantee, so a failure never fails this command.
    await request.app.state.cancellation.run_global_side_effect()
    return {
        "kill_generation": gen,
        "hold": True,
        "cancellation_progress": cancel,
    }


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
        # §16.2 (ADR-0075): live cancellation progress — the in-flight
        # activations per room still draining to their step boundary (empty map
        # + mode "idle" means cancellation is complete).
        "cancellation_progress": await request.app.state.cancellation.live_progress(),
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
