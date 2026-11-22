"""T5.5 acceptance (spec §9.1/§11.5/§12.1, T5.5 rows): durable tool execution.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).
Fake gateway + fake search throughout — no :8090 or external network traffic
(the fetch test uses a loopback fixture server behind the §12.3 test
exemption, AGORA_FETCH_ALLOW_LOCAL_FIXTURES).

Mandatory assertions exercised here:
  execute-persist-continue  §9.1: an authorized tool_request EXECUTES, the
                            ToolCall row + settled budget reservation +
                            tool.completed land, and the loop CONTINUES to
                            the next decision (the P3 break stub is gone)
  cap is locked             §11.5: the run's max_tool_calls budget counts
                            EXECUTED (non-denied) calls; the overflow call is
                            a durable tool.failed(budget_exhausted) row with
                            no reservation
  malformed call            §12.1: a bound violation is a typed
                            tool.failed(invalid_arguments) row that costs no
                            budget unit and no slot
  denial is separate        §11.5: a policy-denied tool_request emits
                            tool.denied + a denied ToolCall row that is NOT
                            counted against the executed-call budget; the
                            denial is idempotent (no second row / event)
  defense in depth          T-INJ-1: the execution seam re-checks
                            role+phase and returns denied with no row for a
                            tool the controller would never have accepted
  fetch evidence            §12.4/§12.5: fetch_url persists the source
                            version + passages in the same transaction as the
                            ToolCall row; a re-fetch is a typed duplicate
"""

from __future__ import annotations

import json
import socket
import threading
import uuid
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import pytest
from sqlalchemy import func, select, text

from agora.core.policy import Role
from agora.db.models import (
    Activation,
    ActivationState,
    Agent,
    AgentNote,
    BudgetReservation,
    Event,
    ModelProfile,
    ModelProfileVersion,
    Room,
    RoomMember,
    Run,
    RunMember,
    SourceVersion,
    ToolCall,
    ToolOutcome,
)
from agora.db.session import make_engine, make_session_factory
from agora.llm.gateway import FakeGateway
from agora.offline_guard import allow_fixture_destinations
from agora.runtime import workflow as _wf
from agora.runtime.tools import ToolStepOut, execute_tool_step
from agora.services.controller import ActionController
from agora.services.mutations import SYSTEM_STATE_ID, MutationService
from agora.settings import AgoraSettings, load_settings

pytestmark = [pytest.mark.integration]


def uid() -> str:
    return str(uuid.uuid4())


# --- fixtures --------------------------------------------------------------------


@pytest.fixture(scope="module")
def engine():
    return make_engine(load_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


@pytest.fixture(scope="module")
def settings() -> AgoraSettings:
    base = load_settings()
    return base.model_copy(update={"AGORA_MAX_DECISIONS": 3, "AGORA_GLOBAL_ACTIVATION_SLOTS": 1})


# --- seeding ---------------------------------------------------------------------


async def _seed_room(session_factory, title: str) -> str:
    async with session_factory() as session:
        await session.execute(
            text(
                "INSERT INTO system_state (id, scheduling_hold, kill_generation, "
                "thermal_hold, config_version, created_at) VALUES "
                "(:id, false, 0, false, 1, now()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": SYSTEM_STATE_ID},
        )
        room = Room(id=uid(), title=title, mode="research")
        session.add(room)
        await session.commit()
        return room.id


async def _seed_agent(session_factory, handle: str) -> str:
    async with session_factory() as session:
        agent = Agent(id=uid(), handle=handle, display_name=handle, default_role="investigator")
        session.add(agent)
        await session.commit()
        return agent.id


async def _seed_profile(session_factory) -> str:
    async with session_factory() as session:
        pid = uid()
        session.add(ModelProfile(id=pid, name=f"fake-{pid[:8]}", enabled=True))
        await session.flush()
        vid = uid()
        session.add(
            ModelProfileVersion(
                id=vid,
                profile_id=pid,
                version="v1",
                endpoint="fake",
                model_id="fake-model",
                temperature=0.2,
                top_p=1.0,
                input_limit=32000,
                output_limit=2048,
                output_mode="chat",
                fingerprint="f" * 16,
            )
        )
        await session.commit()
        return vid


async def _seed_run(session_factory, room_id: str, *, budget: dict[str, Any] | None = None) -> str:
    r = Run(
        id=uid(),
        room_id=room_id,
        state="active",
        phase="INDEPENDENT",
        phase_generation=1,
        config_snapshot={"topic": "t55 containment", "assignment": "investigate the design"},
        budget=budget or {"max": 1000},
        spent={},
        reserved={},
    )
    async with session_factory() as session:
        session.add(r)
        await session.commit()
    return r.id


async def _seed_member(
    session_factory,
    room_id: str,
    run_id: str,
    agent_id: str,
    profile_id: str,
    role: str = "investigator",
) -> None:
    async with session_factory() as session:
        session.add(RoomMember(id=uid(), room_id=room_id, agent_id=agent_id, protocol_role=role))
        session.add(
            RunMember(
                id=uid(),
                run_id=run_id,
                agent_id=agent_id,
                frozen_role=role,
                profile_version_id=profile_id,
            )
        )
        await session.commit()


async def _seed_activation(session_factory, room_id: str, agent_id: str, run_id: str) -> str:
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        activation = Activation(
            id=uid(),
            run_id=run_id,
            room_id=room_id,
            agent_id=agent_id,
            epoch=room.control_epoch,
            phase_generation=1,
            state=ActivationState.queued,
        )
        session.add(activation)
        await session.commit()
        return activation.id


# --- helpers ----------------------------------------------------------------------


def _batch_json(*actions: dict[str, Any]) -> str:
    return json.dumps(
        {"schema_version": 1, "summary": "t55 batch", "actions": list(actions)},
        sort_keys=True,
        separators=(",", ":"),
    )


def _tool_batch(tool: str, args: dict[str, Any]) -> str:
    return _batch_json({"type": "tool_request", "tool": tool, "args": args})


def _note_batch(content: str) -> str:
    return _batch_json({"type": "write_note", "content": content})


def _yield_batch() -> str:
    return _batch_json({"type": "yield", "reason": "done"})


def _controller(session_factory, *, room_id, run_id, activation_id, agent_id, role, phase):
    return ActionController(
        room_id=room_id,
        run_id=run_id,
        activation_id=activation_id,
        agent_id=agent_id,
        role=role,
        phase=phase,
        decision_number=1,
        mutation_service=MutationService(session_factory),
        session_factory=session_factory,
    )


async def _tool_rows(session_factory, activation_id: str) -> list[ToolCall]:
    async with session_factory() as session:
        rows = (
            (
                await session.execute(
                    select(ToolCall)
                    .where(ToolCall.activation_id == activation_id)
                    .order_by(ToolCall.decision_number)
                )
            )
            .scalars()
            .all()
        )
        return list(rows)


async def _event_counts(session_factory, room_id: str, activation_id: str) -> dict[str, int]:
    async with session_factory() as session:
        rows = (
            await session.execute(
                select(Event.event_type).where(Event.room_id == room_id, Event.activation_id == activation_id)
            )
        ).all()
    counts: dict[str, int] = {}
    for (et,) in rows:
        counts[et] = counts.get(et, 0) + 1
    return counts


async def _note_count(session_factory, agent_id: str) -> int:
    async with session_factory() as session:
        stmt = select(func.count()).select_from(AgentNote).where(AgentNote.owner_agent_id == agent_id)
        return (await session.execute(stmt)).scalar_one()


async def _reservation_count(session_factory, run_id: str) -> int:
    async with session_factory() as session:
        return (
            await session.execute(
                select(func.count())
                .select_from(BudgetReservation)
                .where(
                    BudgetReservation.run_id == run_id,
                    # T6.3: the ledger also records model/activation
                    # reservations (budget:<kind>:...); T5.5 asserts TOOL
                    # units only — tools write the raw tool logical key.
                    BudgetReservation.logical_operation.like("%:tool"),
                )
            )
        ).scalar_one()


async def _activation_state(session_factory, activation_id: str) -> ActivationState:
    async with session_factory() as session:
        a = (await session.execute(select(Activation).where(Activation.id == activation_id))).scalar_one()
        return a.state


async def _wait_state(
    session_factory, activation_id: str, state: ActivationState, timeout_s: float = 90.0
) -> None:
    import asyncio

    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout_s
    while loop.time() < deadline:
        if await _activation_state(session_factory, activation_id) is state:
            return
        await asyncio.sleep(0.25)
    raise TimeoutError(f"activation {activation_id} did not reach {state.value}")


def _run_worker(session_factory, settings, gateway, activation_id):
    from agora.runtime.worker import Worker

    return Worker(
        settings,
        session_factory,
        MutationService(session_factory),
        gateway,
        executor_id=f"ex-t55-{activation_id[:8]}",
    )


# --- §9.1 execute + persist + continue -------------------------------------------


async def test_tool_execute_persist_continue(session_factory, settings) -> None:
    """The full §9.1 loop: decision 1 requests web_search; the durable step
    executes it (ToolCall ok + settled reservation + tool.completed), the loop
    CONTINUES, decision 2 writes a note, decision 3 yields. The P3 stub that
    broke the loop at a tool_request is gone."""
    room_id = await _seed_room(session_factory, "t55-cont")
    agent_id = await _seed_agent(session_factory, f"inv-{uuid.uuid4().hex[:6]}")
    profile_id = await _seed_profile(session_factory)
    run_id = await _seed_run(session_factory, room_id, budget={"max": 1000, "max_tool_calls": 3})
    await _seed_member(session_factory, room_id, run_id, agent_id, profile_id)
    activation_id = await _seed_activation(session_factory, room_id, agent_id, run_id)

    gateway = FakeGateway(
        script={
            f"act:{activation_id}:d1": [
                {"content": _tool_batch("web_search", {"query": "reactor containment", "limit": 3})}
            ],
            f"act:{activation_id}:d2": [{"content": _note_batch("t55 continue note")}],
            f"act:{activation_id}:d3": [{"content": _yield_batch()}],
        }
    )
    worker = _run_worker(session_factory, settings, gateway, activation_id)
    try:
        await worker.start()
        await worker.enqueue_activation(activation_id)
        await _wait_state(session_factory, activation_id, ActivationState.completed)

        rows = await _tool_rows(session_factory, activation_id)
        assert len(rows) == 1
        row = rows[0]
        assert row.decision_number == 1
        assert row.tool_name == "web_search"
        assert row.outcome is ToolOutcome.ok
        assert row.result is not None and row.result["outcome"] == "ok"
        assert len(row.result["hits"]) == 3  # limit=3 honored end to end

        # The loop CONTINUED past the tool: three decisions ran (d1 tool,
        # d2 note, d3 yield). A break stub would stop at d1 with no note.
        async with session_factory() as session:
            a = (await session.execute(select(Activation).where(Activation.id == activation_id))).scalar_one()
            assert a.decision_counter == 3
        assert await _note_count(session_factory, agent_id) == 1

        # §11.5: a settled reservation, unique per logical operation.
        async with session_factory() as session:
            reservations = (
                (
                    await session.execute(
                        select(BudgetReservation).where(
                            BudgetReservation.run_id == run_id,
                            BudgetReservation.logical_operation == f"act:{activation_id}:d1:tool",
                        )
                    )
                )
                .scalars()
                .all()
            )
            assert len(reservations) == 1
            assert reservations[0].state.value == "settled"
            assert reservations[0].actual == {"max_tool_calls": 1}

        counts = await _event_counts(session_factory, room_id, activation_id)
        assert counts.get("tool.completed") == 1
        assert "tool.failed" not in counts
    finally:
        await worker.stop()


# --- §11.5 the cap is locked ------------------------------------------------------


async def test_budget_cap_overflow_is_durable_failure(session_factory, settings) -> None:
    """max_tool_calls=2: three scripted web_search calls — the third is a
    durable tool.failed(budget_exhausted) with NO reservation, and the loop
    still continues to a fourth (yielding) decision."""
    room_id = await _seed_room(session_factory, "t55-cap")
    agent_id = await _seed_agent(session_factory, f"inv-{uuid.uuid4().hex[:6]}")
    profile_id = await _seed_profile(session_factory)
    run_id = await _seed_run(session_factory, room_id, budget={"max": 1000, "max_tool_calls": 2})
    await _seed_member(session_factory, room_id, run_id, agent_id, profile_id)
    activation_id = await _seed_activation(session_factory, room_id, agent_id, run_id)

    search = _tool_batch("web_search", {"query": "containment", "limit": 2})
    gateway = FakeGateway(
        script={
            f"act:{activation_id}:d1": [{"content": search}],
            f"act:{activation_id}:d2": [{"content": search}],
            f"act:{activation_id}:d3": [{"content": search}],
            f"act:{activation_id}:d4": [{"content": _yield_batch()}],
        }
    )
    worker = _run_worker(session_factory, settings, gateway, activation_id)
    try:
        await worker.start()
        await worker.enqueue_activation(activation_id)
        await _wait_state(session_factory, activation_id, ActivationState.completed)

        rows = await _tool_rows(session_factory, activation_id)
        assert [r.decision_number for r in rows] == [1, 2, 3]
        assert rows[0].outcome is ToolOutcome.ok
        assert rows[1].outcome is ToolOutcome.ok
        assert rows[2].outcome is ToolOutcome.failed
        assert rows[2].denial_reason == "budget_exhausted"

        assert await _reservation_count(session_factory, run_id) == 2  # the failed call spent no unit

        counts = await _event_counts(session_factory, room_id, activation_id)
        assert counts.get("tool.completed") == 2
        assert counts.get("tool.failed") == 1
    finally:
        await worker.stop()


# --- §12.1 malformed call ---------------------------------------------------------


async def test_malformed_tool_args_typed_failure(session_factory, settings) -> None:
    """A bound violation (empty query) is a durable tool.failed
    (invalid_arguments) row — no reservation, no slot — and the loop
    continues to a yielding decision."""
    room_id = await _seed_room(session_factory, "t55-badargs")
    agent_id = await _seed_agent(session_factory, f"inv-{uuid.uuid4().hex[:6]}")
    profile_id = await _seed_profile(session_factory)
    run_id = await _seed_run(session_factory, room_id, budget={"max": 1000, "max_tool_calls": 2})
    await _seed_member(session_factory, room_id, run_id, agent_id, profile_id)
    activation_id = await _seed_activation(session_factory, room_id, agent_id, run_id)

    gateway = FakeGateway(
        script={
            f"act:{activation_id}:d1": [{"content": _tool_batch("web_search", {"query": "", "limit": 3})}],
            f"act:{activation_id}:d2": [{"content": _yield_batch()}],
        }
    )
    worker = _run_worker(session_factory, settings, gateway, activation_id)
    try:
        await worker.start()
        await worker.enqueue_activation(activation_id)
        await _wait_state(session_factory, activation_id, ActivationState.completed)

        rows = await _tool_rows(session_factory, activation_id)
        assert len(rows) == 1
        assert rows[0].outcome is ToolOutcome.failed
        assert rows[0].denial_reason == "invalid_arguments"
        assert await _reservation_count(session_factory, run_id) == 0

        counts = await _event_counts(session_factory, room_id, activation_id)
        assert counts.get("tool.failed") == 1
        assert "tool.completed" not in counts
    finally:
        await worker.stop()


# --- §11.5 denial is separate from the budget -------------------------------------


async def test_policy_denial_denied_row_not_counted(session_factory) -> None:
    """A chair in FRAMING requesting web_search: the controller records
    tool.denied + a DENIED ToolCall row (not counted against executed calls),
    and the denial is idempotent — a second identical batch adds no row or
    event."""
    room_id = await _seed_room(session_factory, "t55-deny")
    agent_id = await _seed_agent(session_factory, f"chair-{uuid.uuid4().hex[:6]}")
    profile_id = await _seed_profile(session_factory)
    run_id = await _seed_run(session_factory, room_id, budget={"max": 1000, "max_tool_calls": 1})
    await _seed_member(session_factory, room_id, run_id, agent_id, profile_id, role="chair")
    activation_id = await _seed_activation(session_factory, room_id, agent_id, run_id)

    ctrl = _controller(
        session_factory,
        room_id=room_id,
        run_id=run_id,
        activation_id=activation_id,
        agent_id=agent_id,
        role=Role.chair,
        phase="FRAMING",
    )
    raw = _tool_batch("web_search", {"query": "framing question"})
    # §11.5: a denial is its own durable record (tool.denied event + denied
    # ToolCall row) — NOT a generic rejected action outcome, so no outcome
    # info rides on the batch execution.
    # The controller takes a parsed dict (the worker json.loads the model's
    # batch string before execute_batch).
    ex = await ctrl.execute_batch(json.loads(raw))
    assert ex.outcomes == []
    assert ex.tool_request is None

    ex2 = await ctrl.execute_batch(json.loads(raw))  # idempotent replay
    assert ex2.outcomes == []

    rows = await _tool_rows(session_factory, activation_id)
    assert len(rows) == 1  # idempotent: no second denied row
    assert rows[0].outcome is ToolOutcome.denied
    assert rows[0].denial_reason == "tool_not_authorized"
    assert await _reservation_count(session_factory, run_id) == 0

    counts = await _event_counts(session_factory, room_id, activation_id)
    assert counts.get("tool.denied") == 1  # idempotent event too
    assert "tool.completed" not in counts


# --- T-INJ-1 defense in depth at the execution seam ---------------------------------


async def test_seam_recheck_denies_undelegated_tool(session_factory, settings) -> None:
    """Even if a batch reached the seam, the seam re-checks role+phase: an
    investigator cannot run library_search in FRAMING (chair-only). No row,
    no cap, no budget — content can never authorize a tool (T-INJ-1)."""
    room_id = await _seed_room(session_factory, "t55-inj")
    agent_id = await _seed_agent(session_factory, f"inv-{uuid.uuid4().hex[:6]}")
    profile_id = await _seed_profile(session_factory)
    run_id = await _seed_run(session_factory, room_id, budget={"max": 1000, "max_tool_calls": 5})
    await _seed_member(session_factory, room_id, run_id, agent_id, profile_id)
    activation_id = await _seed_activation(session_factory, room_id, agent_id, run_id)

    # Move the run to FRAMING (investigator -> zero tools there).
    async with session_factory() as session:
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        run.phase = "FRAMING"
        await session.commit()

    _wf.configure(
        session_factory=session_factory,
        mutation_service=MutationService(session_factory),
        gateway=FakeGateway(),
        settings=settings,
        gate=None,
        tool_gate=None,
    )
    out = await execute_tool_step(activation_id, 1, "library_search", {"query": "framing", "limit": 1})
    assert isinstance(out, ToolStepOut)
    assert out.executed is False
    assert out.outcome == "denied"
    assert out.code == "tool_not_authorized"

    assert (await _tool_rows(session_factory, activation_id)) == []  # the seam denial writes nothing
    assert await _reservation_count(session_factory, run_id) == 0


# --- fetch_url evidence persistence (T5.2's first production caller) -----------------


async def test_fetch_url_persists_version_and_reuses(session_factory, settings) -> None:
    """fetch_url against the loopback fixture server persists the source
    version + passages inside the SAME transaction as the ToolCall row; a
    second call for the same URL is a T5.2 typed duplicate (recovery-safe)."""
    body = (
        "<html><head><title>Reactor Containment Reference</title></head><body><article>"
        "<h1>Reactor Containment Reference</h1>"
        "<p>" + ("Agora reactor containment reference paragraph. " * 60) + "</p>"
        "<p>" + ("Tail padding paragraph. " * 80) + "</p>"
        "</article></body></html>"
    )

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            data = body.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, format: str, *args: Any) -> None:  # type: ignore[override]
            pass

    class DualStackServer(HTTPServer):
        # `localhost` resolves to ::1 first on this host; bind the v6 any
        # address so both the ::1 and the 127.0.0.1 records are reachable.
        address_family = socket.AF_INET6

        def server_bind(self) -> None:  # noqa: D102
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
            super().server_bind()

    httpd = DualStackServer(("::", 0), Handler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    # The §12.3 test-fixture exemption admits `localhost` on non-default ports.
    # A per-run unique path: evidence dedups on the canonical (requested) URL,
    # so a stable URL would replay a prior run's version (even an `empty` one).
    url = f"http://localhost:{port}/containment-{uuid.uuid4().hex}"
    # `AGORA_MODEL_FAKE=False` enables the live *transport* path (real
    # HardenedFetcher) while the LLM stays fake — the FakeGateway is injected
    # separately below, independent of the flag. In fake mode fetch_url is
    # deliberately a "network disabled" denial, which is the hermetic MVP.
    live = settings.model_copy(update={"AGORA_FETCH_ALLOW_LOCAL_FIXTURES": True, "AGORA_MODEL_FAKE": False})
    # The offline guard checks the RESOLVED host, and `localhost` resolves to
    # ::1 first on this host — authorize both loopback forms for this port.
    stack = ExitStack()
    for _host in ("127.0.0.1", "::1"):
        stack.enter_context(allow_fixture_destinations(port, host=_host))
    try:
        room_id = await _seed_room(session_factory, "t55-fetch")
        agent_id = await _seed_agent(session_factory, f"inv-{uuid.uuid4().hex[:6]}")
        profile_id = await _seed_profile(session_factory)
        run_id = await _seed_run(session_factory, room_id, budget={"max": 1000, "max_tool_calls": 5})
        await _seed_member(session_factory, room_id, run_id, agent_id, profile_id)
        activation_id = await _seed_activation(session_factory, room_id, agent_id, run_id)

        _wf.configure(
            session_factory=session_factory,
            mutation_service=MutationService(session_factory),
            gateway=FakeGateway(),
            settings=live,
            gate=None,
            tool_gate=None,
        )

        out1 = await execute_tool_step(activation_id, 1, "fetch_url", {"url": url})
        assert out1.executed is True, f"first fetch failed: {out1.code}"
        assert out1.outcome == "ok"

        out2 = await execute_tool_step(activation_id, 2, "fetch_url", {"url": url})
        assert out2.executed is True
        assert out2.outcome == "ok"

        rows = await _tool_rows(session_factory, activation_id)
        assert len(rows) == 2
        assert rows[0].result is not None and rows[0].result["outcome"] == "ok"
        assert rows[0].result["passage_count"] >= 1
        assert rows[0].refs is not None and "source_version_id" in rows[0].refs
        assert rows[1].result is not None and rows[1].result["outcome"] == "duplicate"
        assert rows[1].refs is not None
        assert rows[1].refs["source_version_id"] == rows[0].refs["source_version_id"]

        # The source version persisted in the same transaction as the row.
        async with session_factory() as session:
            version = (
                (
                    await session.execute(
                        select(SourceVersion).where(SourceVersion.id == rows[0].refs["source_version_id"])
                    )
                )
                .scalars()
                .all()
            )
            assert len(version) == 1
    finally:
        httpd.shutdown()
        t.join(timeout=5)
        stack.close()
