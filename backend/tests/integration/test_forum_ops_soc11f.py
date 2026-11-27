"""SOC-11 (11f) — ops: global kill + thermal guard -> FORUM dispatch.

SEC-9 (global kill visible + persists the scheduling hold on a forum run) and
the T7.2 thermal guard, verified against the **forum** dispatch path — the
demand-driven wake->activation seam. The runtime ALREADY fails closed on the
shared system holds:

  * ``SocialAttentionScheduler.run_pass`` (``runtime/social_scheduler.py:184``)
    returns ``held=True`` at the pass level (before consuming any committed
    event) when ``scheduling_hold or thermal_hold``; a second per-intent check
    (``:247``) fences a hold committed mid-pass.
  * ``Scheduler.run_once`` (``runtime/scheduler.py:135`` + ``:182``) returns
    ``held=True`` at the pass level AND re-checks under the room lock, so a
    kill/thermal that commits between the pass check and the room claim still
    fences the forum's pending wake.
  * ``apply_global_kill`` (``services/mutations.py:980``) is ONE atomic
    transaction: the hold + kill generation are persisted FIRST, then every
    running/stepping room is paused with a control-epoch bump + a durable
    ``run.paused`` event (``cause=global_kill``).

This module verifies the forum-specific consequences (0 model calls, dev-DB,
fake mode):

* **SEC-9** — a global kill is visible from the operator surface (``/api/global/state``
  + a durable ``run.paused`` event on the room's feed), persists the scheduling
  hold on a forum run (the forum's pending wake->activation dispatch is fenced
  AND the forum room's resume is blocked), and an explicit clear-hold resumes
  forum dispatch (the pending wake becomes an activation).
* **thermal** — the T7.2 GPU thermal guard (``persist_sample`` hold/resume)
  fences the forum's dispatch while ``thermal_hold`` and releases it on resume.

The hold is GLOBAL + kind-agnostic (it reads ``system_state``, never
``run.kind``), so it fences a ``forum_session`` run by the same mechanism it
fences research/debate; this module proves the forum dispatch seam honors it.
The crash-during-kill half (T-KILL-1) is the real-SIGKILL fault test in
``test_forum_kill_soc11f`` (``make test-fault``).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import select, text

from agora.core.ids import new_id
from agora.db.models import (
    ActivationState,
    GpuSample,
    Room,
    RoomStatus,
)
from agora.db.session import make_engine, make_session_factory
from agora.llm.gpu_sampler import persist_sample
from agora.main import create_app
from agora.runtime.scheduler import Scheduler
from agora.runtime.social_scheduler import SocialAttentionScheduler
from agora.services.mutations import SYSTEM_STATE_ID

# Reuse the proven SOC-5 forum seed + settings (same dev DB, forum mode on).
from integration.test_forum_soc5 import (  # noqa: E402
    HOST,
    _activations,
    _create_forum_session,
    _emit_intent,
    _insert_thread_post,
    _scheduled_wakes,
    _three_member_room,
)
from integration.test_forum_soc5 import (
    TOKEN as _TOKEN,
)
from integration.test_forum_soc5 import (
    _settings as _forum_settings,
)

pytestmark = [pytest.mark.integration]


# --- fixtures ----------------------------------------------------------------


@pytest.fixture(scope="module")
def client():
    """Forum-enabled app (the global kill/clear-hold/state routes are part of
    create_app regardless of the forum gate; the forum gate is on so the seed
    can build a real open_forum room + forum_session)."""
    app = create_app(_forum_settings())
    with TestClient(app, headers={"Host": HOST, "Authorization": f"Bearer {_TOKEN}"}) as c:
        yield c


@pytest.fixture(scope="module")
def engine():
    return make_engine(_forum_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


@pytest.fixture(autouse=True)
async def _clean_global_state(session_factory):
    """Shared dev DB: release any global hold/thermal + drain in-flight
    work before AND after each test so no fencing state leaks into another
    module and the global slot budget is free for the pass under test."""
    async with session_factory() as s:
        await s.execute(
            text("UPDATE system_state SET scheduling_hold = false, thermal_hold = false WHERE id = :id"),
            {"id": SYSTEM_STATE_ID},
        )
        await s.execute(
            text("UPDATE activations SET state = 'cancelled' WHERE state IN ('queued','running')")
        )
        await s.execute(text("UPDATE wake_items SET state = 'consumed' WHERE state IN ('pending','claimed')"))
        await s.commit()
    yield
    async with session_factory() as s:
        await s.execute(
            text("UPDATE system_state SET scheduling_hold = false, thermal_hold = false WHERE id = :id"),
            {"id": SYSTEM_STATE_ID},
        )
        await s.commit()


# --- helpers -----------------------------------------------------------------


def _global_state(client: TestClient) -> dict:
    return client.get("/api/global/state").json()


def _kill(client: TestClient, key: str) -> Response:
    return client.post("/api/global/kill", headers={"Idempotency-Key": key})


def _clear_hold(client: TestClient, key: str) -> Response:
    return client.post("/api/global/clear-hold", headers={"Idempotency-Key": key})


def _cmd(client: TestClient, room_id: str, command: str, key: str) -> Response:
    return client.post(
        f"/api/rooms/{room_id}/commands/{command}",
        headers={"Idempotency-Key": key},
        json={},
    )


async def _room_row(session_factory, room_id: str) -> Room:
    async with session_factory() as session:
        return (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()


async def _latest_pause_event(session_factory, room_id: str) -> dict | None:
    """The most recent ``run.paused`` event on the room's feed (what every
    page of the room sees)."""
    async with session_factory() as session:
        row = (
            await session.execute(
                text(
                    "SELECT payload FROM events WHERE room_id = :r AND event_type = 'run.paused' "
                    "ORDER BY room_seq DESC LIMIT 1"
                ),
                {"r": room_id},
            )
        ).first()
    return dict(row[0]) if row and row[0] else None


async def _seed_forum_with_wake(client, session_factory) -> tuple[dict, str, str, list[dict]]:
    """A 3-member open_forum room + an active ``forum_session`` + ONE pending
    ``scheduled`` wake (proof the forum can dispatch). The wake is the pending
    forum work a kill/thermal must fence and a release must resume."""
    room, agents = _three_member_room(client)
    run_id = await _create_forum_session(session_factory, room["id"])
    thread_id, _ = await _insert_thread_post(session_factory, room["id"], run_id, agents[0]["id"])
    await _emit_intent(
        session_factory,
        room["id"],
        1,
        thread_id=thread_id,
        author_agent_id=agents[0]["id"],
        reason="direct_reply",
        reply_target_agent_id=agents[1]["id"],
    )
    rep = await SocialAttentionScheduler(_forum_settings(), session_factory).run_pass()
    assert rep.wakes_created >= 1, f"seed must produce a pending forum wake: {rep}"
    return room, run_id, thread_id, agents


async def _model_call_count(session_factory, run_id: str) -> int:
    async with session_factory() as s:
        return (
            await s.execute(
                text(
                    "SELECT count(*) FROM model_calls mc "
                    "JOIN context_bundles cb ON cb.id = mc.context_bundle_id "
                    "JOIN activations a ON a.id = cb.activation_id WHERE a.run_id = :rid"
                ),
                {"rid": run_id},
            )
        ).scalar_one()


# --- SEC-9: global kill -> forum dispatch fence + release/resume -------------


async def test_sec9_global_kill_fences_forum_dispatch_and_releases(client, session_factory) -> None:
    """SEC-9: a global kill is visible from the operator surface (state + a
    durable run.paused event), persists the scheduling hold on a forum run
    (fencing the forum's pending wake->activation dispatch + blocking the
    forum room's resume), and an explicit clear-hold resumes forum dispatch.
    0 model calls."""
    room, run_id, _thread, _agents = await _seed_forum_with_wake(client, session_factory)
    room_id = room["id"]
    epoch0 = (await _room_row(session_factory, room_id)).control_epoch
    pend0 = len(await _scheduled_wakes(session_factory, run_id))
    assert pend0 >= 1, "there must be pending forum work for the kill to fence"

    # The global kill (one atomic transaction).
    key = f"11f-kill-{uuid.uuid4().hex[:8]}"
    r = _kill(client, key)
    assert r.status_code == 200, r.text
    gen = r.json()["kill_generation"]
    assert r.json()["hold"] is True

    # (1) Visible from the operator surface.
    st = _global_state(client)
    assert st["scheduling_hold"] is True
    assert st["kill_generation"] == gen

    # (2) The forum room is fenced (paused + epoch bump) + a durable run.paused
    #     event on the room's feed (visible from every page of the room).
    row = await _room_row(session_factory, room_id)
    assert row.status is RoomStatus.paused
    assert row.control_epoch == epoch0 + 1
    ev = await _latest_pause_event(session_factory, room_id)
    assert ev is not None, "a durable run.paused event must be on the room feed"
    assert ev["cause"] == "global_kill"
    assert ev["kill_generation"] == gen

    # (3) Forum dispatch is fenced while held: the T3.6 consumer holds and does
    #     NOT consume the pending forum wake.
    rep = await Scheduler(_forum_settings(), session_factory).run_once()
    assert rep.held is True
    assert rep.scheduled == 0
    pending_held = await _scheduled_wakes(session_factory, run_id)
    assert len(pending_held) == pend0, "the pending wake must not be consumed while held"

    # (4) The forum room's resume is blocked while held (the hold persists on
    #     this forum run's control surface).
    r2 = _cmd(client, room_id, "resume", f"11f-res-{uuid.uuid4().hex[:8]}")
    assert r2.status_code == 503, r2.text
    assert r2.json()["code"] == "kill_in_progress"

    # Release: only the explicit clear-hold releases it.
    r4 = _clear_hold(client, f"11f-cl-{uuid.uuid4().hex[:8]}")
    assert r4.status_code == 200, r4.text
    assert r4.json()["hold"] is False
    st = _global_state(client)
    assert st["scheduling_hold"] is False
    assert st["kill_generation"] == gen, "kill generation never resets on clear"

    # (5) Forum dispatch resumes: the forum room resumes + the pending wake
    #     becomes an activation (0 model calls).
    r5 = _cmd(client, room_id, "resume", f"11f-res2-{uuid.uuid4().hex[:8]}")
    assert r5.status_code == 200, r5.text
    assert r5.json()["status"] == "running"
    rep2 = await Scheduler(_forum_settings(), session_factory).run_once()
    assert rep2.held is False
    assert rep2.scheduled >= 1
    acts = await _activations(session_factory, run_id)
    assert len(acts) >= 1
    for act in acts:
        assert act.state is ActivationState.queued
    # 0 model calls across the whole fence -> release -> resume cycle.
    assert await _model_call_count(session_factory, run_id) == 0


# --- thermal guard -> forum dispatch fence + release/resume ------------------


async def test_11f_thermal_guard_fences_forum_dispatch_and_releases(client, session_factory) -> None:
    """The T7.2 GPU thermal guard (§19.3) fences the forum's wake->activation
    dispatch while ``thermal_hold`` and releases it on resume — via the real
    ``persist_sample`` hold/resume path (audit + system_state flip in one
    transaction). 0 model calls."""
    room, run_id, _thread, _agents = await _seed_forum_with_wake(client, session_factory)
    pend0 = len(await _scheduled_wakes(session_factory, run_id))
    assert pend0 >= 1

    # Thermal hold via the real persist path.
    now = datetime.now(UTC)
    hold_row = GpuSample(
        id=new_id(),
        timestamp=now,
        device_key="gpu:0",
        temperature=91.0,
        utilization=100.0,
        used_memory=30 << 30,
        total_memory=32 << 30,
        power=440.0,
        power_limit=450.0,
        sm_clock=1800,
        throttle_reasons="hw_thermal_slowdown",
        available=True,
    )
    await persist_sample(
        session_factory,
        _forum_settings(),
        hold_row,
        [("hold", {"temperature_c": 91.0, "pause_temp_c": 87.0, "resume_temp_c": 80.0})],
    )

    # Visible + the forum dispatch is fenced (both the wake->activation consumer
    # and the attention producer hold).
    st = _global_state(client)
    assert st["thermal_hold"] is True
    rep = await Scheduler(_forum_settings(), session_factory).run_once()
    assert rep.held is True
    assert rep.scheduled == 0
    pending_th = await _scheduled_wakes(session_factory, run_id)
    assert len(pending_th) == pend0, "the pending wake must not be consumed while thermal-held"
    attn = await SocialAttentionScheduler(_forum_settings(), session_factory).run_pass()
    assert attn.held is True
    assert attn.considered == 0 and attn.wakes_created == 0

    # Thermal resume via the real persist path (last transition wins).
    resume_row = GpuSample(
        id=new_id(),
        timestamp=now + timedelta(seconds=2),
        device_key="gpu:0",
        temperature=75.0,
        utilization=0.0,
        used_memory=1 << 30,
        total_memory=32 << 30,
        power=60.0,
        power_limit=450.0,
        sm_clock=2410,
        throttle_reasons=None,
        available=True,
    )
    await persist_sample(
        session_factory,
        _forum_settings(),
        resume_row,
        [("resume", {"temperature_c": 75.0, "pause_temp_c": 87.0, "resume_temp_c": 80.0})],
    )

    st = _global_state(client)
    assert st["thermal_hold"] is False

    # Forum dispatch resumes: the pending wake becomes an activation (0 model
    # calls). The room stayed running (thermal fences dispatch, it does not
    # pause rooms), so the consumer schedules it directly.
    rep2 = await Scheduler(_forum_settings(), session_factory).run_once()
    assert rep2.held is False
    assert rep2.scheduled >= 1
    assert len(await _activations(session_factory, run_id)) >= 1
    assert await _model_call_count(session_factory, run_id) == 0
