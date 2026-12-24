"""Rooms / membership / frame / runs (spec §16.2, §14.2; T2.2).

- GET/POST `/api/rooms` — list/create (creation runs the §14.2 composition
  gate; unsupported compositions are rejected with `validation_error` +
  `details.issues`, never silently trimmed).
- GET `/api/rooms/{id}` — consistent detail (members, frame, `last_seq`;
  T2.3 adds the snapshot reader contract).
- POST/DELETE `/api/rooms/{id}/members` — idle-room membership changes
  (re-validated against §14.2 after the change).
- POST `/api/rooms/{id}/frame` — operator structured framing (Post kind
  `framing`; the run does not start — start is an explicit intent).
- POST `/api/rooms/{id}/runs` — start a VALIDATED run: frozen config
  snapshot (members/roles/profiles/instructions + budget + phase caps),
  `run.started` event, room -> running. Runtime execution is pending (T3.x);
  the run is `active`/`FRAMING`-ready state, not a live executor.
- GET `/api/runs/{id}` — state, phase, budget, assignments (frozen members).
- GET `/api/runs/{id}/summary`, `/api/runs/{id}/synthesis` — 503 until the
  runtime produces resources/failures/synthesis artifacts.

All writes flow through the §7.1 MutationService (stable keys, receipts,
events, room seq).
"""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any, cast

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import and_, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.api import common
from agora.api.schemas import (
    ConsequentialActionOut,
    ConsequentialApprovalOut,
    ConsequentialInvocationOut,
    RoomConsequential,
    RoomCreate,
    RoomDetail,
    RoomMemberIn,
    RoomMemberOut,
    RunListItem,
    RunOut,
    RunStart,
    normalize_role,
)
from agora.core import social as soc
from agora.core.budgets import derive_deadlines
from agora.core.errors import DomainError, ErrorCode
from agora.core.errors import not_found as _not_found
from agora.core.ids import new_id
from agora.db.models import (
    Agent,
    ConsequentialApproval,
    ConsequentialCatalogAction,
    ConsequentialInvocation,
    Event,
    ModelProfileVersion,
    Post,
    PostCitation,
    PostKind,
    Room,
    RoomMember,
    RoomMode,
    RoomStatus,
    Run,
    RunClosure,
    RunMember,
    RunState,
    SystemState,
    Thread,
    Visibility,
)
from agora.db.session import session_scope
from agora.protocol import transitions as T
from agora.services.composition import MemberSpec, framing_actor, validate_composition
from agora.services.mutations import MutationRequest, MutationService
from agora.settings import AgoraSettings

router = APIRouter(tags=["rooms"])

SYSTEM_STATE_ID = "00000000-0000-7000-8000-000000000000"


def _mutation_service(request: Request) -> MutationService:
    return cast(MutationService, request.app.state.mutation_service)


# --- rooms -------------------------------------------------------------------------


@router.get("/api/rooms", response_model=dict[str, Any])
async def list_rooms(
    request: Request,
    q: str | None = None,
    cursor: str | None = None,
    limit: int = 50,
    include_archived: bool = False,
) -> Any:
    """Room discovery list (§16.2).

    Each row carries ``created_at``, ``last_activity_at`` (the room's most
    recent event, null when the room has none) and ``archived``. ``q``
    filters case-insensitively against title/topic; archived rooms are
    hidden by default (``include_archived=true`` to include them).

    Ordering is last-activity desc (rooms with no events fall back to
    created_at) — computed in SQL so the list never materializes the full
    (12k+ row) archive in Python. Pagination follows the §16.2 house
    pattern (ADR-0074): default 50, max 500, opaque ``cursor`` (the
    previous page's ``next_cursor`` / a room id); an unknown cursor
    resolves to the first page, as with the other list endpoints. The
    response is the ``{rooms, limit, next_cursor, has_more}`` envelope
    every other list returns — this was the last bare-array list.
    """
    if limit < 1:
        raise common.validation_http("limit must be >= 1")
    limit = min(limit, 500)
    if cursor and not _is_uuid(cursor):
        raise common.validation_http("cursor must be a room id")

    activity_sq = (
        select(Event.room_id.label("rid"), func.max(Event.created_at).label("max_at"))
        .group_by(Event.room_id)
        .subquery()
    )
    sortkey = func.coalesce(activity_sq.c.max_at, Room.created_at)
    base = select(Room, activity_sq.c.max_at.label("activity_at"), sortkey.label("sortkey")).outerjoin(
        activity_sq, activity_sq.c.rid == Room.id
    )

    async with session_scope(request.app.state.session_factory) as session:
        stmt = base
        if not include_archived:
            stmt = stmt.where(Room.archived_at.is_(None))
        if q and q.strip():
            like = f"%{q.strip()}%"
            stmt = stmt.where(or_(Room.title.ilike(like), Room.topic.ilike(like)))
        if cursor:
            anchor = (await session.execute(base.where(Room.id == cursor))).first()
            if anchor is not None:
                # Same (sortkey, id) keyset ordering the sort uses: resume
                # strictly AFTER the anchor row.
                stmt = stmt.where(
                    or_(
                        sortkey < anchor[2],
                        and_(sortkey == anchor[2], Room.id > anchor[0].id),
                    )
                )
        stmt = stmt.order_by(desc(sortkey), desc(Room.id)).limit(limit + 1)
        fetched = (await session.execute(stmt)).all()
        has_more = len(fetched) > limit
        rows = fetched[:limit]
        ids = [r.id for r, _, _ in rows]
        member_rows = (
            (
                await session.execute(
                    select(RoomMember.room_id, func.count(RoomMember.id))
                    .where(RoomMember.room_id.in_(ids))
                    .group_by(RoomMember.room_id)
                )
            ).all()
            if ids
            else []
        )
        member_count = {mid: n for mid, n in member_rows}
        out = [
            {
                "id": r.id,
                "title": r.title,
                "topic": r.topic,
                "mode": r.mode.value,
                "status": r.status.value,
                "control_epoch": r.control_epoch,
                "last_seq": r.last_seq,
                "active_run_id": r.active_run_id,
                "member_count": member_count.get(r.id, 0),
                "created_at": _room_ts(r.created_at),
                # last_activity_at stays null when the room has no events
                # (the sort key falls back to created_at for ordering only).
                "last_activity_at": _room_ts(activity_value),
                "archived": r.archived_at is not None,
            }
            for r, activity_value, _ in rows
        ]
    return {
        "rooms": out,
        "limit": limit,
        "next_cursor": out[-1]["id"] if out else None,
        "has_more": has_more,
    }


def _is_uuid(value: str) -> bool:
    try:
        uuid.UUID(value)
        return True
    except (ValueError, AttributeError, TypeError):
        return False


def _room_ts(v: Any) -> str | None:
    """Normalize a timestamptz (SQL returns datetime; the Room model maps
    created_at as str) to an ISO string for the wire."""
    if v is None:
        return None
    return v.isoformat() if hasattr(v, "isoformat") else str(v)


async def _load_members(session: AsyncSession, room_id: str) -> list[RoomMember]:
    rows = (
        (
            await session.execute(
                select(RoomMember).where(RoomMember.room_id == room_id).order_by(RoomMember.created_at)
            )
        )
        .scalars()
        .all()
    )
    return list(rows)


async def _members_specs(session: AsyncSession, room_id: str) -> list[MemberSpec]:
    rows = await _load_members(session, room_id)
    agent_ids = [m.agent_id for m in rows]
    agents: dict[str, Agent] = {}
    if agent_ids:
        agents = {
            a.id: a
            for a in (await session.execute(select(Agent).where(Agent.id.in_(agent_ids)))).scalars().all()
        }
    specs = []
    for m in rows:
        agent = agents.get(m.agent_id)
        if agent is None:
            raise not_found("room member agent")
        specs.append(
            MemberSpec(
                agent_id=m.agent_id,
                role=m.protocol_role,
                stance=m.initial_stance,
                muted=m.muted,
                seat=m.seat,
                seat_brief=m.seat_brief,
            )
        )
    return specs


def not_found(entity: str) -> DomainError:
    return _not_found(entity)


def room_not_in_state(reason: str) -> DomainError:
    return DomainError(ErrorCode.room_not_in_state, reason)


def validation_error(message: str, *, details: dict[str, Any] | None = None) -> DomainError:
    return DomainError(ErrorCode.validation_error, message, details=details)


@router.post("/api/rooms", status_code=201, response_model=dict[str, Any])
async def create_room(body: RoomCreate, request: Request) -> Any:
    # SOC / ADR-0061 (base spec §1.4 row 142): the open_forum room mode is
    # Deferred until SOC-G2 — creation MUST fail explicitly with the stable
    # machine code, never silently degrade to another mode.
    settings = cast(AgoraSettings, request.app.state.settings)
    if body.mode is RoomMode.open_forum and not soc.forum_mode_enabled(
        soc_forum_enabled=settings.AGORA_SOC_FORUM_ENABLED
    ):
        raise common.http_error(
            ErrorCode.mode_not_enabled,
            "the open_forum mode is Deferred until SOC-G2 (enable AGORA_SOC_FORUM_ENABLED)",
        )
    key = common.require_idempotency_key(request)
    req_hash = common.canonical_json_hash(body.model_dump(mode="json"))
    existing = await common.guard_idempotent(
        request.app.state.session_factory,
        command_kind="room.create",
        idempotency_key=key,
        request_hash=req_hash,
    )
    replay = common.resolve_idempotency(existing, req_hash)
    if replay is not None:
        return replay

    # §14.2: validate BEFORE touching the DB (cheap, stable issues list).
    try:
        specs = [
            MemberSpec(
                agent_id=m.agent_id,
                role=normalize_role(m.role),
                stance=m.stance,
                muted=m.muted,
                seat=m.seat,
                seat_brief=m.seat_brief,
            )
            for m in body.members
        ]
    except ValueError as exc:
        raise common.validation_http(str(exc)) from exc
    issues = validate_composition(body.mode, specs, single_seat=body.single_seat)
    if issues:
        raise common.validation_http(
            f"invalid {body.mode.value} composition", {"issues": issues, "mode": body.mode.value}
        )

    svc = _mutation_service(request)
    # Effect key: one per idempotency key. The room ID is pre-generated so the
    # effect takes the real room lock and emits `room.created` at room_seq 1.
    room_id = new_id()

    async def apply(session: AsyncSession) -> None:
        agents_ok = (
            (await session.execute(select(Agent.id).where(Agent.id.in_([s.agent_id for s in specs]))))
            .scalars()
            .all()
        )
        if len(agents_ok) != len({s.agent_id for s in specs}):
            raise validation_error("one or more members do not reference a known agent")
        room = Room(
            id=room_id, title=body.title, topic=body.topic, mode=body.mode, status=RoomStatus.idle, last_seq=0
        )
        session.add(room)
        await session.flush()
        for sp in specs:
            session.add(
                RoomMember(
                    room_id=room.id,
                    agent_id=sp.agent_id,
                    protocol_role=sp.role,
                    initial_stance=sp.stance,
                    muted=sp.muted,
                    seat=sp.seat,
                    seat_brief=sp.seat_brief,
                )
            )
        await session.flush()
        original = {
            "id": room_id,
            "title": body.title,
            "mode": body.mode.value,
            "status": "idle",
            "last_seq": 1,
            "member_count": len(specs),
        }
        await common.store_command_receipt(
            session,
            effect_key=common.command_effect_key("room.create", key),
            idempotency_key=key,
            request_hash=req_hash,
            command_kind="room.create",
            original_response={"status_code": 201, "body": original},
        )

    result = await svc.execute(
        MutationRequest(
            room_id=room_id,
            effect_key=common.command_effect_key("room.create", key),
            input={"create": body.model_dump(mode="json")},
            actor_type="operator",
            actor_id="operator",
            event_type="room.created",
            payload={"room_id": room_id, "title": body.title, "mode": body.mode.value},
            apply=apply,
        )
    )
    if isinstance(result, DomainError):
        raise result
    return {
        "id": room_id,
        "title": body.title,
        "mode": body.mode.value,
        "status": "idle",
        "last_seq": 1,
        "member_count": len(specs),
    }


@router.get("/api/rooms/{room_id}", response_model=RoomDetail)
async def get_room(room_id: str, request: Request) -> Any:
    # §16.3 "Consistent detail with snapshot_seq": the detail is assembled
    # from several statements (room row, members, frame, consequential).
    # Pin the read transaction to REPEATABLE READ so every statement sees
    # one committed snapshot and `snapshot_seq` (last_seq) can't lag the
    # member/permit data it is paired with (ADR-0073).
    async with session_scope(request.app.state.session_factory, isolation="REPEATABLE READ") as session:
        r = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one_or_none()
        if r is None:
            raise not_found("room")
        members = await _load_members(session, room_id)
        agent_ids = [m.agent_id for m in members]
        agents: dict[str, Agent] = {}
        if agent_ids:
            agents = {
                a.id: a
                for a in (await session.execute(select(Agent).where(Agent.id.in_(agent_ids)))).scalars().all()
            }
        member_out = []
        for m in members:
            a = agents.get(m.agent_id)
            member_out.append(
                RoomMemberOut(
                    id=m.id,
                    agent_id=m.agent_id,
                    protocol_role=m.protocol_role,
                    initial_stance=m.initial_stance,
                    handle=a.handle if a else None,
                    muted=m.muted,
                    seat=m.seat,
                    seat_brief=m.seat_brief,
                )
            )
        frame = None
        frame_by = None
        fp = (
            (
                await session.execute(
                    select(Post)
                    .where(Post.room_id == room_id, Post.kind == PostKind.framing)
                    .order_by(Post.created_at.desc())
                    .limit(1)
                )
            )
            .scalars()
            .first()
        )
        if fp is not None:
            frame = {"body": fp.body, "post_id": fp.id, "created_at": fp.created_at}
            frame_by = fp.author
        # P9.7 / ADR-0042: fold the external-consequential surface into the
        # room detail (no off-table route). ``actions`` is the global
        # operator allowlist; approvals/invocations are this room's.
        action_rows = (
            (
                await session.execute(
                    select(ConsequentialCatalogAction).order_by(ConsequentialCatalogAction.handle)
                )
            )
            .scalars()
            .all()
        )
        approval_rows = (
            (
                await session.execute(
                    select(ConsequentialApproval)
                    .where(ConsequentialApproval.room_id == room_id)
                    .order_by(ConsequentialApproval.created_at.desc())
                    .limit(200)
                )
            )
            .scalars()
            .all()
        )
        invocation_rows = (
            (
                await session.execute(
                    select(ConsequentialInvocation)
                    .where(ConsequentialInvocation.room_id == room_id)
                    .order_by(ConsequentialInvocation.created_at.desc())
                    .limit(200)
                )
            )
            .scalars()
            .all()
        )
        consequential = RoomConsequential(
            actions=[
                ConsequentialActionOut(
                    id=a.id,
                    handle=a.handle,
                    description=a.description,
                    method=a.method,
                    base_url=a.base_url,
                    path=a.path,
                    arg_schema=a.arg_schema,
                    created_at=cast("datetime | None", a.created_at),
                )
                for a in action_rows
            ],
            approvals=[
                ConsequentialApprovalOut(
                    id=p.id,
                    action_handle=p.action_handle,
                    args_fingerprint=p.args_fingerprint,
                    run_id=p.run_id,
                    agent_id=p.agent_id,
                    state=p.state.value,
                    expires_at=p.expires_at,
                    issued_by=p.issued_by,
                    created_at=cast("datetime | None", p.created_at),
                )
                for p in approval_rows
            ],
            invocations=[
                ConsequentialInvocationOut(
                    id=i.id,
                    action_handle=i.action_handle,
                    args_fingerprint=i.args_fingerprint,
                    args=i.args,
                    run_id=i.run_id,
                    agent_id=i.agent_id,
                    approval_id=i.approval_id,
                    outcome=i.outcome,
                    denial_code=i.denial_code,
                    external_status=i.external_status,
                    created_at=cast("datetime | None", i.created_at),
                )
                for i in invocation_rows
            ],
        )
        return RoomDetail(
            id=r.id,
            title=r.title,
            topic=r.topic,
            mode=r.mode,
            status=r.status,
            control_epoch=r.control_epoch,
            last_seq=r.last_seq,
            snapshot_seq=r.last_seq,
            active_run_id=r.active_run_id,
            step_permit=r.step_permit,
            members=member_out,
            frame=frame,
            frame_by=frame_by,
            consequential=consequential,
        )


# --- membership (idle rooms only) ---------------------------------------------------


@router.post("/api/rooms/{room_id}/members", status_code=201, response_model=dict[str, Any])
async def add_member(room_id: str, body: RoomMemberIn, request: Request) -> Any:
    key = common.require_idempotency_key(request)
    req_hash = common.canonical_json_hash({"add": body.model_dump(mode="json"), "room": room_id})
    existing = await common.guard_idempotent(
        request.app.state.session_factory,
        command_kind="room.member.add",
        idempotency_key=key,
        request_hash=req_hash,
    )
    replay = common.resolve_idempotency(existing, req_hash)
    if replay is not None:
        return replay
    try:
        role = normalize_role(body.role)
    except ValueError as exc:
        raise common.validation_http(str(exc)) from exc
    svc = _mutation_service(request)
    effect_key = f"cmd:operator:room.member.add:{room_id}:{body.agent_id}:{key}"

    async def apply(session: AsyncSession) -> None:
        room = (await session.execute(select(Room).where(Room.id == room_id).with_for_update())).scalar_one()
        if room.status is not RoomStatus.idle:
            raise room_not_in_state("membership changes require an idle room")
        agent = (await session.execute(select(Agent).where(Agent.id == body.agent_id))).scalar_one_or_none()
        if agent is None:
            raise not_found("agent")
        clash = (
            await session.execute(
                select(RoomMember).where(RoomMember.room_id == room_id, RoomMember.agent_id == body.agent_id)
            )
        ).scalar_one_or_none()
        if clash is not None:
            raise validation_error("member is already in the room", details={"agent_id": body.agent_id})
        session.add(
            RoomMember(
                room_id=room_id,
                agent_id=body.agent_id,
                protocol_role=role,
                initial_stance=body.stance,
                muted=body.muted,
                seat=body.seat,
                seat_brief=body.seat_brief,
            )
        )
        await session.flush()
        specs = await _members_specs(session, room_id)
        issues = validate_composition(room.mode, specs)
        if issues:
            raise validation_error(
                f"membership change would leave an invalid {room.mode.value} composition",
                details={"issues": issues},
            )

    result = await svc.execute(
        MutationRequest(
            room_id=room_id,
            effect_key=effect_key,
            input={"add": body.model_dump(mode="json")},
            actor_type="operator",
            actor_id="operator",
            event_type="room.member_added",
            payload={"room_id": room_id, "agent_id": body.agent_id, "role": role.value},
            apply=apply,
        )
    )
    if isinstance(result, DomainError):
        raise result
    return {"room_id": room_id, "agent_id": body.agent_id, "role": role.value}


@router.delete("/api/rooms/{room_id}/members", status_code=200, response_model=dict[str, Any])
async def remove_member(room_id: str, request: Request, agent_id: str) -> Any:
    key = common.require_idempotency_key(request)
    req_hash = common.canonical_json_hash({"remove": agent_id, "room": room_id})
    existing = await common.guard_idempotent(
        request.app.state.session_factory,
        command_kind="room.member.remove",
        idempotency_key=key,
        request_hash=req_hash,
    )
    replay = common.resolve_idempotency(existing, req_hash)
    if replay is not None:
        return replay
    svc = _mutation_service(request)
    effect_key = f"cmd:operator:room.member.remove:{room_id}:{agent_id}:{key}"

    async def apply(session: AsyncSession) -> None:
        room = (await session.execute(select(Room).where(Room.id == room_id).with_for_update())).scalar_one()
        if room.status is not RoomStatus.idle:
            raise room_not_in_state("membership changes require an idle room")
        member = (
            await session.execute(
                select(RoomMember).where(RoomMember.room_id == room_id, RoomMember.agent_id == agent_id)
            )
        ).scalar_one_or_none()
        if member is None:
            raise not_found("room member")
        await session.delete(member)
        await session.flush()
        specs = await _members_specs(session, room_id)
        issues = validate_composition(room.mode, specs)
        if issues:
            raise validation_error(
                f"membership change would leave an invalid {room.mode.value} composition",
                details={"issues": issues},
            )

    result = await svc.execute(
        MutationRequest(
            room_id=room_id,
            effect_key=effect_key,
            input={"remove": agent_id},
            actor_type="operator",
            actor_id="operator",
            event_type="room.member_removed",
            payload={"room_id": room_id, "agent_id": agent_id},
            apply=apply,
        )
    )
    if isinstance(result, DomainError):
        raise result
    return {"room_id": room_id, "agent_id": agent_id, "removed": True}


# --- operator frame ------------------------------------------------------------------


@router.post("/api/rooms/{room_id}/frame", status_code=201, response_model=dict[str, Any])
async def submit_frame(room_id: str, request: Request) -> Any:
    key = common.require_idempotency_key(request)
    raw = await request.json()
    frame = raw.get("frame")
    if not isinstance(frame, dict) or not frame.get("objective", "").strip():
        raise common.validation_http(
            "frame must be an object with a non-empty 'objective'",
            {"allowed": ["objective", "scope", "deliverable", "constraints"]},
        )
    allowed = {"objective", "scope", "deliverable", "constraints"}
    bad = set(frame) - allowed
    if bad:
        raise common.validation_http("frame contains unknown fields", {"unknown": sorted(bad)})
    req_hash = common.canonical_json_hash(frame)
    existing = await common.guard_idempotent(
        request.app.state.session_factory,
        command_kind="room.frame",
        idempotency_key=key,
        request_hash=req_hash,
    )
    replay = common.resolve_idempotency(existing, req_hash)
    if replay is not None:
        return replay
    svc = _mutation_service(request)
    effect_key = f"cmd:operator:room.frame:{room_id}:{key}"
    post_id: dict[str, str] = {}

    async def apply(session: AsyncSession) -> None:
        room = (await session.execute(select(Room).where(Room.id == room_id).with_for_update())).scalar_one()
        if room.status is not RoomStatus.idle:
            raise room_not_in_state("framing requires an idle room")
        post = Post(
            room_id=room_id,
            author="operator",
            kind=PostKind.framing,
            body=" ".join(str(v) for v in frame.values()),
            visibility=Visibility.room,
        )
        session.add(post)
        await session.flush()
        post_id["id"] = post.id

    result = await svc.execute(
        MutationRequest(
            room_id=room_id,
            effect_key=effect_key,
            input={"frame": frame},
            actor_type="operator",
            actor_id="operator",
            event_type="post.created",
            payload={"room_id": room_id, "kind": "framing", "frame": frame},
            apply=apply,
        )
    )
    if isinstance(result, DomainError):
        raise result
    return {"room_id": room_id, "frame_post_id": post_id["id"], "frame": frame}


# --- runs ------------------------------------------------------------------------------


def _default_phase_caps() -> dict[str, int]:
    # §14.3 defaults (activations per unit).
    return {"framing": 2, "independent": 3, "cross_exam": 2, "followup": 2, "synthesis": 2}


@router.post("/api/rooms/{room_id}/runs", status_code=202, response_model=dict[str, Any])
async def start_run(room_id: str, body: RunStart, request: Request) -> Any:
    key = common.require_idempotency_key(request)
    req_hash = common.canonical_json_hash(body.model_dump(mode="json"))
    existing = await common.guard_idempotent(
        request.app.state.session_factory,
        command_kind="room.run.start",
        idempotency_key=key,
        request_hash=req_hash,
    )
    replay = common.resolve_idempotency(existing, req_hash)
    if replay is not None:
        return replay
    svc = _mutation_service(request)
    effect_key = f"cmd:operator:room.run.start:{room_id}:{key}"
    run_id: dict[str, str] = {}
    # The SAME dict object apply() mutates is passed as the receipt payload, so
    # the stored receipt carries the created run id. On an idempotent replay
    # apply() never runs (receipt found -> execute returns the stored result),
    # so the closure-local run_id is empty; the receipt result is the durable
    # source to recover it from (T3.7 replay-500 fix).
    start_payload: dict[str, Any] = {"room_id": room_id, "phase": "FRAMING"}

    async def apply(session: AsyncSession) -> None:
        room = (await session.execute(select(Room).where(Room.id == room_id).with_for_update())).scalar_one()
        if room.status is not RoomStatus.idle:
            raise room_not_in_state("a run can only start in an idle room")
        # §15.5: a global scheduling hold rejects new runs. system_state was
        # locked first in canonical order (7.3), so this read is fence-consistent
        # with the kill that set the hold.
        system = (
            await session.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID))
        ).scalar_one()
        if system.scheduling_hold:
            raise common.http_error(ErrorCode.kill_in_progress, "a global kill is in progress")
        # Re-validate composition at start (§14.2: fail run validation, not silently).
        specs = await _members_specs(session, room_id)
        issues = validate_composition(room.mode, specs)
        if issues:
            raise validation_error(
                f"invalid {room.mode.value} composition for run start",
                details={"issues": issues},
            )
        # SOC / ADR-0061 (base spec §1.4 row 142): a Deferred-mode room can
        # never start a run (creation is gated, so this only guards pre-SOC-3
        # rows in the shared DB) — the stable machine code, not a 500.
        if room.mode is RoomMode.open_forum and not soc.forum_mode_enabled(
            soc_forum_enabled=cast(AgoraSettings, request.app.state.settings).AGORA_SOC_FORUM_ENABLED
        ):
            raise common.http_error(
                ErrorCode.mode_not_enabled,
                "the open_forum mode is Deferred until SOC-G2 (enable AGORA_SOC_FORUM_ENABLED)",
            )
        framing_actor_name = framing_actor(room.mode, specs)
        # T9.2 / ADR-0037: validate the per-run profile override map BEFORE
        # building any member row (a bad version rejects the whole run
        # atomically; a bad handle is checked against the resolved member set
        # after the loop). Key = member agent handle; value = a
        # model_profile_versions.id to bind that member to for this run only.
        ov_pvs = set(body.profile_overrides.values())
        if ov_pvs:
            pv_sel = select(ModelProfileVersion.id).where(ModelProfileVersion.id.in_(ov_pvs))
            found_pvs = {r[0] for r in (await session.execute(pv_sel)).all()}
            missing = ov_pvs - found_pvs
            if missing:
                raise validation_error(
                    "profile_overrides references unknown model profile versions",
                    details={"missing_profile_version_ids": sorted(missing)},
                )
        agents: dict[str, Agent] = {}
        members = []
        for s in specs:
            agent = agents.get(s.agent_id)
            if agent is None:
                agent = (await session.execute(select(Agent).where(Agent.id == s.agent_id))).scalar_one()
                agents[s.agent_id] = agent
            # ADR-0037: a per-run override (keyed by handle) wins over the
            # agent's current profile version; no override = unchanged default.
            override_pv = body.profile_overrides.get(agent.handle)
            member_pv = override_pv if override_pv is not None else agent.current_profile_version
            members.append(
                {
                    "agent_id": s.agent_id,
                    "handle": agent.handle,
                    "role": s.role.value,
                    "stance": s.stance,
                    "profile_version_id": member_pv,
                    "instruction_version_id": agent.current_instruction_version,
                }
            )
        # ADR-0037: an override keyed on a non-member handle is a command
        # error (rejected atomically), never a silent per-member skip.
        resolved_handles = {m["handle"] for m in members}
        unknown = set(body.profile_overrides) - resolved_handles
        if unknown:
            raise validation_error(
                "profile_overrides references unknown member handles",
                details={"unknown_handles": sorted(unknown)},
            )
        # P9.4 / ADR-0039: an open forum has no framing phase — the run
        # starts (and stays) in OPEN_FORUM until the operator stops it.
        forum = room.mode is RoomMode.open_forum
        run = Run(
            room_id=room_id,
            state=RunState.active,
            phase="OPEN_FORUM" if forum else "FRAMING",
            # ADR-0061 (SOC-3, Option A): this is the RETIRED ADR-0039
            # unbounded OPEN_FORUM branch — retained for data-compat with the
            # 15 existing failed rows and UNREACHABLE in the shipped config
            # (open_forum creation is mode-gated). It stays kind=research_protocol
            # on purpose: a bounded FORUM session is created by
            # ForumSessionService.create_session (kind=forum_session,
            # phase=FORUM), and the §3.3 controls key on THAT identity. A legacy
            # OPEN_FORUM run must not be mistaken for a closable session.
            config_snapshot={
                "mode": room.mode.value,
                "framing_actor": framing_actor_name,
                "members": members,
                "budget": body.budget,
                "phase_caps": {**_default_phase_caps(), **body.phase_caps},
                "auto_phase_exit": body.auto_phase_exit,
                "composition_issues": [],
            },
            budget=body.budget,
            # §11.6: the active wall timer + research/hard deadlines start at
            # run start (deadlines derived from the frozen budget, §11.6).
            started_at=datetime.now(UTC),
        )
        research_deadline, hard_deadline = derive_deadlines(body.budget)
        run.research_deadline = research_deadline
        run.hard_deadline = hard_deadline
        session.add(run)
        await session.flush()
        run_id["id"] = run.id
        # Mirror into the receipt payload so an idempotent REPLAY (where apply()
        # is skipped) can still recover the created run id from the stored
        # receipt result. Same dict object -> the receipt carries this value.
        start_payload["run_id"] = run.id
        for m in members:
            role = next(s.role for s in specs if s.agent_id == m["agent_id"])
            session.add(
                RunMember(
                    run_id=run.id,
                    agent_id=m["agent_id"],
                    frozen_role=role,
                    instruction_version_id=m["instruction_version_id"],
                    profile_version_id=m["profile_version_id"],
                    tool_permissions={},
                    stance=m["stance"],
                )
            )
        room.status = RoomStatus.running
        room.active_run_id = run.id
        await session.flush()

    result = await svc.execute(
        MutationRequest(
            room_id=room_id,
            effect_key=effect_key,
            input={"start": body.model_dump(mode="json")},
            actor_type="operator",
            actor_id="operator",
            event_type="run.started",
            payload=start_payload,
            apply=apply,
        )
    )
    if isinstance(result, DomainError):
        raise result
    # T3.7 replay-500 fix: on an idempotent replay at the MutationService
    # receipt layer, apply() never runs, so the closure-local run_id dict is
    # empty. Recover the id from the stored receipt result (the same dict
    # object apply() populated before the original commit). The FRAMING seed
    # and the frame-accepted transition are ALREADY applied for that run —
    # re-dispatching the transition against an advanced phase would validate
    # against the new phase and return a spurious error — so the replay
    # returns the run's CURRENT state/phase directly.
    if not run_id:
        recovered = (result.result or {}).get("run_id")
        if recovered is None:
            raise validation_error("run start replay is missing its stored run id")
        async with session_scope(request.app.state.session_factory) as session:
            state, phase = (
                await session.execute(select(Run.state, Run.phase).where(Run.id == recovered))
            ).one()
        return {
            "run_id": recovered,
            "state": state.value if hasattr(state, "value") else state,
            "phase": phase,
            "accepted": True,
        }
    # T3.7: run-start dispatch — seed the FRAMING phase (generation 1):
    # framing assignment + phase_entry wake for the framing actor. The seed
    # is itself an idempotent mutation effect, so a retried run start cannot
    # double-seed; the scheduler (T3.6) consumes the wake.
    # P9.4 / ADR-0039 (ADR-0061 SOC-3): an open forum has no framing — skip the
    # FRAMING seed and the frame-accepted transition; the run stays OPEN_FORUM.
    # The ADR-0039 cadence pass is RETIRED (SOC-3): no scheduled-wake producer
    # runs until SOC-5 repurposes runtime/open_forum.py demand-driven.
    from agora.services.protocol import ProtocolCoordinator

    async with session_scope(request.app.state.session_factory) as session:
        room_mode = (await session.execute(select(Room.mode).where(Room.id == room_id))).scalar_one()
    phase = "OPEN_FORUM"
    if room_mode is not RoomMode.open_forum:
        seed = await ProtocolCoordinator(request.app.state.session_factory).dispatch_run_start(
            room_id=room_id, run_id=run_id["id"]
        )
        if isinstance(seed, DomainError):
            raise seed
        # T4.5 / §14.3: FRAMING exit is "valid structured frame accepted". The
        # wizard frames the room BEFORE starting the run (framing requires an
        # idle room), so when an operator frame already exists the accepted-frame
        # transition is dispatched at run start: FRAMING -> INDEPENDENT, seeding
        # the investigator entry wakes the scheduler then consumes. Without this
        # trigger nothing in production ever advances a run past FRAMING (the
        # coordinator's transitions are service-level, ADR-0010), so a research
        # run would park in FRAMING and never schedule an activation. A debate
        # run has no operator frame at start (the chair frames), so this is a no-op
        # there. The §7.2 stable key makes a retried run-start idempotent.
        coordinator = ProtocolCoordinator(request.app.state.session_factory)
        phase = "FRAMING"
        async with session_scope(request.app.state.session_factory) as session:
            has_frame = (
                await session.execute(
                    select(Post.id).where(Post.room_id == room_id, Post.kind == PostKind.framing).limit(1)
                )
            ).first() is not None
        if has_frame:
            from agora.protocol.transitions import TransitionReason

            moved = await coordinator.transition(
                room_id=room_id, run_id=run_id["id"], reason=TransitionReason.frame_accepted
            )
            if isinstance(moved, DomainError):
                # ADR-0059 run-start race: the §14.5 phase-exit driver
                # (runtime/phase_exit.py:230) dispatches the SAME
                # ``frame_accepted`` on its own tick, so the route's dispatch
                # can lose the race. ``frame_accepted`` is the ONLY reason that
                # exits FRAMING (protocol/transitions.py), so a ``validation``
                # failure here means the run is ALREADY past FRAMING — the
                # driver already applied the same transition. The run-start
                # effect committed above (the run is live and ``active``), and
                # the driver is the authoritative production caller, so this
                # is a spurious error on a start that succeeded: read back the
                # run's current state/phase and return it (mirroring the
                # replay-500 no-op above) instead of 422-ing. A validation
                # failure while the run is STILL in FRAMING is a genuine fault
                # and is still raised.
                async with session_scope(request.app.state.session_factory) as session:
                    cur_state, cur_phase = (
                        await session.execute(select(Run.state, Run.phase).where(Run.id == run_id["id"]))
                    ).one()
                if cur_phase != T.FRAMING:
                    return {
                        "run_id": run_id["id"],
                        "state": cur_state.value if hasattr(cur_state, "value") else cur_state,
                        "phase": cur_phase,
                        "accepted": True,
                    }
                raise moved
            phase = moved.to_phase
    # Async acceptance: the run intent is durable; runtime execution lands in T3.x.
    return {"run_id": run_id["id"], "state": "active", "phase": phase, "accepted": True}


@router.get("/api/rooms/{room_id}/runs", response_model=list[RunListItem])
async def list_room_runs(room_id: str, request: Request) -> Any:
    """U05: every run of a room, newest first — lets the UI recover the
    latest (or any prior) completed result without client-side memory."""
    async with session_scope(request.app.state.session_factory) as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one_or_none()
        if room is None:
            raise not_found("room")
        rows = (
            (await session.execute(select(Run).where(Run.room_id == room_id).order_by(desc(Run.created_at))))
            .scalars()
            .all()
        )
        return [
            RunListItem(
                id=r.id,
                room_id=r.room_id,
                state=r.state,
                phase=r.phase,
                round=r.round,
                kind=r.kind,
                started_at=r.started_at,
                ended_at=r.ended_at,
                stop_reason=r.stop_reason,
                created_at=r.created_at.isoformat() if isinstance(r.created_at, datetime) else r.created_at,
            )
            for r in rows
        ]


@router.get("/api/runs/{run_id}", response_model=RunOut)
async def get_run(run_id: str, request: Request) -> Any:
    async with session_scope(request.app.state.session_factory) as session:
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one_or_none()
        if run is None:
            raise not_found("run")
        members = (await session.execute(select(RunMember).where(RunMember.run_id == run_id))).scalars().all()
        agent_ids = [m.agent_id for m in members]
        agents: dict[str, Agent] = {}
        if agent_ids:
            agents = {
                a.id: a
                for a in (await session.execute(select(Agent).where(Agent.id.in_(agent_ids)))).scalars().all()
            }
        member_rows = []
        for m in members:
            a = agents.get(m.agent_id)
            member_rows.append(
                {
                    "agent_id": m.agent_id,
                    "handle": a.handle if a else None,
                    "frozen_role": m.frozen_role.value,
                    "stance": m.stance,
                    "profile_version_id": m.profile_version_id,
                    "instruction_version_id": m.instruction_version_id,
                }
            )
        return RunOut(
            id=run.id,
            room_id=run.room_id,
            state=run.state,
            phase=run.phase,
            round=run.round,
            config_snapshot=run.config_snapshot,
            budget=run.budget,
            spent=run.spent,
            reserved=run.reserved,
            uncertain=run.uncertain,
            started_at=run.started_at,
            stop_reason=run.stop_reason,
            members=member_rows,
        )


@router.get("/api/runs/{run_id}/summary")
async def run_summary(run_id: str, request: Request) -> Any:
    """§16.2/§19.2 run summary: resources, failures, GPU, outcome.

    404 unknown run; 200 for ANY run state — the summary is a live
    monitoring view (`final: false` while the run is non-terminal, numbers
    still accruing; the §17.2 budget bars read spent/reserved/remaining
    straight from it). GPU block (§19.2): peaks, mean power with sampling
    coverage, throttle events, thermal holds, tool calls/failures, invalid
    outputs, and interrupted/uncertain usage — measured from rows, missing
    coverage reported as `available: false`, never fabricated.
    """
    from agora.db.models import ActionOutcome, Activation, GlobalAuditEvent, GpuSample, ModelCall
    from agora.llm.gpu_guard import gpu_summary
    from agora.services.mutations import SYSTEM_STATE_ID

    async with session_scope(request.app.state.session_factory) as session:
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one_or_none()
        if run is None:
            raise _not_found("run")
        # §16.2 purpose "Resources, failures, GPU, outcome": the aggregation
        # reads from current rows and works for ANY state, so the summary is
        # a LIVE monitoring view — no terminal-only 503. `final` marks
        # whether the run reached a terminal state (true) or the numbers are
        # still accruing (false); the GPU window already runs
        # started_at -> now().
        final = run.state in (RunState.completed, RunState.failed)
        activation_ids = (
            (await session.execute(select(Activation.id).where(Activation.run_id == run.id))).scalars().all()
        )
        calls: list[Any] = []
        for activation_id in activation_ids:
            calls.extend(
                (
                    await session.execute(
                        select(ModelCall).where(ModelCall.logical_key.like(f"act:{activation_id}:%"))
                    )
                )
                .scalars()
                .all()
            )
        outcomes = (
            (
                await session.execute(
                    select(ActionOutcome).where(ActionOutcome.activation_id.in_(activation_ids))
                )
            )
            .scalars()
            .all()
        )
        since = run.started_at if run.started_at is not None else datetime.now(UTC)
        end = run.ended_at if run.ended_at is not None else datetime.now(UTC)
        gpu_rows = (
            (
                await session.execute(
                    select(GpuSample).where(GpuSample.timestamp >= since, GpuSample.timestamp <= end)
                )
            )
            .scalars()
            .all()
        )
        hold_events = (
            (
                await session.execute(
                    select(GlobalAuditEvent)
                    .where(GlobalAuditEvent.event_type.in_(("gpu.thermal_hold", "gpu.thermal_resume")))
                    .where(GlobalAuditEvent.created_at >= since, GlobalAuditEvent.created_at <= end)
                )
            )
            .scalars()
            .all()
        )
        system = (
            (await session.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID)))
            .scalars()
            .first()
        )

    outcomes_counter: dict[str, int] = {}
    for call in calls:
        key = call.outcome.value if hasattr(call.outcome, "value") else str(call.outcome)
        outcomes_counter[key] = outcomes_counter.get(key, 0) + 1
    rows = [
        {
            "timestamp": r.timestamp,
            "available": r.available,
            "temperature": r.temperature,
            "used_memory": r.used_memory,
            "power": r.power,
            "throttle_reasons": r.throttle_reasons,
        }
        for r in gpu_rows
    ]
    gpu = gpu_summary(rows, expected_interval_s=2.0)
    gpu["thermal_holds"] = [
        {
            "timestamp": e.created_at.isoformat()
            if hasattr(e.created_at, "isoformat")
            else str(e.created_at),
            "transition": "hold" if e.event_type == "gpu.thermal_hold" else "resume",
        }
        for e in hold_events
    ]
    return {
        "run_id": run.id,
        "room_id": run.room_id,
        "final": final,
        "state": run.state.value if hasattr(run.state, "value") else str(run.state),
        "phase": run.phase,
        "stop_reason": run.stop_reason,
        "started_at": run.started_at.isoformat() if run.started_at is not None else None,
        "ended_at": run.ended_at.isoformat() if run.ended_at is not None else None,
        "budget": run.budget,
        "spent": run.spent,
        "reserved": run.reserved,
        "attempts": {"total": len(calls), "outcomes": outcomes_counter},
        "tools": {
            "accepted": sum(1 for o in outcomes if o.state == "accepted"),
            "rejected": sum(1 for o in outcomes if o.state == "rejected"),
        },
        "gpu": gpu,
        "thermal_hold_active": bool(system.thermal_hold) if system is not None else False,
        "interrupted_usage": {
            "interrupted_or_cancelled": outcomes_counter.get("interrupted", 0)
            + outcomes_counter.get("cancelled", 0),
            "timeout": outcomes_counter.get("timeout", 0),
            "http_error": outcomes_counter.get("http_error", 0),
            "invalid_output": outcomes_counter.get("invalid_output", 0),
            "ok": outcomes_counter.get("ok", 0),
            "uncertain_budget": run.uncertain or {},
        },
    }


@router.get("/api/runs/{run_id}/synthesis")
async def run_synthesis(run_id: str, request: Request) -> Any:
    """§18.1: the run's persisted closure (deterministic gap report).

    404 unknown run; 503 `resource_unavailable` while the run has not
    reached a terminal phase (no closure yet — the T2.2 pending contract,
    now load-bearing); 200 with the closure once the phase-exit driver
    (T4.6) has persisted it (§16.2: closure is ALSO a room event — this is
    the read surface for the Notebook)."""
    async with session_scope(request.app.state.session_factory) as session:
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one_or_none()
        if run is None:
            raise _not_found("run")
        closure = (
            await session.execute(select(RunClosure).where(RunClosure.run_id == run_id))
        ).scalar_one_or_none()
        if closure is None:
            raise common.unavailable_http("run synthesis (run has not reached a terminal phase)")
        return {
            "run_id": run.id,
            "room_id": run.room_id,
            "phase": closure.phase,
            "stop_reason": closure.stop_reason,
            "partial": closure.partial,
            "report": closure.report,
            "created_at": closure.created_at,
        }


# --- T4.3: forum reads (spec §16.2) --------------------------------------------


def _thread_out(t: Any, post_count: int) -> dict[str, Any]:
    created = t.created_at
    return {
        "id": t.id,
        "room_id": t.room_id,
        "run_id": t.run_id,
        "title": t.title,
        "creator": t.creator,
        "post_count": post_count,
        "created_at": created.isoformat() if hasattr(created, "isoformat") else str(created),
    }


def _post_out(p: Any, citations: list[dict[str, Any]]) -> dict[str, Any]:
    created = p.created_at
    return {
        "id": p.id,
        "thread_id": p.thread_id,
        "room_id": p.room_id,
        "run_id": p.run_id,
        "author": p.author,
        "kind": p.kind.value if hasattr(p.kind, "value") else str(p.kind),
        "body": p.body,
        "reply_target": p.reply_target,
        "visibility": p.visibility.value if hasattr(p.visibility, "value") else str(p.visibility),
        "citations": citations,
        "created_at": created.isoformat() if hasattr(created, "isoformat") else str(created),
    }


@router.get("/api/rooms/{room_id}/threads")
async def list_threads(room_id: str, request: Request) -> Any:
    """Thread list for a room (§16.2), ordered oldest→newest with post counts."""
    async with session_scope(request.app.state.session_factory) as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one_or_none()
        if room is None:
            raise _not_found("room")
        counts = dict(
            (
                await session.execute(
                    select(Post.thread_id, func.count(Post.id))
                    .where(Post.room_id == room_id, Post.thread_id.is_not(None))
                    .group_by(Post.thread_id)
                )
            ).all()
        )
        threads = (
            (
                await session.execute(
                    select(Thread).where(Thread.room_id == room_id).order_by(Thread.created_at)
                )
            )
            .scalars()
            .all()
        )
        rows = [_thread_out(t, counts.get(t.id, 0)) for t in threads]
    return {"room_id": room_id, "threads": rows}


@router.get("/api/threads/{thread_id}/posts")
async def list_posts(thread_id: str, request: Request, cursor: str | None = None, limit: int = 50) -> Any:
    """Paginated visible-to-operator posts for a thread (§16.2).

    Cursor is an opaque post id (the row AFTER which to resume); omit it for
    the first page. `next_cursor` is the last returned id; `has_more` flags a
    further page. Pagination defaults to 50, maximum 500 (§16.2)."""
    if limit < 1:
        raise common.validation_http("limit must be >= 1")
    limit = min(limit, 500)
    async with session_scope(request.app.state.session_factory) as session:
        thread = (await session.execute(select(Thread).where(Thread.id == thread_id))).scalar_one_or_none()
        if thread is None:
            raise _not_found("thread")
        q = select(Post).where(Post.thread_id == thread_id).order_by(Post.created_at, Post.id)
        if cursor:
            anchor = (await session.execute(select(Post).where(Post.id == cursor))).scalars().first()
            if anchor is not None:
                q = q.where(
                    (Post.created_at > anchor.created_at)
                    | ((Post.created_at == anchor.created_at) & (Post.id > anchor.id))
                )
        posts = (await session.execute(q.limit(limit + 1))).scalars().all()
    has_more = len(posts) > limit
    posts = posts[:limit]
    out: list[dict[str, Any]] = []
    for p in posts:
        # Citations are attached in T5.6; render whatever rows exist (empty
        # today) so the forum UI has a stable shape from the start.
        cits: list[dict[str, Any]] = []
        for c in (
            (await session.execute(select(PostCitation).where(PostCitation.post_id == p.id))).scalars().all()
        ):
            cits.append(
                {
                    "id": c.id,
                    "passage_id": c.passage_id,
                    "quote": c.quote,
                    "verification_mode": c.verification_mode,
                    "verification_version": c.verification_version,
                }
            )
        out.append(_post_out(p, cits))
    return {
        "thread_id": thread_id,
        "room_id": thread.room_id,
        "posts": out,
        "next_cursor": out[-1]["id"] if out else None,
        "has_more": has_more,
    }


# --- T2.3: snapshot reads, event replay, SSE stream (spec §16.3) -----------------

STREAM_PAGE = 50  # bounded replay page size (pagination default, §16.2)
STREAM_HEARTBEAT_S = 15.0  # spec §16.3 step 7: heartbeat every 15s


def _event_out(e: Any) -> dict[str, Any]:
    """Wire shape of one event (§16.3: `room_seq` + `event_type` carry the
    client's dedup/order state; the rest is the authoritative envelope)."""
    created = e.created_at
    return {
        "id": e.id,
        "room_seq": e.room_seq,
        "event_type": e.event_type,
        "actor_type": e.actor_type,
        "actor_id": e.actor_id,
        "run_id": e.run_id,
        "activation_id": e.activation_id,
        "schema_version": e.schema_version,
        "causation_id": e.causation_id,
        "correlation_id": e.correlation_id,
        "payload": e.payload,
        "created_at": created.isoformat() if hasattr(created, "isoformat") else str(created),
    }


def _sse_frame(seq: int, event_type: str, data: dict[str, Any]) -> str:
    """One SSE frame: `id` = last-event ID (room-local seq), `event` = the
    named event type, `data` = the envelope (§16.3 wire format)."""
    return f"id: {seq}\nevent: {event_type}\ndata: {json.dumps(data, separators=(',', ':'))}\n\n"


def _resolve_stream_cursor(request: Request, room_id: str, last_seq: int) -> int:
    """Spec §16.3 step 2-3: `Last-Event-ID` takes precedence over `after_seq`;
    default is the current sequence (live-only). Malformed, negative, or
    future cursors are rejected explicitly (422)."""
    last_event_id = request.headers.get("Last-Event-ID")
    raw = last_event_id if last_event_id is not None else request.query_params.get("after_seq")
    if raw is None or raw == "":
        return last_seq  # live-only default (step 2)
    try:
        cursor = int(str(raw))
    except ValueError:
        raise common.validation_http("malformed stream cursor", details={"cursor": str(raw)}) from None
    if cursor < 0:
        raise common.validation_http("negative stream cursor", details={"cursor": cursor})
    if cursor > last_seq:
        raise common.validation_http(
            "stream cursor is in the future", details={"cursor": cursor, "last_seq": last_seq}
        )
    return cursor


@router.get("/api/rooms/{room_id}/events")
async def room_events(room_id: str, request: Request, after_seq: int = 0, limit: int = 50) -> Any:
    """Bounded event replay (§16.3 step 4 / §16.2). Pagination defaults to
    50, maximum 500; `next_after_seq` is the opaque continuation cursor."""
    if after_seq < 0:
        raise common.validation_http("negative after_seq")
    if limit < 1:
        raise common.validation_http("limit must be >= 1")
    limit = min(limit, 500)
    async with session_scope(request.app.state.session_factory) as session:
        r = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one_or_none()
        if r is None:
            raise not_found("room")
        rows = (
            (
                await session.execute(
                    select(Event)
                    .where(Event.room_id == room_id, Event.room_seq > after_seq)
                    .order_by(Event.room_seq)
                    .limit(limit + 1)
                )
            )
            .scalars()
            .all()
        )
    has_more = len(rows) > limit
    rows = rows[:limit]
    return {
        "room_id": room_id,
        "events": [_event_out(e) for e in rows],
        "next_after_seq": rows[-1].room_seq if rows else after_seq,
        "has_more": has_more,
    }


@router.get("/api/rooms/{room_id}/stream")
async def room_stream(room_id: str, request: Request) -> Any:
    """SSE room stream implementing the §16.3 server algorithm:
    1. register the room subscription before catch-up begins;
    2. cursor: Last-Event-ID > after_seq > current sequence (live-only);
    3. reject malformed/negative/future cursors;
    4. replay ordered events in bounded pages;
    5. on notification, re-query after the last sent sequence (never trust
       notification ordering);
    6. poll periodically (the 15s heartbeat tick re-queries the table);
    7. heartbeat every 15s; buffering disabled via X-Accel-Buffering;
    8. bounded queues — a queue-overflow hint ends the stream;
    9. unregister on disconnect (finally block).
    """
    factory = request.app.state.session_factory
    broadcaster = request.app.state.broadcaster
    async with session_scope(factory) as session:
        r = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one_or_none()
        if r is None:
            raise not_found("room")
        last_seq = r.last_seq
    cursor = _resolve_stream_cursor(request, room_id, last_seq)

    async def generate() -> AsyncIterator[str]:
        sub = await broadcaster.register(room_id)  # step 1: subscribe first
        queue = sub.q
        cur = cursor  # local cursor; `cursor` is the resolved starting seq
        try:
            # step 4: bounded ordered catch-up pages.
            while True:
                rows = await _replay_page(factory, room_id, cur, STREAM_PAGE)
                if not rows:
                    break
                for e in rows:
                    yield _sse_frame(e.room_seq, e.event_type, _event_out(e))
                cur = rows[-1].room_seq
                if len(rows) < STREAM_PAGE:
                    break
            # live loop: hint-driven (step 5) + heartbeat poll (steps 6-7).
            while True:
                # step 8: a full-queue overflow ends the stream (cursor recovery).
                if sub.drop:
                    return
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=STREAM_HEARTBEAT_S)
                except TimeoutError:
                    # step 7 heartbeat + step 6 authoritative poll re-query.
                    yield ": heartbeat\n\n"
                    rows = await _replay_page(factory, room_id, cur, STREAM_PAGE)
                    for e in rows:
                        yield _sse_frame(e.room_seq, e.event_type, _event_out(e))
                    if rows:
                        cur = rows[-1].room_seq
                    continue
                # step 5: hint consumed -> re-query after the last sent seq
                # (never trust notification ordering).
                if msg == "__disconnect__":
                    return
                rows = await _replay_page(factory, room_id, cur, STREAM_PAGE)
                for e in rows:
                    yield _sse_frame(e.room_seq, e.event_type, _event_out(e))
                if rows:
                    cur = rows[-1].room_seq
        finally:
            await broadcaster.unregister(room_id, sub)  # step 9

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


async def _replay_page(factory: Any, room_id: str, after_seq: int, limit: int) -> list[Any]:
    """One authoritative ordered page from the event table (T-SSE replay)."""
    async with session_scope(factory) as session:
        rows = (
            (
                await session.execute(
                    select(Event)
                    .where(Event.room_id == room_id, Event.room_seq > after_seq)
                    .order_by(Event.room_seq)
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
    return list(rows)
