"""Operator preflight: native, read-only transport checks (ADR-0041 §21.5).

``GET /api/operator/preflight?pvid=<seat PVID>[&worker_url=<worker base URL>]``

Mirrors the two DB-only gates of ``ops/research/preflight.py`` so a burn
driver stops shelling out to a script against the packaged postgres. The
default ``worker_url`` is this process's ``AGORA_MODEL_BASE_URL``; pass the
worker's explicitly when API and worker are configured differently (the
Motion 21B lesson: the check only bites when the two are compared).

Read-only and idempotent: always HTTP 200 with ``{"ok": ...}`` — callers
gate on the body, not the status. Authenticated by the auth+CSRF middleware
(operator bearer or session cookie), like every other router.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from contextlib import suppress
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from agora.db.session import session_scope
from agora.services import (
    operator_backlog,
    operator_debate,
    operator_drain,
    operator_preflight,
)

router = APIRouter(tags=["operator"])


class DrainRequest(BaseModel):
    """Fail-closed: dry_run defaults True; mutation needs dry_run=False
    AND confirm=True. Budget reset is opt-in."""

    dry_run: bool = True
    confirm: bool = False
    fail_queued_activations: bool = True
    consume_open_wakes: bool = True
    reset_today_budgets: bool = False
    max_rows: int = Field(default=operator_drain.DEFAULT_MAX_ROWS, ge=1)


@router.get("/api/operator/preflight")
async def preflight(request: Request, pvid: str, worker_url: str | None = None) -> Any:
    """Transport preflight for a seat PVID against a worker base URL."""
    if not pvid.strip():
        return {"ok": False, "pvid": pvid, "checks": []}
    effective = worker_url or request.app.state.settings.AGORA_MODEL_BASE_URL
    async with session_scope(request.app.state.session_factory) as session:
        return await operator_preflight.run_transport_preflight(session, pvid=pvid, worker_url=effective)


@router.get("/api/operator/backlog")
async def backlog(request: Request) -> Any:
    """Drain pre-check: queued/running activations, open wake_items,
    nonterminal runs, and today's global_social spend. Read-only."""
    async with session_scope(request.app.state.session_factory) as session:
        return await operator_backlog.fetch_backlog(session)


@router.post("/api/operator/drain")
async def drain(request: Request, body: DrainRequest) -> Any:
    """Drain queued activations / open wake_items / (opt-in) today's
    global_social spend. Dry-run by default; 400 without confirm, 409
    when a live run or oversized count refuses."""
    if not body.dry_run and not body.confirm:
        raise HTTPException(
            status_code=400, detail="mutation requires confirm=true (dry_run defaults to true)"
        )
    opts = operator_drain.DrainOptions(
        dry_run=body.dry_run,
        fail_queued_activations=body.fail_queued_activations,
        consume_open_wakes=body.consume_open_wakes,
        reset_today_budgets=body.reset_today_budgets,
        max_rows=body.max_rows,
    )
    async with session_scope(request.app.state.session_factory) as session:
        result = await operator_drain.drain(session, opts=opts)
    if result["refusals"]:
        raise HTTPException(status_code=409, detail=result)
    return result


class DebateRequest(BaseModel):
    """Native debate launch (docs/research/operator-debate-launch-design-2026-12-23.md).
    Fail-closed: gates run in order; any failure is 409, no driver spawn."""

    motion: str
    motion_text: str
    arm: str
    profile_version_id: str
    seat_enforce: bool = True
    auditor_brief: str | None = None
    wall_seconds: int | None = Field(default=None, ge=1)
    max_activations: int | None = Field(default=None, ge=1)
    max_tokens: int | None = Field(default=None, ge=1)
    detached: bool = False
    prompt_only_ok: bool = False
    out_dir: str = "ops/research/adjudications"


_LAUNCHES = operator_debate.LaunchRegistry()
_SPAWN_LOG_PATHS: dict[int, str] = {}


def _write_if_set(path: str, content: str | None) -> None:
    if content is not None:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)


def _spawn_debate_driver(request: operator_debate.LaunchRequest, ceilings: tuple[int, int, int]) -> int:
    """Spawn the debate driver detached (ADR-0084 policy enforced by supervisor).

    Files live in a server-generated per-launch directory (mkdtemp) —
    client-supplied paths are never used. Driver stdout/stderr go to a
    retained log artifact instead of DEVNULL."""
    import tempfile

    launch_dir = tempfile.mkdtemp(prefix=f"agora-{request.motion}-{request.arm}-")
    motion_path = os.path.join(launch_dir, "motion.md")
    brief_path = os.path.join(launch_dir, "brief.md")
    log_path = os.path.join(launch_dir, "driver.log")
    _write_if_set(motion_path, request.motion_text)
    _write_if_set(brief_path, request.auditor_brief)
    env = dict(os.environ)
    env.update(
        {
            "AGORA_DEBATE_MOTION": request.motion,
            "AGORA_DEBATE_MOTION_PATH": motion_path,
            "AGORA_DEBATE_OUT": launch_dir,
            "AGORA_DEBATE_ARM": request.arm,
            "AGORA_DEBATE_PROFILE_VERSION_ID": request.profile_version_id,
            "AGORA_DEBATE_SESSION_WALL_S": str(ceilings[0]),
            "AGORA_DEBATE_SESSION_ACTIVATIONS": str(ceilings[1]),
            "AGORA_DEBATE_SESSION_TOKENS": str(ceilings[2]),
        }
    )
    if request.arm == "deep":
        # The deep arm reads DEEP_* ceilings, not SESSION_* (see
        # debate_session._ceilings). Export both namespaces so the
        # accepted ceilings reach the driver for every arm.
        env.update(
            {
                "AGORA_DEBATE_DEEP_WALL_S": str(ceilings[0]),
                "AGORA_DEBATE_DEEP_ACTIVATIONS": str(ceilings[1]),
                "AGORA_DEBATE_DEEP_TOKENS": str(ceilings[2]),
            }
        )
    if request.seat_enforce:
        env["AGORA_DEBATE_SEAT_ENFORCE"] = "1"
    if request.auditor_brief:
        env["AGORA_DEBATE_AUDITOR_BRIEF_FILE"] = brief_path
    log_fh = open(log_path, "wb")  # noqa: SIM115 - handle outlives this frame (child writes)
    proc = subprocess.Popen(
        [sys.executable, "/tmp/debate_session.py"],
        env=env,
        start_new_session=True,
        stdout=log_fh,
        stderr=subprocess.STDOUT,
    )
    _SPAWN_LOG_PATHS[proc.pid] = log_path
    return proc.pid


def _kill_debate_driver(child_pid: int) -> None:
    """Kill the driver's process group (start_new_session => pid == pgid)."""
    os.killpg(child_pid, signal.SIGTERM)


@router.post("/api/operator/debate", status_code=202)
async def debate(request: Request, body: DebateRequest) -> Any:
    """Validate (preflight + backlog + PVID), then spawn the debate driver."""
    launch_request = operator_debate.LaunchRequest(
        motion=body.motion,
        motion_text=body.motion_text,
        arm=body.arm,
        profile_version_id=body.profile_version_id,
        seat_enforce=body.seat_enforce,
        auditor_brief=body.auditor_brief,
        wall_seconds=body.wall_seconds,
        max_activations=body.max_activations,
        max_tokens=body.max_tokens,
        detached=body.detached,
        prompt_only_ok=body.prompt_only_ok,
        out_dir=body.out_dir,
    )
    from sqlalchemy import func, select

    from agora.db.models import CapabilityReport

    worker_url = request.app.state.settings.AGORA_MODEL_BASE_URL
    async with session_scope(request.app.state.session_factory) as session:
        preflight = await operator_preflight.run_transport_preflight(
            session, pvid=body.profile_version_id, worker_url=worker_url
        )
        backlog = await operator_backlog.fetch_backlog(session)
        # Exact-PVID usability: the requested version itself must carry a
        # usable capability report. Row existence alone (the old check)
        # accepted never-tested versions.
        pvid_usable = bool(
            (
                await session.execute(
                    select(func.count())
                    .select_from(CapabilityReport)
                    .where(
                        CapabilityReport.profile_version_id == body.profile_version_id,
                        CapabilityReport.usable.is_(True),
                    )
                )
            ).scalar_one()
        )
    try:
        record = operator_debate.launch(
            launch_request,
            registry=_LAUNCHES,
            spawn=_spawn_debate_driver,
            preflight=preflight,
            backlog=backlog,
            pvid_usable=pvid_usable,
        )
    except operator_debate.GateFailure as exc:
        raise HTTPException(status_code=409, detail={"gate": exc.gate, "detail": exc.detail}) from exc
    return {
        "launch_id": record.launch_id,
        "motion": record.request.motion,
        "arm": record.request.arm,
        "profile_version_id": record.request.profile_version_id,
        "auditor_brief_sha256": record.auditor_brief_sha256,
        "ceilings": record.ceilings,
        "child_pid": record.child_pid,
    }


def _reap(record: operator_debate.LaunchRecord) -> bool:
    """Non-blocking reap of the driver child. Returns True when reaped;
    sets exit_code/status from the real exit status."""
    if record.child_pid is None:
        return True
    try:
        pid, status = os.waitpid(record.child_pid, os.WNOHANG)
    except ChildProcessError:
        # Already reaped (e.g. by a previous poll) — the child is gone.
        if record.status == "stopping":
            record.status = "stopped"
        return True
    if pid == 0:
        return False
    record.exit_code = os.waitstatus_to_exitcode(status)
    if record.status == "stopping":
        record.status = "stopped"
    elif record.status == "launched":
        record.status = "completed" if record.exit_code == 0 else "failed"
    return True


@router.get("/api/operator/debate/{launch_id}")
async def debate_status(launch_id: str) -> Any:
    record = _LAUNCHES.get(launch_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"unknown launch {launch_id}")
    if record.status in ("launched", "stopping"):
        _reap(record)
    return {
        "launch_id": record.launch_id,
        "status": record.status,
        "arm": record.request.arm,
        "ceilings": record.ceilings,
        "child_pid": record.child_pid,
        "exit_code": record.exit_code,
        "log_path": _SPAWN_LOG_PATHS.get(record.child_pid or -1),
        "auditor_brief_sha256": record.auditor_brief_sha256,
    }


@router.post("/api/operator/debate/{launch_id}/stop")
async def debate_stop(launch_id: str) -> Any:
    """Operator kill switch: terminate the driver's process group (ADR-0084
    stop-on-disconnect, on demand). Reports `stopped` only after the child
    is actually reaped; `stop_failed` if it survives the reap window."""
    record = _LAUNCHES.get(launch_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"unknown launch {launch_id}")
    if record.status != "launched":
        raise HTTPException(status_code=409, detail=f"launch already {record.status}")
    record.status = "stopping"
    if record.child_pid is not None:
        with suppress(ProcessLookupError):  # already gone; reap below
            _kill_debate_driver(record.child_pid)
        deadline = time.monotonic() + 3.0
        while not _reap(record) and time.monotonic() < deadline:
            time.sleep(0.05)
        if record.status == "stopping":
            record.status = "stop_failed"
    else:
        record.status = "stopped"
    return {"launch_id": record.launch_id, "status": record.status}
