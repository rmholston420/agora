"""T-SDX-50 soak activation (2026-11-30): re-create the seeded room's forum run.

Why this shape (not ForumSessionService.create_session):
  * create_session freezes soc.default_policy() (3600s / 50k tokens /
    12 activations) regardless of the room's policy version (the
    ForumPolicyVersion model is catalog-ready but _policy_snapshot never
    loads it) — a 50k-token ceiling would close the session after 1-2
    live activations. NOT a 2h soak.
  * The preflight-approved + proven shape is the seed's direct-DB run:
    state=active, phase='FORUM', kind='forum_session', budget={} ->
    sections-11.5 defaults (7200s active wall / 2M tokens / 200 activations),
    started_at=NULL (wall accrues when live work begins). 25 activations
    already ran clean on this exact shape during the S6 walkthrough.
  * The seed's ONE omission: room.active_run_id was never wired, which is
    exactly why reconcile-detached closed the run at 11:22 EST. This script
    wires room.active_run_id + status=running + last_session_run_id in the
    same commit, so reconcile never touches it again.
  * The social scheduler (SOC-5, bounded FORUM) is the consumer: it requires
    room.active_run_id -> run.kind=forum_session + state=active (no phase
    check). The legacy OpenForumScheduler requires phase='OPEN_FORUM' and
    therefore skips this run — no double-driving.
The operator nudge (first attention intent -> scheduled wakes ->
activations, the proven f7 path) is issued via the API after this verifies.
"""
from __future__ import annotations

import asyncio
import json
import re
import sys
import uuid
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = Path(__file__).resolve().parent
ROOM = "01a21cda-9294-7465-86b0-fbb37b296df8"


def _env_file_values() -> dict[str, str]:
    txt = open(REPO_ROOT / ".env.local").read()
    out = {}
    for line in txt.splitlines():
        m = re.match(r"^([A-Z_]+)=(.*)$", line.strip())
        if m and not line.strip().startswith("#"):
            out[m.group(1)] = m.group(2).strip()
    return out


ENV = _env_file_values()

sys.path.insert(0, str(REPO_ROOT / "backend" / "src"))
from agora.settings import AgoraSettings  # type: ignore
from agora.db.session import make_engine, make_session_factory  # type: ignore
from agora.db.models import Agent, Room, RoomMember, Run, RunMember  # type: ignore
from agora.core import social as soc  # type: ignore
from sqlalchemy import select  # type: ignore


async def main() -> None:
    settings = AgoraSettings(  # type: ignore[call-overload]
        _env_file=None,
        AGORA_ENV="dev",
        AGORA_MODEL_FAKE=True,
        AGORA_MODEL_BASE_URL="http://127.0.0.1:9/v1",
        AGORA_OPERATOR_TOKEN=ENV["AGORA_OPERATOR_TOKEN"],
        AGORA_DATABASE_URL=ENV["AGORA_DATABASE_URL"],
        AGORA_ALLOWED_HOSTS="127.0.0.1:8400",
        AGORA_ALLOWED_ORIGINS="http://127.0.0.1:8400",
        AGORA_SOC_FORUM_ENABLED=True,
        AGORA_SOC_HYBRID_ENABLED=True,
        AGORA_FEATURE_SOCIAL_DYNAMICS=True,
    )
    engine = make_engine(settings)
    sf = make_session_factory(engine)

    run_id = uuid.uuid4().hex
    async with sf() as s:
        room = (await s.execute(select(Room).where(Room.id == ROOM).with_for_update())).scalar_one()
        # run shape: state=active, phase='FORUM', kind='forum_session'.
        # BUDGET MUST BE EXPLICIT (the 2026-12-01 lesson): core/budget_scopes.scope_ceilings
        # reads the SESSION scope ceilings STRAIGHT from run.budget with a 0
        # default — there is NO §11.5 fallback. budget={} mints a zero-ceiling
        # session scope, the worker's first activation is budget-denied
        # (budget.scope_exhausted), the session closes, the room re-pauses.
        # §11.5 defaults (2M/200) EXHAUSTED in ~40s under the fake-model dev
        # worker during the full e2e suite (16 activations in a minute), so the
        # worker's session driver re-paused the room mid-test. Use an
        # effectively-unlimited session ceiling so the shared worker cannot
        # starve the test's precondition window.
        run = Run(
            id=run_id,
            room_id=ROOM,
            state="active",
            phase="FORUM",
            kind="forum_session",
            config_snapshot={},
            budget={"max_tokens": 999_999_999, "max_activations": 99_999, "max_tool_calls": 99_999},
            # started_at stays NULL: active-wall accrues when live work
            # begins (preflight-approved; matches the original seed run).
        )
        s.add(run)
        await s.flush()  # insert the Run FIRST (FK target), then wire the room

        # ELECTIONATE (the 2026-12-01 lesson, round 2): open_ballot snapshots
        # the eligible electorate from RunMember rows (SOC 10.2) — a session
        # with ZERO run_members denies QUORUM_INFEASIBLE (HTTP 403) so no
        # ballot opens and the t50 chain breaks at openBallot. Mirror
        # ForumSessionService.create_session exactly: one RunMember per
        # room_member, participation = participant + default permissions
        # (all but USE_WEB), frozen role/stance from the room membership.
        members = list(
            (await s.execute(select(RoomMember).where(RoomMember.room_id == room.id))).scalars()
        )
        agent_rows = (
            await s.execute(select(Agent).where(Agent.id.in_([m.agent_id for m in members])))
        ).scalars()
        agents = {a.id: a for a in agent_rows}
        participation = {
            "role": soc.ForumRole.PARTICIPANT.value,
            "permissions": sorted(f.value for f in soc.PARTICIPANT_DEFAULT_PERMISSIONS),
        }
        for m in members:
            agent = agents.get(m.agent_id)
            if agent is None or not agent.enabled:
                continue
            s.add(
                RunMember(
                    run_id=run.id,
                    agent_id=m.agent_id,
                    frozen_role=m.protocol_role,
                    instruction_version_id=agent.current_instruction_version,
                    profile_version_id=agent.current_profile_version,
                    tool_permissions={},
                    stance=m.initial_stance,
                    forum_participation=participation,
                )
            )
        if len(members) < 3:
            raise RuntimeError(
                f"reseed needs >=3 eligible room members for a feasible ballot "
                f"(got {len(members)})"
            )
        # the wiring the seed missed — same transaction:
        room.active_run_id = run_id
        room.last_session_run_id = run_id
        room.status = "running"
        await s.commit()
        print("run created:", run_id)

    # verify every wiring point the schedulers depend on
    async with sf() as s:
        room = (await s.execute(select(Room).where(Room.id == ROOM))).scalar_one()
        run = (await s.execute(select(Run).where(Run.id == run_id))).scalar_one()
        print("room:", room.mode.value, room.status.value, "active_run_id", room.active_run_id)
        print("run:", run.state.value, run.phase, run.kind, "budget", run.budget)
        # the column maps to str (the 2026-12-01 spurious AssertionError —
        # the reseed itself had succeeded; compare as normalized strings):
        assert str(room.active_run_id) == run_id
        assert room.status.value == "running"
        assert run.state.value == "active"
        assert run.kind == "forum_session"
    open(OUT_DIR / "t50-reseed-run.json", "w").write(
        json.dumps({"room_id": ROOM, "run_id": run_id})
    )
    print("OK — t50-reseed-run.json written; soak window arms on first live activation")
    await engine.dispose()


asyncio.run(main())
