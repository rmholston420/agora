"""INT-EV-03 appraisal service integration tests (hermetic DB)."""

from __future__ import annotations

import os
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from agora.db.models import Assessment
from agora.db.session import session_scope
from agora.main import create_app
from agora.services import appraisal as svc
from agora.settings import AgoraSettings

pytestmark = [pytest.mark.integration]

HOST = "127.0.0.1:8400"
TOKEN = "op-9f4t7m2q5w8e1r6t3y7u0i4o8p2a5s9d4g8h1j5t9u3y1o5p9a3s7d"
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
    with TestClient(
        create_app(_settings()),
        headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"},
    ) as c:
        yield c


PROFILE = {
    "dimensions": {
        "S1": "met",
        "S2": "met",
        "S3": "partial",
        "S4": "met",
        "S5": "met",
        "SU": "met",
    },
    "confidence": "moderate",
}


def test_propose_supersedes_prior_and_blind_masks(client: TestClient) -> None:
    import anyio

    target_id = str(uuid.uuid4())

    async def _run() -> None:
        factory = client.app.state.session_factory
        async with session_scope(factory) as session:
            created = await svc.seed_default_rubrics(session)
            assert len(created) == 2
            first = await svc.propose_appraisal(
                session,
                target_type="evidence",
                target_id=target_id,
                target_version=None,
                reviewer="reviewer-1",
                profile=PROFILE,
                rubric_version="1.0.0",
                kind="source",
                blind=True,
            )
            first_id = first.id
            assert first.verdict == "qualified"
            second = await svc.propose_appraisal(
                session,
                target_type="evidence",
                target_id=target_id,
                target_version=None,
                reviewer="reviewer-2",
                profile=PROFILE,
                rubric_version="1.0.0",
                kind="source",
                blind=True,
            )
            assert second.id != first_id

        async with session_scope(factory) as session:
            prior = (await session.execute(select(Assessment).where(Assessment.id == first_id))).scalar_one()
            assert prior.superseded_by is not None
            active = await svc.list_appraisals(session, target_id=target_id)
            assert len(active) == 1
            assert active[0]["id"] == second.id
            assert active[0]["reviewer"] == "blind"  # blind view masks identity
            adjudicated = await svc.adjudicate(
                session, assessment_id=second.id, reviewer="adjudicator", note="agree"
            )
            assert adjudicated.adjudication["rounds"] == 1
            assert adjudicated.adjudication["last"]["reviewer"] == "adjudicator"

    anyio.run(_run)
