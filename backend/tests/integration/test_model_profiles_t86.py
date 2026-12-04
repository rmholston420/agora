"""T8.6 (spec §7.1): model-profile routes resolve by id OR unique name.

The ``/{profile_id}`` GET (and PATCH / capability-test) accept the canonical
UUID id **or** a unique profile name (ergonomics for the benchmark harness and
operators, who know "dev-default" rather than the UUID). The root defect this
closes: a non-UUID ref hit the UUID-typed ``id`` column straight and Postgres
returned a 500 instead of a stable 404.

Live (TestClient + compose Postgres on 127.0.0.1:5435, integration marker):
  - GET by id still works (back-compat).
  - GET by name returns the same profile (200, id matches the created row).
  - GET by a name that matches no profile -> stable 404 (not 500).
  - GET by an unparseable, non-UUID, non-name ref -> stable 404 (not 500).
  - capability-test resolves a name ref to the canonical id BEFORE the
    effect_key/receipt, so name- and id-form of the same profile share one
    idempotency key (a replay of either form returns the original 202 body).
"""

from __future__ import annotations

import os
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from agora.db.models import (
    CapabilityTestJob,
    ModelControlVerification,
    ModelProfile,
    ModelProfileVersion,
)
from agora.db.session import make_engine, make_session_factory
from agora.main import create_app
from agora.settings import AgoraSettings

pytestmark = [pytest.mark.integration]

TOKEN = "op-2x8k4m9p2q7w5e3r1t6y4u8o3i9a5s2d7g1h6j4k8m3"
HOST = "127.0.0.1:8400"
DB_URL = os.environ.get("AGORA_DATABASE_URL", "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora")


def _settings(**over: Any) -> AgoraSettings:
    base: dict[str, Any] = dict(
        _env_file=None,
        AGORA_ENV="dev",
        AGORA_API_HOST="127.0.0.1",
        AGORA_MODEL_FAKE=True,
        AGORA_MODEL_BASE_URL="http://127.0.0.1:9/v1",
        AGORA_OPERATOR_TOKEN=TOKEN,
        AGORA_DATABASE_URL=DB_URL,
        AGORA_ALLOWED_HOSTS="127.0.0.1:8400",
        AGORA_ALLOWED_ORIGINS="http://127.0.0.1:8400",
        AGORA_TRUSTED_LOCAL_HOSTS="127.0.0.1",
    )
    base.update(over)
    return AgoraSettings(**base)  # type: ignore[arg-type]


@pytest.fixture(scope="module")
def client():
    app = create_app(_settings())
    with TestClient(app, headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


@pytest.fixture(scope="module")
def engine():
    return make_engine(_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


@pytest.fixture(scope="module")
def profile(client, session_factory):
    """Create one profile, remember its id + name, and clean up after the
    module so repeated runs don't collide on a stable name."""
    name = f"t86-{uuid.uuid4().hex[:10]}"
    r = client.post(
        "/api/model-profiles",
        headers={"Idempotency-Key": f"t86-{uuid.uuid4().hex}"},
        json={
            "name": name,
            "endpoint": "http://127.0.0.1:8090/v1",
            "model_id": "qwen3.8-27b-code",
            "temperature": 0.4,
            "top_p": 1.0,
            "input_limit": 131072,
            "output_limit": 8192,
            "output_mode": "chat",
        },
    )
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    yield {"id": pid, "name": name}

    async def _cleanup() -> None:
        async with session_factory() as s:
            from sqlalchemy import update

            # model_profiles.current_version FK-references the version rows —
            # NULL it first, then delete versions, then the profile.
            await s.execute(update(ModelProfile).where(ModelProfile.id == pid).values(current_version=None))
            await s.execute(delete(ModelProfileVersion).where(ModelProfileVersion.profile_id == pid))
            await s.execute(delete(ModelProfile).where(ModelProfile.id == pid))
            await s.commit()

    import asyncio

    asyncio.run(_cleanup())


def test_get_by_id(client, profile):
    r = client.get(f"/api/model-profiles/{profile['id']}")
    assert r.status_code == 200, r.text
    assert r.json()["id"] == profile["id"]


def test_get_by_name_returns_same_profile(client, profile):
    r = client.get(f"/api/model-profiles/{profile['name']}")
    assert r.status_code == 200, r.text
    assert r.json()["id"] == profile["id"]
    assert r.json()["name"] == profile["name"]


def test_get_unknown_name_is_404_not_500(client):
    r = client.get(f"/api/model-profiles/no-such-profile-{uuid.uuid4().hex[:8]}")
    assert r.status_code == 404, r.text


def test_get_unparseable_ref_is_404_not_500(client):
    # Not a UUID, not a registered name: must be a stable 404, never a 500
    # from the UUID-typed column lookup.
    r = client.get("/api/model-profiles/definitely-not-a-uuid-or-name")
    assert r.status_code == 404, r.text


def test_capability_test_name_and_id_share_idempotency_key(client, profile, session_factory):
    """Resolving the name to the canonical id BEFORE the effect_key means the
    id-form and name-form of the same profile hit one key. The second call
    (different ref form, same underlying profile) is a replay of the first."""
    key = f"t86-cap-{uuid.uuid4().hex}"
    # id-form first
    r1 = client.post(f"/api/model-profiles/{profile['id']}/capability-test", headers={"Idempotency-Key": key})
    assert r1.status_code == 202, r1.text
    body1 = r1.json()
    assert body1["profile_id"] == profile["id"]

    # name-form of the SAME profile, SAME key -> replay, byte-identical 202
    r2 = client.post(
        f"/api/model-profiles/{profile['name']}/capability-test", headers={"Idempotency-Key": key}
    )
    assert r2.status_code == 202, r2.text
    assert r2.json() == body1, "name-form replay must return the original id-form 202 body"

    # clean up the pending job so it doesn't leak into the shared dev DB
    import asyncio

    job_ref = body1["job_ref"]

    async def _cleanup() -> None:
        async with session_factory() as s:
            await s.execute(delete(CapabilityTestJob).where(CapabilityTestJob.id == job_ref))
            await s.commit()

    asyncio.run(_cleanup())


# --- ADR-0079: sampling-control verification records (gate open path) ---------


def _verify_body(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "control": "top_k",
        "verdict": "verified",
        "reason": "A/B: top_k=40 changed the completion vs top_k=0 (clear divergence)",
        "evidence": {"draw_a": "…", "draw_b": "…", "divergence": 0.42},
        "lane": "http://127.0.0.1:8090/v1",  # matches the fixture profile's endpoint
        "model": "qwen3.8-27b-code",  # matches the fixture profile's model_id
        "run_utc": "2026-12-04T00:00:00Z",
    }
    base.update(over)
    return base


def test_verify_control_post_then_list_lane_match(client, profile, session_factory):
    """A `verified` record measured on the profile's own lane/model is stored
    and shows ``lane_match: true`` (the gate would honor it)."""
    key = f"t86-verify-{uuid.uuid4().hex}"
    r = client.post(
        f"/api/model-profiles/{profile['id']}/verify-control",
        headers={"Idempotency-Key": key},
        json=_verify_body(),
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["control"] == "top_k"
    assert body["verdict"] == "verified"
    assert body["lane_match"] is True, "record on the profile's own lane/model must match"
    rec_id = body["id"]

    # GET .../verifications lists it (same lane_match).
    g = client.get(f"/api/model-profiles/{profile['id']}/verifications")
    assert g.status_code == 200, g.text
    rows = [row for row in g.json() if row["id"] == rec_id]
    assert len(rows) == 1
    assert rows[0]["lane_match"] is True

    async def _cleanup() -> None:
        async with session_factory() as s:
            await s.execute(delete(ModelControlVerification).where(ModelControlVerification.id == rec_id))
            await s.commit()

    import asyncio

    asyncio.run(_cleanup())


def test_not_verified_and_wrong_lane_are_stored_but_do_not_open(client, profile, session_factory):
    """The audit trail, precisely: ``lane_match`` is a RELEVANCE flag.
    - a `not_verified` verdict measured on the CORRECT lane/model is still
      relevant (``lane_match: true``) — it concludes the control does NOT work,
      but it opens nothing (the gate needs verdict == verified too).
    - a `verified` verdict measured on a DIFFERENT lane/model is NOT relevant
      (``lane_match: false``) — its evidence does not apply to this target.
    Both are stored and listed; neither opens the gate."""
    correct_lane_not_verified: str | None = None
    wrong_lane_verified: str | None = None
    for body in (
        _verify_body(control="min_p", verdict="not_verified", reason="A/B ambiguous: no divergence"),
        _verify_body(control="presence_penalty", lane="http://127.0.0.1:8092/v1", model="other-model"),
    ):
        r = client.post(
            f"/api/model-profiles/{profile['id']}/verify-control",
            headers={"Idempotency-Key": f"t86-verify-{uuid.uuid4().hex}"},
            json=body,
        )
        assert r.status_code == 201, r.text
        b = r.json()
        if body["verdict"] == "not_verified":
            # Correct lane/model + a not-verified verdict: relevant, but opens nothing.
            assert b["lane_match"] is True, "correct lane/model = relevant regardless of verdict"
            correct_lane_not_verified = b["id"]
        else:
            # Different lane/model: not relevant, even though the verdict is verified.
            assert b["lane_match"] is False, "evidence from another lane/model must not transfer"
            wrong_lane_verified = b["id"]

    # Both are visible on the read surface (audit) with the right relevance flag.
    g = client.get(f"/api/model-profiles/{profile['id']}/verifications")
    assert g.status_code == 200, g.text
    listed = {row["id"]: row for row in g.json()}
    assert listed[correct_lane_not_verified]["lane_match"] is True
    assert listed[correct_lane_not_verified]["verdict"] == "not_verified"
    assert listed[wrong_lane_verified]["lane_match"] is False
    assert listed[wrong_lane_verified]["verdict"] == "verified"

    ids = [correct_lane_not_verified, wrong_lane_verified]

    async def _cleanup() -> None:
        async with session_factory() as s:
            await s.execute(delete(ModelControlVerification).where(ModelControlVerification.id.in_(ids)))
            await s.commit()

    import asyncio

    asyncio.run(_cleanup())


def test_verify_control_is_idempotent_replay_byte_identical(client, profile, session_factory):
    """House idempotency rule: a replay of the same Idempotency-Key + body
    returns the ORIGINAL record byte-identical (201) and stores exactly one
    row."""
    key = f"t86-verify-{uuid.uuid4().hex}"
    body = _verify_body(control="min_p")
    r1 = client.post(
        f"/api/model-profiles/{profile['id']}/verify-control",
        headers={"Idempotency-Key": key},
        json=body,
    )
    assert r1.status_code == 201, r1.text
    r2 = client.post(
        f"/api/model-profiles/{profile['id']}/verify-control",
        headers={"Idempotency-Key": key},
        json=body,
    )
    assert r2.status_code == 201, r2.text
    assert r2.json() == r1.json(), "replay must return the original 201 body byte-identical"

    # Exactly one row stored.
    g = client.get(f"/api/model-profiles/{profile['id']}/verifications")
    rows = [row for row in g.json() if row["id"] == r1.json()["id"]]
    assert len(rows) == 1, "replay must not store a second row"
    rec_id = r1.json()["id"]

    async def _cleanup() -> None:
        async with session_factory() as s:
            await s.execute(delete(ModelControlVerification).where(ModelControlVerification.id == rec_id))
            await s.commit()

    import asyncio

    asyncio.run(_cleanup())
