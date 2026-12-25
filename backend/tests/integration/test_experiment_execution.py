"""ADR-0090 phase 3: frozen proposal -> sandboxed execution -> recorded run.

Hermetic scratch DB. Simulation kind only (no model calls, no network):
the executor is deterministic per seed, so the decision is reproducible.
"""

from __future__ import annotations

import os
import uuid

import pytest
from fastapi.testclient import TestClient

from agora.db.models import Agent, Claim, Room, RoomMode, RoomStatus, Run, RunState
from agora.db.session import session_scope
from agora.main import create_app
from agora.services import experiments as exp_svc
from agora.services.experiment_execution import execute_frozen_proposal
from agora.settings import AgoraSettings

pytestmark = [pytest.mark.integration]

HOST = "127.0.0.1:8400"
TOKEN = "op-9f4t7m2q5w8e1r6t3y7u0i4o8p2a5s9d4g8h1j5t9u3y7i1o5p9a3s7d"
DB_URL = os.environ.get("AGORA_DATABASE_URL", "postgresql+asyncpg://agora:***@127.0.0.1:5435/agora")


def _settings() -> AgoraSettings:
    return AgoraSettings(
        _env_file=None,
        AGORA_ENV="dev",
        AGORA_API_HOST="127.0.0.1",
        AGORA_MODEL_FAKE=True,
        AGORA_MODEL_BASE_URL="http://127.0.0.1:9/v1",
        AGORA_OPERATOR_TOKEN=TOKEN,
        AGORA_DATABASE_URL=DB_URL,
        AGORA_ALLOWED_HOSTS="127.0.0.1:8400",
        AGORA_ALLOWED_ORIGINS="http://127.0.0.1:8400",
    )  # type: ignore[arg-type]


@pytest.fixture(scope="module")
def client():
    with TestClient(create_app(_settings()), headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


async def _seed_frozen(client: TestClient) -> str:
    rid, aid, cid, runid = (str(uuid.uuid4()) for _ in range(4))
    async with session_scope(client.app.state.session_factory) as session:
        session.add(
            Agent(
                id=aid,
                handle=f"exe-{rid}",
                display_name=f"exe-{rid}",
                default_role="investigator",
                tool_permissions={},
                enabled=True,
            )
        )
        await session.flush()
        session.add(
            Room(
                id=rid,
                title=f"exe-{rid}",
                mode=RoomMode.research,
                status=RoomStatus.idle,
                control_epoch=0,
                last_seq=1,
            )
        )
        await session.flush()
        session.add(
            Run(id=runid, room_id=rid, state=RunState.active, phase="FRAMING", config_snapshot={}, budget={})
        )
        await session.flush()
        session.add(Claim(id=cid, room_id=rid, run_id=runid, author="op", current_version="1"))
        await session.flush()
    payload = {
        "kind": "simulation",
        "claim_id": cid,
        "hypothesis": "Retrieval rounds raise contradiction detection.",
        "prediction": "Arm A detects >= 2x the pairs of Arm B.",
        "null": "Round count has no effect on pairs detected.",
        "arms": [{"name": "A", "params": {"rounds": 5}}, {"name": "B", "params": {"rounds": 1}}],
        "metrics": ["pairs_detected", "stale_cited"],
        "threshold": 2.0,
        "seeds": [1, 2, 3],
        "budget_tokens": 100_000,
        "max_wall_seconds": 120,
        "egress_allowlist": [],
        "gpu_exclusive": False,
        "sandbox_only": True,
    }
    async with session_scope(client.app.state.session_factory) as session:
        row = await exp_svc.propose_experiment(
            session, room_id=rid, run_id=runid, claim_id=cid, author=aid, payload=payload
        )
        await exp_svc.approve_and_freeze(session, row.id)
        return row.id


def test_execute_frozen_proposal_records_run(client: TestClient) -> None:
    import anyio

    pid = anyio.run(_seed_frozen, client)
    run = anyio.run(execute_frozen_proposal, client.app.state.session_factory, pid)
    assert run.status.value == "completed"
    assert run.proposal_id == pid
    assert set(run.measurements) == {"pairs_detected", "stale_cited"}
    assert run.evidence_refs == [f"experiment:{pid}:{run.plan_hash}"]
    assert run.decision in ("supports", "does_not_support")


def test_execute_unfrozen_proposal_rejected(client: TestClient) -> None:
    import anyio

    from agora.core.errors import DomainError

    rid, aid, cid, runid = (str(uuid.uuid4()) for _ in range(4))

    async def _seed_unfrozen() -> str:
        async with session_scope(client.app.state.session_factory) as session:
            session.add(
                Agent(
                    id=aid,
                    handle=f"unf-{rid}",
                    display_name=f"unf-{rid}",
                    default_role="investigator",
                    tool_permissions={},
                    enabled=True,
                )
            )
            await session.flush()
            session.add(
                Room(
                    id=rid,
                    title=f"unf-{rid}",
                    mode=RoomMode.research,
                    status=RoomStatus.idle,
                    control_epoch=0,
                    last_seq=1,
                )
            )
            await session.flush()
            session.add(
                Run(
                    id=runid,
                    room_id=rid,
                    state=RunState.active,
                    phase="FRAMING",
                    config_snapshot={},
                    budget={},
                )
            )
            await session.flush()
            session.add(Claim(id=cid, room_id=rid, run_id=runid, author="op", current_version="1"))
            await session.flush()
        return cid

    cid = anyio.run(_seed_unfrozen)

    async def _propose() -> str:
        payload = {
            "kind": "simulation",
            "claim_id": cid,
            "hypothesis": "Retrieval rounds raise contradiction detection.",
            "prediction": "Arm A detects >= 2x the pairs of Arm B.",
            "null": "Round count has no effect on pairs detected.",
            "arms": [{"name": "A", "params": {"rounds": 5}}, {"name": "B", "params": {"rounds": 1}}],
            "metrics": ["pairs_detected", "stale_cited"],
            "threshold": 2.0,
            "seeds": [1],
            "budget_tokens": 1000,
            "max_wall_seconds": 60,
            "egress_allowlist": [],
            "gpu_exclusive": False,
            "sandbox_only": True,
        }
        async with session_scope(client.app.state.session_factory) as session:
            row = await exp_svc.propose_experiment(
                session, room_id=rid, run_id=runid, claim_id=cid, author=aid, payload=payload
            )
            return row.id

    pid = anyio.run(_propose)
    with pytest.raises(DomainError):
        anyio.run(execute_frozen_proposal, client.app.state.session_factory, pid)
