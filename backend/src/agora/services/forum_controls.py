"""SOC 3.3 — forum-aware room controls (ADR-0061): stop / archive /
unarchive / resume-after-stop.

Each ``apply_*`` performs ONE transaction against the CALLER-OWNED session:
the §15 command layer wraps each in a
:class:`~agora.services.mutations.MutationRequest` (durable receipt + event +
idempotency). The eligibility matrix is the PURE
:func:`agora.core.social.control_eligibility` fed by
:func:`agora.core.social.forum_control_status` (the base ``rooms.status`` enum
has no ``archived``/``stopped`` values — those are SOC-derived states).

Semantics (SOC 3.3, spec §3.3):

* **Stop** (forum): closes the current session deterministically
  (``operator_stop`` reason — 0 model calls) and sets
  ``renewal_hold_reason=operator_stop``. The room becomes the DERIVED state
  ``stopped`` (``paused`` + the hold), which allows ``resume`` but NOT
  ``step``. Timer/scheduler ticks MUST NOT clear the hold.
* **Archive**: stops/fences the current session (``archived`` reason) and
  sets ``archived_at`` + ``renewal_hold_reason=archived``; all new agent
  actions are blocked while archived.
* **Unarchive**: leaves the room PAUSED with the renewal held
  (``operator_stop``) until an explicit operator resume — an unarchive never
  auto-resumes and never auto-renews.
* **Resume** (forum): the single entry point for resuming a forum room — a
  DERIVED-stopped room gets the persistent hold cleared (or the nonterminal
  session resumed on a fresh epoch); an ordinary pause behaves like the base
  resume. A cleared hold still requires the demand-driven policy checks
  before a new session is created (SOC-5 schedules; SOC-3: the operator calls
  :meth:`ForumSessionService.create_session` explicitly).
* **Failure**: :meth:`ForumSessionService.commit_failure` sets a persistent
  ``failure`` hold — no infinite restart loop.

The session close itself is :meth:`ForumSessionService._commit_close` — the
SOC 3.2 close work sharing one transaction with the control (a control
effect must not nest a second MutationService effect: the room row is
already locked by the command effect's canonical lock).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core import social as soc
from agora.core.errors import DomainError, ErrorCode
from agora.db.models import Room, RoomStatus, Run, RunState, SystemState, Thread
from agora.services.budgets import sync_pause_state
from agora.services.forum_sessions import (
    FORUM_SESSION_KIND,
    ForumSessionService,
)
from agora.services.mutations import SYSTEM_STATE_ID

#: §3.3 persistent hold values (mirror ``soc.RENEWAL_HOLD_REASONS``).
HOLD_OPERATOR_STOP = "operator_stop"
HOLD_ARCHIVED = "archived"


def _validation(message: str, details: dict[str, Any] | None = None) -> DomainError:
    return DomainError(ErrorCode.validation_error, message, details=details)


def _kill_in_progress() -> DomainError:
    return DomainError(ErrorCode.kill_in_progress, "a global kill is in progress")


async def _effective_status(session: AsyncSession, room: Room) -> str:
    """The SOC-derived control status for this room (SOC 3.3)."""
    return soc.forum_control_status(
        room_status=room.status.value,
        archived=room.archived_at is not None,
        renewal_hold_reason=room.renewal_hold_reason,
    )


async def _nonterminal_forum_session(session: AsyncSession, room: Room) -> Run | None:
    """The room's nonterminal forum session (None when there is none or it is
    already terminal)."""
    if room.active_run_id is None:
        return None
    run = (await session.execute(select(Run).where(Run.id == room.active_run_id))).scalar_one_or_none()
    if (
        run is not None
        and run.kind == FORUM_SESSION_KIND
        and run.state
        in (
            RunState.active,
            RunState.awaiting_operator,
        )
    ):
        return run
    return None


def _gate(control: str, status: str, *, nonterminal: bool) -> None:
    """Pure matrix gate (raises a stable validation error on denial)."""
    ok, _code = soc.control_eligibility(control, room_status=status, nonterminal_session_exists=nonterminal)
    if not ok:
        raise _validation(f"{control} is not allowed while the room is {status!r}")


async def apply_forum_stop(session: AsyncSession, room: Room) -> dict[str, Any]:
    """§3.3 Stop (forum-aware): close the current session with the
    ``operator_stop`` reason (0 model calls) and set the persistent renewal
    hold. The room becomes the derived ``stopped`` state (``paused`` + hold).
    Returns the outcome dict (the command layer puts it in the receipt +
    event payload)."""
    status = await _effective_status(session, room)
    run = await _nonterminal_forum_session(session, room)
    _gate("stop", status, nonterminal=run is not None)
    closed_run_id: str | None = None
    closed_summary_id: str | None = None
    model_calls = 0
    duration: float | None = None
    if run is not None:
        summary, model_calls, duration = await ForumSessionService._commit_close(
            session, run, room, "operator_stop"
        )
        closed_run_id = run.id
        closed_summary_id = summary.id
    room.status = RoomStatus.paused
    room.control_epoch += 1
    room.step_permit = None
    room.step_activation = None
    room.renewal_hold_reason = HOLD_OPERATOR_STOP
    await sync_pause_state(session, room, paused=True)
    await session.flush()
    return {
        "room_id": room.id,
        "status": "stopped",
        "renewal_hold_reason": HOLD_OPERATOR_STOP,
        "closed_session_run_id": closed_run_id,
        "closed_summary_id": closed_summary_id,
        "model_call_count": model_calls,
        "duration_seconds": duration,
        "control_epoch": room.control_epoch,
    }


async def apply_archive(session: AsyncSession, room: Room) -> dict[str, Any]:
    """§3.3 Archive: stop/fence the current session and set the archived state
    (``archived_at`` + ``renewal_hold_reason=archived``). All new agent
    actions are blocked while archived."""
    status = await _effective_status(session, room)
    run = await _nonterminal_forum_session(session, room)
    _gate("archive", status, nonterminal=run is not None)
    closed_run_id: str | None = None
    closed_summary_id: str | None = None
    model_calls = 0
    duration: float | None = None
    if run is not None:
        _summary, model_calls, duration = await ForumSessionService._commit_close(
            session, run, room, "archived"
        )
        closed_run_id = run.id
        closed_summary_id = _summary.id
    archived_at = datetime.now(UTC)
    room.archived_at = archived_at
    room.renewal_hold_reason = HOLD_ARCHIVED
    room.status = RoomStatus.paused
    room.control_epoch += 1
    room.step_permit = None
    room.step_activation = None
    room.active_run_id = None
    await sync_pause_state(session, room, paused=True)
    await session.flush()
    return {
        "room_id": room.id,
        "status": "archived",
        "archived_at": archived_at.isoformat(),
        "renewal_hold_reason": HOLD_ARCHIVED,
        "closed_session_run_id": closed_run_id,
        "closed_summary_id": closed_summary_id,
        "model_call_count": model_calls,
        "duration_seconds": duration,
        "control_epoch": room.control_epoch,
    }


async def apply_unarchive(session: AsyncSession, room: Room) -> dict[str, Any]:
    """§3.3 Unarchive: the room returns PAUSED with the renewal held
    (``operator_stop``) until an explicit operator resume. An unarchive never
    auto-resumes and never auto-renews; archiving a non-archived room is a
    stable validation error."""
    status = await _effective_status(session, room)
    if status != "archived":
        raise _validation(f"unarchive requires an archived room (room is {status!r})")
    room.archived_at = None
    # The hold stays — as operator_stop — so the derived status is
    # ``stopped`` (paused + held) until the operator explicitly resumes.
    room.renewal_hold_reason = HOLD_OPERATOR_STOP
    room.status = RoomStatus.paused
    room.control_epoch += 1
    room.step_permit = None
    room.step_activation = None
    await sync_pause_state(session, room, paused=True)
    await session.flush()
    return {
        "room_id": room.id,
        "status": "stopped",
        "renewal_hold_reason": HOLD_OPERATOR_STOP,
        "control_epoch": room.control_epoch,
    }


async def apply_forum_resume(session: AsyncSession, room: Room) -> dict[str, Any]:
    """§3.3 Resume (the single entry point for forum rooms): a derived
    ``stopped`` room either resumes its nonterminal session on a fresh epoch
    or CLEARS the persistent hold (a new bounded session is then demand-driven
    — never auto-created here); an ordinary pause behaves like the base
    resume. A global kill hold blocks resume (same fence as base resume)."""
    status = await _effective_status(session, room)
    run = await _nonterminal_forum_session(session, room)
    _gate("resume", status, nonterminal=run is not None)
    # §15 fence: a global kill hold blocks resume (base resume has the same).
    system = (
        await session.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID))
    ).scalar_one()
    if system.scheduling_hold:
        raise _kill_in_progress()
    resumed_run_id: str | None = None
    hold_cleared = False
    released_hold: str | None = None
    if status == "stopped" and room.renewal_hold_reason is not None:
        released_hold = room.renewal_hold_reason
        hold_cleared = True
        room.renewal_hold_reason = None
    if run is not None:
        # A nonterminal session: new activations use a fresh epoch (the fence
        # bumped it at close/stop; this marks the post-resume generation).
        room.control_epoch += 1
        room.status = RoomStatus.running
        resumed_run_id = run.id
        await sync_pause_state(session, room, paused=False)
    else:
        room.status = RoomStatus.running
        room.control_epoch += 1
        await sync_pause_state(session, room, paused=False)
    await session.flush()
    return {
        "room_id": room.id,
        "status": "running",
        "resumed_session_run_id": resumed_run_id,
        "hold_cleared": hold_cleared,
        "released_hold": released_hold,
        "control_epoch": room.control_epoch,
    }


async def forum_room_summary(session: AsyncSession, room: Room) -> dict[str, Any]:
    """Read-only §3.3 status for a forum room (SOC-10 surfaces it; kept here
    so the control semantics have a single source of truth). The derived
    status is the operator-facing state; counts are committed-record reads."""
    status = await _effective_status(session, room)
    run = await _nonterminal_forum_session(session, room)
    thread_count = (
        await session.execute(select(func.count()).select_from(Thread).where(Thread.room_id == room.id))
    ).scalar_one()
    return {
        "room_id": room.id,
        "mode": room.mode.value,
        "status": status,
        "base_status": room.status.value,
        "archived": room.archived_at is not None,
        "archived_at": room.archived_at.isoformat() if room.archived_at else None,
        "renewal_hold_reason": room.renewal_hold_reason,
        "active_session_run_id": run.id if run is not None else None,
        "last_session_run_id": room.last_session_run_id,
        "thread_count": int(thread_count),
    }
