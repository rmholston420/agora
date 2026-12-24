"""Native debate launch: gate chain + launch registry.

Design: docs/research/operator-debate-launch-design-2026-12-23.md.
The pure validation (`validate_launch`) runs the fail-closed gates in
order against injected preflight/backlog results; the spawn step is
injectable so tests never touch :8090 or a child process. The
ADR-0084 stop-on-disconnect policy becomes a supervisor decision
(`disconnect_action`): detached launches survive, attached ones are
cancelled.
"""

from __future__ import annotations

import hashlib
import re
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

# Motion ids are interpolated into filesystem paths (driver inputs, out
# dirs). Only slug-safe ids may reach a path — no separators, no "..".
MOTION_SLUG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")

ARMS = ("default", "independent_briefs", "single_agent", "deep")
MAX_BRIEF_CHARS = 8000
ARM_CEILINGS = {  # (wall_seconds, max_activations, max_tokens)
    "default": (10800, 100, 5_000_000),
    "independent_briefs": (10800, 100, 5_000_000),
    "single_agent": (10800, 100, 5_000_000),
    "deep": (25200, 200, 8_000_000),
}


@dataclass(frozen=True)
class LaunchRequest:
    motion: str
    motion_text: str
    arm: str
    profile_version_id: str
    seat_enforce: bool = True
    auditor_brief: str | None = None
    wall_seconds: int | None = None
    max_activations: int | None = None
    max_tokens: int | None = None
    detached: bool = False
    prompt_only_ok: bool = False
    out_dir: str = "ops/research/adjudications"


@dataclass
class LaunchRecord:
    launch_id: str
    request: LaunchRequest
    auditor_brief_sha256: str | None
    ceilings: tuple[int, int, int]
    status: str = "launched"  # launched | stopping | stopped | completed | failed | stop_failed
    child_pid: int | None = None
    exit_code: int | None = None


@dataclass
class LaunchRegistry:
    records: dict[str, LaunchRecord] = field(default_factory=dict)

    def register(self, record: LaunchRecord) -> None:
        self.records[record.launch_id] = record

    def get(self, launch_id: str) -> LaunchRecord | None:
        return self.records.get(launch_id)


class GateFailure(Exception):
    """Raised by validate_launch; `gate` names the failing check."""

    def __init__(self, gate: str, detail: str) -> None:
        super().__init__(f"{gate}: {detail}")
        self.gate = gate
        self.detail = detail


def brief_sha256(brief: str) -> str:
    """Hash over the .strip()-ed text, matching debate_arms.load_auditor_brief."""
    return hashlib.sha256(brief.strip().encode()).hexdigest()


def resolve_ceilings(request: LaunchRequest) -> tuple[int, int, int]:
    default = ARM_CEILINGS[request.arm]
    return (
        request.wall_seconds or default[0],
        request.max_activations or default[1],
        request.max_tokens or default[2],
    )


def validate_launch(
    request: LaunchRequest,
    *,
    preflight: Mapping[str, Any] | None,
    backlog: Mapping[str, Any] | None,
    pvid_usable: bool,
) -> LaunchRecord:
    """Fail-closed gate chain. Returns a LaunchRecord on success."""
    if request.arm not in ARMS:
        raise GateFailure("arm", f"unknown arm {request.arm!r}")
    if not request.motion or not request.motion_text.strip():
        raise GateFailure("motion", "motion id and motion_text required")
    if not MOTION_SLUG.match(request.motion):
        raise GateFailure("motion", "motion id must be slug-safe (letters, digits, . _ -)")
    if not pvid_usable:
        raise GateFailure("profile_version", "PVID missing or profile not usable")
    if not preflight or not preflight.get("ok"):
        raise GateFailure("preflight", "native preflight not ok")
    if not backlog or not backlog.get("ready_for_burn"):
        raise GateFailure("backlog", "backlog not ready_for_burn")
    if not request.seat_enforce and not request.prompt_only_ok:
        raise GateFailure("seat_enforce", "seat_enforce=false requires prompt_only_ok=true")
    if request.auditor_brief is not None:
        if not request.seat_enforce:
            raise GateFailure("auditor_brief", "brief renders only inside a bound seat")
        if not request.auditor_brief.strip():
            raise GateFailure("auditor_brief", "brief is empty")
        if len(request.auditor_brief) > MAX_BRIEF_CHARS:
            raise GateFailure("auditor_brief", f"brief exceeds {MAX_BRIEF_CHARS} chars")
    ceilings = resolve_ceilings(request)
    bounds = ARM_CEILINGS[request.arm]
    if any(c > b for c, b in zip(ceilings, bounds, strict=True)):
        raise GateFailure("ceilings", f"{ceilings} exceeds arm bounds {bounds}")
    return LaunchRecord(
        # Unique per launch: identical motion+arm requests must not
        # overwrite each other in the registry (A05 partial — durable
        # idempotency receipts remain Stage-2 work).
        launch_id=f"{request.motion}-{request.arm}-{uuid.uuid4().hex[:8]}",
        request=request,
        auditor_brief_sha256=(brief_sha256(request.auditor_brief) if request.auditor_brief else None),
        ceilings=ceilings,
    )


def disconnect_action(detached: bool) -> str:
    """ADR-0084: attached launches cancel on disconnect; detached survive."""
    return "survive" if detached else "cancel"


def launch(
    request: LaunchRequest,
    *,
    registry: LaunchRegistry,
    spawn: Callable[[LaunchRequest, tuple[int, int, int]], int],
    **gate_kwargs: Any,
) -> LaunchRecord:
    """Validate, then spawn via the injected `spawn` (tests use a fake)."""
    record = validate_launch(request, **gate_kwargs)
    record.child_pid = spawn(request, record.ceilings)
    registry.register(record)
    return record
