"""ADR-0090 phase 2: proposal lifecycle — propose -> freeze -> record.

Hermetic scratch DB (conftest). No :8090, no model calls: the service
and API are mechanical. Seeds via ORM inserts, then exercises the
operator API for approve + result recording.
"""

from __future__ import annotations

import os
import uuid

import pytest
from fastapi.testclient import TestClient

from agora.core.errors import DomainError
from agora.db.models import Agent, Claim, ExperimentProposalState, Room, RoomMode, RoomStatus, Run, RunState
from agora.db.session import session_scope
from agora.main import create_app
from agora.services import experiments as exp_svc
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


def _plan_payload(claim_id: str, **overrides):
    payload = {
        "kind": "simulation",
        "claim_id": claim_id,
        "hypothesis": "Retrieval rounds raise contradiction detection.",
        "prediction": "Arm A detects >= 2x the pairs of Arm B.",
        "null": "Round count has no effect on pairs detected.",
        "arms": [{"name": "A", "params": {"rounds": 5}}, {"name": "B", "params": {"rounds": 1}}],
        "metrics": ["pairs_detected", "stale_cited"],
        "threshold": 2.0,
        "seeds": [1, 2, 3],
        "budget_tokens": 100_000,
        "max_wall_seconds": 3600,
        "egress_allowlist": ["127.0.0.1:8090"],
        "gpu_exclusive": False,
        "sandbox_only": True,
    }
    payload.update(overrides)
    return payload


async def _seed(client: TestClient) -> tuple[str, str, str, str]:
    rid, aid, cid, runid = (str(uuid.uuid4()) for _ in range(4))
    async with session_scope(client.app.state.session_factory) as session:
        session.add(
            Agent(
                id=aid,
                handle=f"exp-{rid}",
                display_name=f"exp-{rid}",
                default_role="investigator",
                tool_permissions={},
                enabled=True,
            )
        )
        await session.flush()
        session.add(
            Room(
                id=rid,
                title=f"exp-{rid}",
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
    return rid, aid, cid, runid


def test_propose_freeze_record_lifecycle(client: TestClient) -> None:
    import anyio

    rid, aid, cid, runid = anyio.run(_seed, client)

    async def _propose():
        async with session_scope(client.app.state.session_factory) as session:
            return await exp_svc.propose_experiment(
                session,
                room_id=rid,
                run_id=runid,
                claim_id=cid,
                author=aid,
                payload=_plan_payload(cid),
            )

    row = anyio.run(_propose)
    assert row.state == ExperimentProposalState.proposed
    assert row.plan_hash is None

    r = client.post(f"/api/experiments/{row.id}/approve")
    assert r.status_code == 200, r.text
    assert r.json()["state"] == "frozen"
    assert len(r.json()["plan_hash"]) == 64

    # Double-approve is rejected (state guard, fail-closed).
    assert client.post(f"/api/experiments/{row.id}/approve").status_code == 422

    r = client.post(
        f"/api/experiments/{row.id}/result",
        json={"status": "completed", "measurements": {"pairs_detected": 3.0}, "evidence_refs": ["ev-1"]},
    )
    assert r.status_code == 201, r.text
    assert r.json()["decision"] == "supports"

    runs = client.get(f"/api/experiments/{row.id}/runs").json()
    assert len(runs) == 1 and runs[0]["status"] == "completed"


def test_launch_enqueues_frozen_proposal_only(client: TestClient) -> None:
    import anyio

    rid, aid, cid, runid = anyio.run(_seed, client)

    async def _propose(payload):
        async with session_scope(client.app.state.session_factory) as session:
            return await exp_svc.propose_experiment(
                session, room_id=rid, run_id=runid, claim_id=cid, author=aid, payload=payload
            )

    queued: list[tuple[str, bool]] = []

    async def fake_enqueuer(proposal_id, *, gpu_exclusive):
        queued.append((proposal_id, gpu_exclusive))

    client.app.state.experiment_enqueuer = fake_enqueuer
    try:
        # Proposed (unfrozen) proposals cannot launch.
        row = anyio.run(_propose, _plan_payload(cid))
        assert client.post(f"/api/experiments/{row.id}/launch").status_code == 422
        assert queued == []

        # Frozen proposals enqueue, carrying the plan's gpu_exclusive flag.
        assert client.post(f"/api/experiments/{row.id}/approve").status_code == 200
        r = client.post(f"/api/experiments/{row.id}/launch")
        assert r.status_code == 202, r.text
        assert r.json() == {
            "proposal_id": row.id,
            "plan_hash": r.json()["plan_hash"],
            "state": "frozen",
            "queued": True,
            "gpu_exclusive": False,
        }
        assert queued == [(row.id, False)]

        gpu_row = anyio.run(_propose, _plan_payload(cid, gpu_exclusive=True))
        assert client.post(f"/api/experiments/{gpu_row.id}/approve").status_code == 200
        assert client.post(f"/api/experiments/{gpu_row.id}/launch").status_code == 202
        assert queued[-1] == (gpu_row.id, True)
    finally:
        del client.app.state.experiment_enqueuer


def test_infeasible_proposal_recorded_not_rejected(client: TestClient) -> None:
    import anyio

    rid, aid, cid, runid = anyio.run(_seed, client)

    async def _propose():
        async with session_scope(client.app.state.session_factory) as session:
            return await exp_svc.propose_experiment(
                session,
                room_id=rid,
                run_id=runid,
                claim_id=cid,
                author=aid,
                payload=_plan_payload(cid, prediction=""),
            )

    row = anyio.run(_propose)
    assert row.state == ExperimentProposalState.infeasible
    assert "prediction_missing" in row.feasibility["denials"]

    with pytest.raises(DomainError):

        async def _approve():
            async with session_scope(client.app.state.session_factory) as session:
                await exp_svc.approve_and_freeze(session, row.id)

        anyio.run(_approve)


def test_result_rejects_undeclared_metric(client: TestClient) -> None:
    import anyio

    rid, aid, cid, runid = anyio.run(_seed, client)

    async def _propose():
        async with session_scope(client.app.state.session_factory) as session:
            row = await exp_svc.propose_experiment(
                session,
                room_id=rid,
                run_id=runid,
                claim_id=cid,
                author=aid,
                payload=_plan_payload(cid),
            )
            await exp_svc.approve_and_freeze(session, row.id)
            return row.id

    pid = anyio.run(_propose)
    r = client.post(
        f"/api/experiments/{pid}/result",
        json={
            "status": "completed",
            "measurements": {"pairs_detected": 3.0, "invented": 1.0},
            "evidence_refs": ["ev-1"],
        },
    )
    assert r.status_code == 422, r.text
