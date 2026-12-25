"""INT-EV-02 schema tests (hermetic DB, ORM create_all).

Proves the ADR-0093 additive tables persist, Assessment carries a
rubric-versioned appraisal profile, and the GAL feature flags default
off. Existing rows/APIs are untouched (additive-only migration).
"""

from __future__ import annotations

import os
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from agora.db.models import (
    Agent,
    Assessment,
    DependencyEdge,
    EvidenceRelation,
    ModelDefinition,
    ModelRun,
    Room,
    RoomMode,
    RoomStatus,
    RubricVersion,
    Run,
    RunState,
)
from agora.db.session import session_scope
from agora.main import create_app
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


def test_gal_schema_tables_and_appraisal_profile(client: TestClient) -> None:
    import anyio

    rid, runid = str(uuid.uuid4()), str(uuid.uuid4())

    async def _run() -> None:
        factory = client.app.state.session_factory
        async with session_scope(factory) as session:
            session.add(
                Agent(
                    id=str(uuid.uuid4()),
                    handle=f"gal-{rid}",
                    display_name=f"gal-{rid}",
                    default_role="investigator",
                    tool_permissions={},
                    enabled=True,
                )
            )
            await session.flush()
            session.add(
                Room(
                    id=rid,
                    title=f"gal-{rid}",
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
            rubric = RubricVersion(
                id=str(uuid.uuid4()),
                name="gal-source",
                version=f"schema-{rid[:8]}",
                kind="source",
                definition={"dimensions": ["S1", "S2"]},
                status="active",
            )
            session.add(rubric)
            await session.flush()
            session.add(
                DependencyEdge(
                    id=str(uuid.uuid4()),
                    room_id=rid,
                    edge_type="uses_sample",
                    source_type="source_version",
                    source_id=str(uuid.uuid4()),
                    target_type="source_version",
                    target_id=str(uuid.uuid4()),
                    basis={"locator": "methods p.3"},
                    verified=False,
                    assessor="operator",
                )
            )
            definition = ModelDefinition(
                id=str(uuid.uuid4()),
                plugin_id="p1-finite-exact",
                version=f"schema-{rid[:8]}",
                input_schema={"counts": "list[int]"},
                output_schema={"posterior": "list[float]"},
            )
            session.add(definition)
            await session.flush()
            model_run = ModelRun(
                id=str(uuid.uuid4()),
                room_id=rid,
                run_id=runid,
                definition_id=definition.id,
                manifest={"rubric_version": "1.0.0", "seed": 7},
                seed=7,
            )
            session.add(model_run)
            assessment = Assessment(
                id=str(uuid.uuid4()),
                target_type="claim",
                target_id=str(uuid.uuid4()),
                target_version="1",
                reviewer="reviewer-1",
                verdict="supported",
                rubric_version="1.0.0",
                profile={"confidence": "moderate", "dimensions": {"S1": "met"}},
                scope_claim_ids=[str(uuid.uuid4())],
                critical_flags=[],
                blind=True,
                adjudication={"rounds": 1},
            )
            session.add(assessment)
            await session.flush()
            rubric_id, definition_id, assessment_id = rubric.id, definition.id, assessment.id

        async with session_scope(factory) as session:
            got_rubric = (
                await session.execute(select(RubricVersion).where(RubricVersion.id == rubric_id))
            ).scalar_one()
            assert got_rubric.status == "active"
            assert got_rubric.definition["dimensions"] == ["S1", "S2"]
            got_run = (await session.execute(select(ModelRun).where(ModelRun.run_id == runid))).scalar_one()
            assert got_run.definition_id == definition_id
            assert got_run.manifest["rubric_version"] == "1.0.0"
            got_assessment = (
                await session.execute(select(Assessment).where(Assessment.id == assessment_id))
            ).scalar_one()
            assert got_assessment.profile["confidence"] == "moderate"
            assert got_assessment.blind is True
            edges = (
                (await session.execute(select(DependencyEdge).where(DependencyEdge.room_id == rid)))
                .scalars()
                .all()
            )
            assert len(edges) == 1
            assert edges[0].verified is False

    anyio.run(_run)


def test_gal_relation_values_and_flags_default_off() -> None:
    assert {r.value for r in EvidenceRelation} >= {
        "supports",
        "challenges",
        "context",
        "contradicts",
        "nondiagnostic",
        "mixed",
        "unclear",
    }
    settings = _settings()
    assert settings.AGORA_FEATURE_EVIDENCE_APPRAISAL is False
    assert settings.AGORA_FEATURE_STATISTICS is False
