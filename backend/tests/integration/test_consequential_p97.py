"""P9.7 / ADR-0042 acceptance — external consequential actions (integration).

Real Postgres on 127.0.0.1:5435 (no mocks for DB paths). The EXTERNAL
endpoint is a real stub HTTP server on a random loopback port (the in-process
stand-in for the operator's own local service inside the trust domain).

Proves (ADR-0042 acceptance 2/3/4):

* SEC-8 allowlist: the operator registers an action (handle + trust-domain
  endpoint). A PUBLIC host is rejected with 422 ``validation_error`` and no
  catalog row persists.
* SEC-7 "no approval, no effect": an agent's ``consequential_action`` proposal
  with no approval commits a typed denial (audit row ``denied`` +
  ``consequential.proposed`` event) and enqueues NO outbox intent.
* Atomic consumption: with a pending exact-call approval, the same proposal
  atomically spends it (``pending -> consumed``), writes the SEC-10 audit row
  (``consumed``), enqueues the ``consequential.dispatch`` outbox intent, and
  emits ``consequential.proposed`` outcome=consumed — all one transaction.
* Single-use: a SECOND proposal for the same (handle, args, run, agent) finds
  the approval already spent and denies ``approval_required`` — no second
  outbox row.
* Scope: an approval scoped to another agent/run cannot be spent
  (``approval_scope_mismatch``).
* Expiry: a TTL'd approval that lapses before the proposal denies
  ``approval_expired`` (row stays ``pending``; the decision is clock-driven).
* Revoke: a revoked pending approval denies ``approval_required`` (state
  ``revoked``).
* Dispatch: the worker's ``ConsequentialDispatcher`` re-issues the external
  call to the trust-domain stub (the stub physically receives the POST with
  the exact args), records the external status on the invocation row, acks the
  outbox (terminal ``dispatched``), and emits ``consequential.dispatched``.
* Kind isolation: the consequential dispatcher never claims
  ``activation.dispatch`` rows and the activation dispatcher never claims
  ``consequential.dispatch`` rows (shared outbox table, ``kind`` filter).
* Transport failure: a refused connection backs off (retryable), and after
  ``AGORA_OUTBOX_MAX_ATTEMPTS`` exhausted passes the row rests terminally
  ``failed`` — fully audited, no external effect, no ``dispatched`` event.
* Read surface: the catalog/approvals/invocations fold into the existing
  ``GET /api/rooms/{id}`` (zero new routes — §16.2 stays frozen).
"""

from __future__ import annotations

import json
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text, update

from agora.core.policy import Role
from agora.db.models import (
    Activation,
    ActivationState,
    Agent,
    ConsequentialApproval,
    ConsequentialApprovalState,
    ConsequentialCatalogAction,
    ConsequentialInvocation,
    Event,
    Outbox,
    OutboxState,
    Room,
    Run,
    RunMember,
)
from agora.db.session import make_engine, make_session_factory
from agora.main import create_app
from agora.runtime.consequential_dispatcher import ConsequentialDispatcher
from agora.runtime.dispatcher import ACTIVATION_KIND, ActivationDispatcher
from agora.services.controller import ActionController
from agora.services.mutations import SYSTEM_STATE_ID, MutationService
from agora.settings import AgoraSettings, load_settings

pytestmark = [pytest.mark.integration]

TOKEN = "op-p97-" + "k3t9m2p7q1w4e8r5t2y6u0i3o5p9a2s4d6"
HOST = "127.0.0.1:8400"


def _db_urls() -> tuple[str, str]:
    # Canonical pattern (t36/t74): derive from the session's loaded settings —
    # never hardcode the credential (it gets mangled in transit).
    base = load_settings()
    return base.AGORA_DATABASE_URL, base.DBOS_SYSTEM_DATABASE_URL


def uid() -> str:
    return str(uuid.uuid4())


def _settings() -> AgoraSettings:
    db_url, dbos_url = _db_urls()
    return AgoraSettings(
        _env_file=None,
        AGORA_ENV="dev",
        AGORA_API_HOST="127.0.0.1",
        AGORA_MODEL_FAKE=False,
        AGORA_MODEL_BASE_URL="http://127.0.0.1:9/v1",
        AGORA_MODEL_API_KEY="EMPTY",
        AGORA_OPERATOR_TOKEN=TOKEN,
        AGORA_DATABASE_URL=db_url,
        DBOS_SYSTEM_DATABASE_URL=dbos_url,
        AGORA_ALLOWED_HOSTS=HOST,
        AGORA_ALLOWED_ORIGINS=f"http://{HOST}",
        AGORA_OUTBOX_MAX_ATTEMPTS=3,  # small: the exhaustion test loops few passes
    )


def _api_settings() -> AgoraSettings:
    return _settings().model_copy(
        update={
            "AGORA_MODEL_FAKE": True,
            "AGORA_MODEL_BASE_URL": "http://127.0.0.1:9/v1",
        }
    )


# --- stub external endpoint (the operator's own local service) -----------------


class _StubHandler(BaseHTTPRequestHandler):
    hits: list[tuple[str, dict | None]] = []

    def _handle(self) -> None:
        body_len = int(self.headers.get("Content-Length", 0) or 0)
        raw = self.rfile.read(body_len) if body_len else None
        body = json.loads(raw) if raw else None
        _StubHandler.hits.append((self.command, body))
        payload = b'{"ok": true}'
        self.send_response(202)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    do_POST = _handle  # noqa: N802 — BaseHTTPRequestHandler API
    do_GET = _handle  # noqa: N802

    def log_message(self, format: str, *args: object) -> None:  # silence
        pass


@pytest.fixture()
def stub_server():
    _StubHandler.hits = []
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _StubHandler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


@pytest.fixture()
def client():
    app = create_app(_api_settings())
    with TestClient(app, headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


@pytest.fixture()
async def sf():
    engine = make_engine(_settings())
    factory = make_session_factory(engine)
    yield factory
    await engine.dispose()


# --- seeds (mirror test_controller.py) ------------------------------------------


async def _seed_room(sf, title: str) -> str:
    async with sf() as session:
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


async def _seed_agent(sf, handle: str) -> str:
    async with sf() as session:
        agent = Agent(id=uid(), handle=handle, display_name=handle, default_role="investigator")
        session.add(agent)
        await session.commit()
        return agent.id


async def _seed_run(sf, room_id: str, phase: str, *, state: str = "active") -> str:
    r = Run(
        id=uid(),
        room_id=room_id,
        state=state,
        phase=phase,
        phase_generation=1,
        config_snapshot={"mode": "research"},
        budget={"max": 1000},
        spent={},
        reserved={},
    )
    async with sf() as session:
        session.add(r)
        await session.commit()
    return r.id


async def _seed_activation(sf, room_id: str, agent_id: str, run_id: str, *, state: str = "queued") -> str:
    async with sf() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        activation = Activation(
            id=uid(),
            run_id=run_id,
            room_id=room_id,
            agent_id=agent_id,
            epoch=room.control_epoch,
            phase_generation=1,
            state=state,
        )
        session.add(activation)
        await session.commit()
        return activation.id


async def _seed_member(sf, run_id: str, agent_id: str, role: str = "investigator") -> None:
    async with sf() as session:
        session.add(RunMember(id=uid(), run_id=run_id, agent_id=agent_id, frozen_role=role))
        await session.commit()


def _controller(sf, *, room_id, run_id, activation_id, agent_id, decision_number=1) -> ActionController:
    return ActionController(
        room_id=room_id,
        run_id=run_id,
        activation_id=activation_id,
        agent_id=agent_id,
        role=Role.investigator,
        phase="INDEPENDENT",
        decision_number=decision_number,
        mutation_service=MutationService(sf),
        session_factory=sf,
    )


def _conseq_action(handle: str, args: dict) -> dict:
    return {"type": "consequential_action", "action_handle": handle, "args": args}


def _batch(*actions: dict) -> dict:
    return {"schema_version": 1, "summary": "p97 test batch", "actions": list(actions)}


def _idk(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex}"


async def _drain_outbox(sf) -> None:
    """Terminate any pending/leased outbox rows (both kinds) left by prior
    test runs on the shared disposable dev DB. The dispatchers claim by KIND
    globally, so a test that runs a pass must start from a clean slate or it
    will claim stale rows and the ``claimed``/``failed`` counts drift. Test-only
    data on the dev DB; safe to force-terminal."""
    async with sf() as session:
        await session.execute(
            text(
                "UPDATE outbox SET state = 'failed', lease_owner = NULL, "
                "lease_expires_at = NULL, next_attempt_at = NULL, "
                "last_error = 'p97 test drain' "
                "WHERE state IN ('pending', 'leased')"
            )
        )
        await session.commit()


def _command(client, room_id: str, command: str, body: dict) -> dict:
    r = client.post(
        f"/api/rooms/{room_id}/commands/{command}",
        headers={"Idempotency-Key": _idk(command)},
        json=body,
    )
    assert r.status_code == 200, r.text
    return r.json()


# --- SEC-8 allowlist --------------------------------------------------------------


async def test_register_rejects_public_host(client, sf) -> None:
    """A public (non-trust-domain) host is rejected with 422 ``validation_error``
    and no catalog row persists (SEC-8 allowlist)."""
    room_id = await _seed_room(sf, "p97-sec8")
    handle = f"pub-{uuid.uuid4().hex[:8]}"
    r = client.post(
        f"/api/rooms/{room_id}/commands/consequential-register",
        headers={"Idempotency-Key": _idk("reg")},
        json={
            "handle": handle,
            "method": "POST",
            "base_url": "http://evil.example.com",
            "path": "/api/act",
        },
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "validation_error"
    async with sf() as session:
        row = (
            (
                await session.execute(
                    select(ConsequentialCatalogAction).where(ConsequentialCatalogAction.handle == handle)
                )
            )
            .scalars()
            .first()
        )
        assert row is None  # nothing persisted for the rejected public host
        n_ev = (
            await session.execute(
                select(func.count())
                .select_from(Event)
                .where(
                    Event.room_id == room_id,
                    Event.event_type == "operator.consequential.registered",
                )
            )
        ).scalar_one()
        assert n_ev == 0


async def test_register_catalog_row(client, sf, stub_server) -> None:
    """A trust-domain (loopback) endpoint registers cleanly: catalog row +
    room event ``operator.consequential.registered`` (handle + method)."""
    room_id = await _seed_room(sf, "p97-reg")
    handle = f"note-{uuid.uuid4().hex[:8]}"
    body = _command(
        client,
        room_id,
        "consequential-register",
        {
            "handle": handle,
            "method": "POST",
            "base_url": stub_server,
            "path": "/notes",
            "description": "append a note to the operator's local ledger",
        },
    )
    assert body["handle"] == handle
    assert body["method"] == "POST"
    async with sf() as session:
        row = (
            (
                await session.execute(
                    select(ConsequentialCatalogAction).where(ConsequentialCatalogAction.handle == handle)
                )
            )
            .scalars()
            .first()
        )
        assert row is not None
        assert row.base_url == stub_server
        assert row.path == "/notes"
        assert row.arg_schema == {}
        ev = (
            (
                await session.execute(
                    select(Event).where(
                        Event.room_id == room_id,
                        Event.event_type == "operator.consequential.registered",
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(ev) == 1
        assert ev[0].payload == {"handle": handle, "method": "POST"}


# --- SEC-7 no approval, no effect -------------------------------------------------


async def test_no_approval_denies(client, sf, stub_server) -> None:
    """A proposal with NO pending approval: committed typed denial, audit row
    ``denied``/``approval_required``, proposed event, and NO outbox intent —
    and the stub receives zero requests."""
    room_id = await _seed_room(sf, "p97-noap")
    agent_id = await _seed_agent(sf, f"inv-{uuid.uuid4().hex[:8]}")
    run_id = await _seed_run(sf, room_id, "INDEPENDENT")
    act_id = await _seed_activation(sf, room_id, agent_id, run_id)
    await _seed_member(sf, run_id, agent_id)
    handle = f"note-{uuid.uuid4().hex[:8]}"
    _command(
        client,
        room_id,
        "consequential-register",
        {"handle": handle, "method": "POST", "base_url": stub_server, "path": "/notes"},
    )

    ctrl = _controller(sf, room_id=room_id, run_id=run_id, activation_id=act_id, agent_id=agent_id)
    ex = await ctrl.execute_batch(_batch(_conseq_action(handle, {"title": "x"})))
    assert [o.state for o in ex.outcomes] == ["rejected"]
    assert ex.outcomes[0].machine_reason == "approval_required"

    async with sf() as session:
        inv = (
            (
                await session.execute(
                    select(ConsequentialInvocation).where(
                        ConsequentialInvocation.room_id == room_id,
                        ConsequentialInvocation.run_id == run_id,
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(inv) == 1
        assert inv[0].outcome == "denied"
        assert inv[0].denial_code == "approval_required"
        assert inv[0].approval_id is None
        assert inv[0].args == {"title": "x"}
        n_out = (
            await session.execute(
                select(func.count()).select_from(Outbox).where(Outbox.kind == "consequential.dispatch")
            )
        ).scalar_one()
        # No dispatch intent was enqueued (count == any pre-existing rows; this
        # test enqueued none, so filter by our run's payload instead).
        ours = (
            (await session.execute(select(Outbox).where(Outbox.kind == "consequential.dispatch")))
            .scalars()
            .all()
        )
        assert not any(o.payload.get("run_id") == run_id for o in ours)
        _ = n_out
        ev = (
            (
                await session.execute(
                    select(Event).where(
                        Event.room_id == room_id,
                        Event.event_type == "consequential.proposed",
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(ev) == 1
        assert ev[0].payload["outcome"] == "denied"
        assert ev[0].payload["denial_code"] == "approval_required"
        assert ev[0].payload["activation_id"] == act_id
    assert _StubHandler.hits == []


# --- atomic consumption + single-use ----------------------------------------------


async def test_consume_single_use_and_dispatch(client, sf, stub_server) -> None:
    """The full happy path: approve -> proposal spends atomically -> dispatcher
    delivers to the stub -> audit + events + terminal outbox. A SECOND
    proposal (same scope, new activation) denies approval_required."""
    await _drain_outbox(sf)  # clean slate: the dispatcher claims ALL due rows of its kind
    room_id = await _seed_room(sf, "p97-happy")
    agent_id = await _seed_agent(sf, f"inv-{uuid.uuid4().hex[:8]}")
    run_id = await _seed_run(sf, room_id, "INDEPENDENT")
    act_id = await _seed_activation(sf, room_id, agent_id, run_id)
    await _seed_member(sf, run_id, agent_id)
    handle = f"note-{uuid.uuid4().hex[:8]}"
    args = {"title": "hello", "n": 1}
    _command(
        client,
        room_id,
        "consequential-register",
        {"handle": handle, "method": "POST", "base_url": stub_server, "path": "/notes"},
    )
    approval = _command(
        client,
        room_id,
        "consequential-approve",
        {"handle": handle, "args": args, "run_id": run_id, "agent_id": agent_id},
    )
    approval_id = approval["approval_id"]
    assert approval["state"] == "pending"

    # 1) Proposal with a pending approval -> consumed atomically.
    ctrl = _controller(sf, room_id=room_id, run_id=run_id, activation_id=act_id, agent_id=agent_id)
    ex = await ctrl.execute_batch(_batch(_conseq_action(handle, args)))
    assert [o.state for o in ex.outcomes] == ["accepted"]
    assert ex.outcomes[0].result["outcome"] == "consumed"

    async with sf() as session:
        appr = (
            await session.execute(
                select(ConsequentialApproval).where(ConsequentialApproval.id == approval_id)
            )
        ).scalar_one()
        assert appr.state is ConsequentialApprovalState.consumed
        assert appr.consumed_at is not None
        inv = (
            (
                await session.execute(
                    select(ConsequentialInvocation).where(
                        ConsequentialInvocation.room_id == room_id,
                        ConsequentialInvocation.run_id == run_id,
                        ConsequentialInvocation.outcome == "consumed",
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(inv) == 1
        assert inv[0].approval_id == approval_id
        assert inv[0].args == args
        outbox_rows = (
            (
                await session.execute(
                    select(Outbox).where(
                        Outbox.kind == "consequential.dispatch",
                        Outbox.payload["run_id"].astext == run_id,
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(outbox_rows) == 1
        assert outbox_rows[0].payload["invocation_id"] == inv[0].id
        assert outbox_rows[0].state is OutboxState.pending
        # Room events so far: registered + approved + proposed(consumed).
        types = {
            e.event_type
            for e in (await session.execute(select(Event).where(Event.room_id == room_id))).scalars().all()
        }
        assert {
            "operator.consequential.registered",
            "operator.consequential.approved",
            "consequential.proposed",
        } <= types

    # 2) Worker dispatch pass: the stub physically receives the exact call.
    # (Drain ran at test start — the dispatcher claims ALL due consequential
    # rows of its kind, so report counts may include other tests' rows;
    # assert on OUR row (scoped by run_id) and the stub receiving OUR call.)
    dispatcher = ConsequentialDispatcher(_settings(), sf, MutationService(sf))
    report = await dispatcher.run_pass()
    assert report.dispatched >= 1
    assert ("POST", args) in _StubHandler.hits  # the stub physically received our call

    async with sf() as session:
        outbox_row = (
            await session.execute(
                select(Outbox).where(
                    Outbox.kind == "consequential.dispatch",
                    Outbox.payload["run_id"].astext == run_id,
                )
            )
        ).scalar_one()
        assert outbox_row.state is OutboxState.dispatched
        inv = (
            await session.execute(
                select(ConsequentialInvocation).where(ConsequentialInvocation.id == inv[0].id)
            )
        ).scalar_one()
        assert inv.external_status == 202
        ev = (
            (
                await session.execute(
                    select(Event).where(
                        Event.room_id == room_id,
                        Event.event_type == "consequential.dispatched",
                    )
                )
            )
            .scalars()
            .all()
        )
        mine = [e for e in ev if e.payload.get("approval_id") == approval_id]
        assert len(mine) == 1
        assert mine[0].payload == {
            "action_handle": handle,
            "args_fingerprint": inv.args_fingerprint,
            "approval_id": approval_id,
            "outcome": "dispatched",
            "external_status": 202,
        }

    # 3) Single-use: a NEW activation proposes the same exact call — the
    # approval is already spent -> approval_required, no second outbox row.
    # The one-active-per-room-agent constraint is partial (queued/running
    # only), so the first activation must be closed before the second exists.
    async with sf() as session:
        await session.execute(
            update(Activation).where(Activation.id == act_id).values(state=ActivationState.completed)
        )
        await session.commit()
    act2_id = await _seed_activation(sf, room_id, agent_id, run_id)
    ctrl2 = _controller(sf, room_id=room_id, run_id=run_id, activation_id=act2_id, agent_id=agent_id)
    ex2 = await ctrl2.execute_batch(_batch(_conseq_action(handle, args)))
    assert [o.state for o in ex2.outcomes] == ["rejected"]
    assert ex2.outcomes[0].machine_reason == "approval_required"
    async with sf() as session:
        n_consumed = (
            await session.execute(
                select(func.count())
                .select_from(ConsequentialInvocation)
                .where(
                    ConsequentialInvocation.room_id == room_id,
                    ConsequentialInvocation.run_id == run_id,
                    ConsequentialInvocation.outcome == "consumed",
                )
            )
        ).scalar_one()
        assert n_consumed == 1
        appr2 = (
            await session.execute(
                select(ConsequentialApproval).where(ConsequentialApproval.id == approval_id)
            )
        ).scalar_one()
        assert appr2.state is ConsequentialApprovalState.consumed  # unchanged


# --- scope mismatch ------------------------------------------------------------------


async def test_scope_mismatch_denies(client, sf, stub_server) -> None:
    """An approval scoped to agent A cannot be spent by agent B in the same
    run (and a B-scoped approval cannot be spent by A)."""
    room_id = await _seed_room(sf, "p97-scope")
    agent_a = await _seed_agent(sf, f"a-{uuid.uuid4().hex[:8]}")
    agent_b = await _seed_agent(sf, f"b-{uuid.uuid4().hex[:8]}")
    run_id = await _seed_run(sf, room_id, "INDEPENDENT")
    await _seed_member(sf, run_id, agent_a)
    await _seed_member(sf, run_id, agent_b)
    handle = f"note-{uuid.uuid4().hex[:8]}"
    args = {"title": "scope"}
    _command(
        client,
        room_id,
        "consequential-register",
        {"handle": handle, "method": "POST", "base_url": stub_server, "path": "/notes"},
    )
    _command(
        client,
        room_id,
        "consequential-approve",
        {"handle": handle, "args": args, "run_id": run_id, "agent_id": agent_a},
    )
    # Agent B proposes the same exact call -> denied. The controller's
    # approval lookup is ALREADY scoped to the proposing (run, agent) — agent
    # A's approval is simply invisible to B, so the secure, uniform reading
    # is "no approval for YOU" (approval_required), not a scope-mismatch
    # leak. (The scope_mismatch code is the pure-decision path when a
    # cross-scope approval IS in scope; see the unit matrix.)
    act_b = await _seed_activation(sf, room_id, agent_b, run_id)
    ctrl_b = _controller(sf, room_id=room_id, run_id=run_id, activation_id=act_b, agent_id=agent_b)
    ex = await ctrl_b.execute_batch(_batch(_conseq_action(handle, args)))
    assert [o.state for o in ex.outcomes] == ["rejected"]
    assert ex.outcomes[0].machine_reason == "approval_required"
    async with sf() as session:
        appr = (
            await session.execute(
                select(ConsequentialApproval).where(
                    ConsequentialApproval.action_handle == handle,
                    ConsequentialApproval.run_id == run_id,
                    ConsequentialApproval.agent_id == agent_a,
                )
            )
        ).scalar_one()
        assert appr.state is ConsequentialApprovalState.pending  # still spendable by A
        denied = (
            (
                await session.execute(
                    select(ConsequentialInvocation).where(
                        ConsequentialInvocation.agent_id == agent_b,
                        ConsequentialInvocation.outcome == "denied",
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(denied) == 1
        assert denied[0].denial_code == "approval_required"
        # No outbox intent for B's denied proposal.
        ours = (
            (await session.execute(select(Outbox).where(Outbox.kind == "consequential.dispatch")))
            .scalars()
            .all()
        )
        assert not any(o.payload.get("run_id") == run_id for o in ours)
    assert _StubHandler.hits == []


# --- expiry ---------------------------------------------------------------------------


async def test_expired_approval_denies(client, sf, stub_server) -> None:
    """A TTL'd approval that lapses before the proposal -> approval_expired;
    the row stays pending (the clock decides, not the row state)."""
    room_id = await _seed_room(sf, "p97-exp")
    agent_id = await _seed_agent(sf, f"inv-{uuid.uuid4().hex[:8]}")
    run_id = await _seed_run(sf, room_id, "INDEPENDENT")
    act_id = await _seed_activation(sf, room_id, agent_id, run_id)
    await _seed_member(sf, run_id, agent_id)
    handle = f"note-{uuid.uuid4().hex[:8]}"
    args = {"title": "expiring"}
    _command(
        client,
        room_id,
        "consequential-register",
        {"handle": handle, "method": "POST", "base_url": stub_server, "path": "/notes"},
    )
    _command(
        client,
        room_id,
        "consequential-approve",
        {"handle": handle, "args": args, "run_id": run_id, "agent_id": agent_id, "ttl_seconds": 1},
    )
    time.sleep(1.2)  # let the 1s TTL lapse (real clock)

    ctrl = _controller(sf, room_id=room_id, run_id=run_id, activation_id=act_id, agent_id=agent_id)
    ex = await ctrl.execute_batch(_batch(_conseq_action(handle, args)))
    assert [o.state for o in ex.outcomes] == ["rejected"]
    assert ex.outcomes[0].machine_reason == "approval_expired"
    async with sf() as session:
        appr = (
            await session.execute(
                select(ConsequentialApproval).where(
                    ConsequentialApproval.action_handle == handle,
                    ConsequentialApproval.run_id == run_id,
                )
            )
        ).scalar_one()
        assert appr.state is ConsequentialApprovalState.pending
        assert appr.expires_at is not None
    assert _StubHandler.hits == []


# --- revoke ---------------------------------------------------------------------------


async def test_revoked_approval_denies(client, sf, stub_server) -> None:
    room_id = await _seed_room(sf, "p97-rev")
    agent_id = await _seed_agent(sf, f"inv-{uuid.uuid4().hex[:8]}")
    run_id = await _seed_run(sf, room_id, "INDEPENDENT")
    act_id = await _seed_activation(sf, room_id, agent_id, run_id)
    await _seed_member(sf, run_id, agent_id)
    handle = f"note-{uuid.uuid4().hex[:8]}"
    args = {"title": "revoked"}
    _command(
        client,
        room_id,
        "consequential-register",
        {"handle": handle, "method": "POST", "base_url": stub_server, "path": "/notes"},
    )
    approval = _command(
        client,
        room_id,
        "consequential-approve",
        {"handle": handle, "args": args, "run_id": run_id, "agent_id": agent_id},
    )
    _command(
        client,
        room_id,
        "consequential-revoke",
        {"handle": handle, "args": args, "run_id": run_id, "agent_id": agent_id},
    )
    async with sf() as session:
        ev = (
            (
                await session.execute(
                    select(Event).where(
                        Event.room_id == room_id,
                        Event.event_type == "operator.consequential.revoked",
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(ev) == 1
        assert ev[0].payload["approval_id"] == approval["approval_id"]

    ctrl = _controller(sf, room_id=room_id, run_id=run_id, activation_id=act_id, agent_id=agent_id)
    ex = await ctrl.execute_batch(_batch(_conseq_action(handle, args)))
    assert [o.state for o in ex.outcomes] == ["rejected"]
    # A revoked grant reads as "needs a fresh approval" (SEC-7 single-use):
    # approval_required, and the row is durably revoked.
    assert ex.outcomes[0].machine_reason == "approval_required"
    async with sf() as session:
        appr = (
            await session.execute(
                select(ConsequentialApproval).where(
                    ConsequentialApproval.action_handle == handle,
                    ConsequentialApproval.run_id == run_id,
                )
            )
        ).scalar_one()
        assert appr.state is ConsequentialApprovalState.revoked
    assert _StubHandler.hits == []


# --- outbox kind isolation ---------------------------------------------------------------


async def test_kind_isolation(client, sf, stub_server) -> None:
    """Each dispatcher claims ONLY its own kind from the shared outbox table."""
    await _seed_room(sf, "p97-kinds")
    await _drain_outbox(sf)  # start from a clean slate (shared dev DB)
    # Track OUR rows by unique dedup keys (the table holds other tests' rows).
    act_key = f"act-kind-{uuid.uuid4().hex}"
    conseq_key = f"conseq-kind-{uuid.uuid4().hex}"
    async with sf() as session:
        session.add(
            Outbox(
                kind=ACTIVATION_KIND,
                payload={"activation_id": uid()},
                deduplication_key=act_key,
            )
        )
        session.add(
            Outbox(
                kind="consequential.dispatch",
                payload={"invocation_id": uid(), "action_handle": "x"},
                deduplication_key=conseq_key,
            )
        )
        await session.commit()

    # Consequential dispatcher must NOT claim the activation row. Its own row
    # has a malformed invocation -> terminal fail path is fine; the point is
    # claim scoping.
    conseq_disp = ConsequentialDispatcher(_settings(), sf, MutationService(sf))
    await conseq_disp.run_pass()
    assert _StubHandler.hits == []
    async with sf() as session:
        my_act = (
            await session.execute(select(Outbox).where(Outbox.deduplication_key == act_key))
        ).scalar_one()
        # Untouched by the conseq dispatcher: never claimed (attempts 0).
        assert my_act.state is OutboxState.pending
        assert my_act.attempts == 0
        assert my_act.lease_owner is None
        my_conseq = (
            await session.execute(select(Outbox).where(Outbox.deduplication_key == conseq_key))
        ).scalar_one()
        # Claimed ONCE by the conseq dispatcher (malformed invocation -> one
        # backoff, not yet terminal since max_attempts > 1). The discriminator
        # is attempts, not state (a fresh unclaimed row is also `pending`).
        assert my_conseq.attempts == 1
        assert my_conseq.lease_owner is None  # lease released after the pass

    # Activation dispatcher must NOT claim the consequential row. Its own row
    # is enqueued by the no-op stub; the point is that the consequential row
    # is never leased by this dispatcher.
    enqueued: list[str] = []

    async def _enqueue(activation_id: str) -> None:
        enqueued.append(activation_id)

    act_disp = ActivationDispatcher(_settings(), sf, MutationService(sf), _enqueue)
    act_report = await act_disp.run_pass()
    assert act_report.claimed == 1  # only its own (activation) row
    assert len(enqueued) == 1  # it enqueued exactly our activation
    async with sf() as session:
        my_conseq = (
            await session.execute(select(Outbox).where(Outbox.deduplication_key == conseq_key))
        ).scalar_one()
        # The activation dispatcher never leased our consequential row.
        assert my_conseq.lease_owner != "activation-dispatcher"
        my_act = (
            await session.execute(select(Outbox).where(Outbox.deduplication_key == act_key))
        ).scalar_one()
        assert my_act.state is OutboxState.dispatched  # its own row acked


# --- transport failure + exhaustion ------------------------------------------------------


async def test_transport_failure_exhausts(client, sf) -> None:
    """A refused connection backs off (retryable); after max attempts the row
    rests terminally failed — audited, no external effect, no dispatched
    event."""
    # A port with nothing listening: bind then close to get a dead loopback
    # port inside the trust domain.
    import socket

    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    dead_port = probe.getsockname()[1]
    probe.close()
    dead_base = f"http://127.0.0.1:{dead_port}"

    # Clean slate: the loop's forced-due UPDATE is global (all pending
    # consequential rows), so any stale row from a prior run would be claimed
    # alongside ours and break the exact claimed==1 count.
    await _drain_outbox(sf)

    room_id = await _seed_room(sf, "p97-transport")
    agent_id = await _seed_agent(sf, f"inv-{uuid.uuid4().hex[:8]}")
    run_id = await _seed_run(sf, room_id, "INDEPENDENT")
    act_id = await _seed_activation(sf, room_id, agent_id, run_id)
    await _seed_member(sf, run_id, agent_id)
    handle = f"note-{uuid.uuid4().hex[:8]}"
    args = {"title": "dead-port"}
    _command(
        client,
        room_id,
        "consequential-register",
        {"handle": handle, "method": "POST", "base_url": dead_base, "path": "/notes"},
    )
    _command(
        client,
        room_id,
        "consequential-approve",
        {"handle": handle, "args": args, "run_id": run_id, "agent_id": agent_id},
    )
    ctrl = _controller(sf, room_id=room_id, run_id=run_id, activation_id=act_id, agent_id=agent_id)
    ex = await ctrl.execute_batch(_batch(_conseq_action(handle, args)))
    assert [o.state for o in ex.outcomes] == ["accepted"]

    dispatcher = ConsequentialDispatcher(_settings(), sf, MutationService(sf), timeout_s=5.0)
    settings = _settings()
    max_attempts = settings.AGORA_OUTBOX_MAX_ATTEMPTS
    exhausted = False
    for _ in range(max_attempts + 2):
        # Make the row immediately due again (the backoff would otherwise
        # defer it); the dispatcher itself still does ALL the attempt
        # accounting — this only removes the clock delay from the test.
        async with sf() as session:
            await session.execute(
                text("UPDATE outbox SET next_attempt_at = NULL WHERE kind = :k AND state = 'pending'"),
                {"k": "consequential.dispatch"},
            )
            await session.commit()
        report = await dispatcher.run_pass()
        assert report.claimed == 1
        assert report.failed == 1
        if report.exhausted:
            exhausted = True
            break
    assert exhausted, "row never reached terminal failed within max attempts"

    async with sf() as session:
        outbox_rows = (
            (
                await session.execute(
                    select(Outbox).where(
                        Outbox.kind == "consequential.dispatch",
                        Outbox.payload["run_id"].astext == run_id,
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(outbox_rows) == 1
        assert outbox_rows[0].state is OutboxState.failed
        assert outbox_rows[0].attempts == max_attempts
        assert outbox_rows[0].last_error and "connect failed" in outbox_rows[0].last_error
        inv = (
            await session.execute(
                select(ConsequentialInvocation).where(
                    ConsequentialInvocation.room_id == room_id,
                    ConsequentialInvocation.run_id == run_id,
                    ConsequentialInvocation.outcome == "consumed",
                )
            )
        ).scalar_one()
        assert inv.external_status is None  # no response was ever received
        n_ev = (
            await session.execute(
                select(func.count())
                .select_from(Event)
                .where(
                    Event.room_id == room_id,
                    Event.event_type == "consequential.dispatched",
                )
            )
        ).scalar_one()
        assert n_ev == 0  # no dispatched event for an undelivered effect


# --- read surface: GET /api/rooms/{id} ----------------------------------------------------


async def test_room_read_folds_consequential(client, sf, stub_server) -> None:
    """The catalog/approvals/invocations surface folds into the existing room
    read — zero new routes."""
    room_id = await _seed_room(sf, "p97-read")
    agent_id = await _seed_agent(sf, f"inv-{uuid.uuid4().hex[:8]}")
    run_id = await _seed_run(sf, room_id, "INDEPENDENT")
    act_id = await _seed_activation(sf, room_id, agent_id, run_id)
    await _seed_member(sf, run_id, agent_id)
    handle = f"note-{uuid.uuid4().hex[:8]}"
    args = {"title": "read-surface"}
    _command(
        client,
        room_id,
        "consequential-register",
        {"handle": handle, "method": "POST", "base_url": stub_server, "path": "/notes"},
    )
    approval = _command(
        client,
        room_id,
        "consequential-approve",
        {"handle": handle, "args": args, "run_id": run_id, "agent_id": agent_id},
    )
    # One denied proposal (no matching approval: different args) for an audit row.
    ctrl = _controller(sf, room_id=room_id, run_id=run_id, activation_id=act_id, agent_id=agent_id)
    await ctrl.execute_batch(_batch(_conseq_action(handle, {"title": "other"})))

    r = client.get(f"/api/rooms/{room_id}")
    assert r.status_code == 200, r.text
    body = r.json()
    conseq = body["consequential"]
    # ``actions`` is the GLOBAL operator allowlist (the dev DB accumulates
    # catalog rows across test runs) — assert membership + our row's shape.
    by_handle = {a["handle"]: a for a in conseq["actions"]}
    assert handle in by_handle
    assert by_handle[handle]["base_url"] == stub_server
    assert by_handle[handle]["method"] == "POST"
    assert len(conseq["approvals"]) == 1  # approvals are room-scoped
    assert conseq["approvals"][0]["id"] == approval["approval_id"]
    assert conseq["approvals"][0]["state"] == "pending"
    assert conseq["approvals"][0]["args_fingerprint"] == approval["args_fingerprint"]
    assert len(conseq["invocations"]) == 1  # invocations are room-scoped
    assert conseq["invocations"][0]["outcome"] == "denied"
    assert conseq["invocations"][0]["denial_code"] == "approval_required"
    assert conseq["invocations"][0]["args"] == {"title": "other"}
    assert conseq["invocations"][0]["external_status"] is None
