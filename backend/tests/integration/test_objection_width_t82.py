"""T8.2 live-run defect: objections.requested_resolution must accept the full
width the action schema permits (ChallengeClaim.requested_resolution,
max_length=1000).

Run-2 (packaged live) CROSS_EXAM generations 4-5 died "workflow dead" because
the controller inserted a legitimate ~100-char model resolution into a
VARCHAR(64) column -> "value too long for character varying(64)". This test
inserts a 1000-char value (the schema's exact ceiling) through the real ORM
against the live compose Postgres and asserts it round-trips intact.

Live DB test (no mocks): the migration p98fix has widened the column to 1000;
if the column regressed to 64 this insert raises DataError and the test fails.
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from agora.db.models import (
    Claim,
    ClaimStatus,
    ClaimVersion,
    Confidence,
    Objection,
    ObjectionDisposition,
    Room,
    Run,
)
from agora.db.session import make_engine, make_session_factory
from agora.settings import load_settings

pytestmark = [pytest.mark.integration]


def _uid() -> str:
    return str(uuid.uuid4())  # UUID(as_uuid=False) columns take a canonical UUID string


@pytest.fixture(scope="module")
def engine():
    return make_engine(load_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


async def test_objection_resolution_accepts_1000_chars(session_factory) -> None:
    long_resolution = "R" + "x" * 999
    assert len(long_resolution) == 1000  # the exact schema ceiling

    claim_id = _uid()
    cv_id = _uid()
    obj_id = _uid()
    # claims.room_id + claims.run_id are real FKs — reuse existing room/run ids
    # (this test is about the objection column width, not room lifecycle).
    async with session_factory() as session:
        room_id = (await session.execute(select(Room.id).limit(1))).scalar_one_or_none()
        run_id = (await session.execute(select(Run.id).limit(1))).scalar_one_or_none()
    assert room_id is not None and run_id is not None, "dev DB must have a room + a run"

    async with session_factory() as session:
        session.add(
            Claim(
                id=claim_id,
                room_id=room_id,
                run_id=run_id,
                author="inv",
                current_version="1",
                withdrawn=False,
            )
        )
        await session.flush()
        session.add(
            ClaimVersion(
                id=cv_id,
                claim_id=claim_id,
                version="1",
                statement="The treatment produces a 3.2x effect.",
                confidence=Confidence.medium,
                computed_status=ClaimStatus.proposed,
            )
        )
        await session.flush()
        # The pre-fix column (VARCHAR(64)) raised DataError here on this insert.
        session.add(
            Objection(
                id=obj_id,
                target_claim_id=claim_id,
                target_claim_version_id=cv_id,
                author="critic",
                typed_issue="scope",
                rationale="The 3.2x figure is from a single in-vitro passage and does not generalize.",
                requested_resolution=long_resolution,
                disposition=ObjectionDisposition.open,
            )
        )
        await session.commit()

    # Round-trip: the full 1000 chars survived the DB, not truncated.
    async with session_factory() as session:
        row = (await session.execute(select(Objection).where(Objection.id == obj_id))).scalar_one()
    assert row.requested_resolution == long_resolution
    assert len(row.requested_resolution) == 1000
