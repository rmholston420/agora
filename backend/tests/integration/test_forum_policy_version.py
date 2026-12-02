"""SOC 5.3 / ADR-0076 acceptance: forum policy versions (create-and-activate).

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).
Reuses the room-creation + session-factory helpers of ``test_forum_soc3``
(same dev DB, same operator token, same drain-before-each convention).

Acceptance exercised here:
  (a) create a room, create a policy version with overrides
      ``{session_max_tokens: 12345, session_max_activations: 40}``, then
      create_session: the frozen ``forum_policy_snapshot`` carries the
      overridden values, ``source == "policy_version"``, and
      ``policy_version_id`` matches the row;
  (b) un-overridden fields equal the §4.1 defaults in the frozen snapshot;
  (c) a second version gets label ``v2`` and the room pointer moves to it;
  (d) validation failures return stable domain errors / 422: unknown key,
      wrong type (string for int), negative int, malformed fraction (num>den);
  (e) a room with NO policy version still freezes defaults with
      ``source == "defaults"`` (regression guard on the existing path);
  (f) the version row is immutable — no update endpoint exists (the API
      surface exposes no PUT/PATCH for policy versions).
"""

from __future__ import annotations

import os
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from agora.core import social as soc
from agora.db.models import ForumPolicyVersion, Room, Run
from agora.db.session import make_engine, make_session_factory
from agora.main import create_app
from agora.services.forum_sessions import FORUM_SESSION_KIND, ForumSessionService
from agora.settings import AgoraSettings
from tests.integration.test_forum_soc3 import _create_room, _members, forum_agents, runid

pytestmark = [pytest.mark.integration]

HOST = "127.0.0.1:8400"
TOKEN = "op-9f4t7m2q5w8e1r6t3y7u0i4o8p2a5s9d4g8h1j5t9u3y7i1o5p9a3s7d"
DB_URL = os.environ.get("AGORA_DATABASE_URL", "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora")


def _settings(*, forum_enabled: bool = True) -> AgoraSettings:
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
        AGORA_SOC_FORUM_ENABLED=forum_enabled,
    )  # type: ignore[arg-type]


@pytest.fixture(scope="module")
def client():
    app = create_app(_settings(forum_enabled=True))
    with TestClient(app, headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


@pytest.fixture(scope="module")
def engine():
    return make_engine(_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


@pytest.fixture(autouse=True)
async def _drain_before_each(session_factory):
    async with session_factory() as s:
        await s.execute(
            text("UPDATE activations SET state = 'cancelled' WHERE state IN ('queued','running')")
        )
        await s.execute(text("UPDATE wake_items SET state = 'consumed' WHERE state IN ('pending','claimed')"))
        await s.commit()
    yield


# --- helpers -------------------------------------------------------------------


def _mk_forums(session_factory) -> ForumSessionService:
    return ForumSessionService(session_factory, _settings(forum_enabled=True))


def _create_room_row(client: TestClient) -> dict:
    """A fresh 3-member open_forum room (returns the room dict)."""
    agents = forum_agents(client, ["investigator", "critic", "auditor"])
    room = _create_room(client, "open_forum", _members(agents, ["investigator", "critic", "auditor"])).json()
    assert room["status"] == "idle", room
    return room


async def _run_row(session_factory, run_id: str) -> Run:
    async with session_factory() as s:
        return (await s.execute(select(Run).where(Run.id == run_id))).scalar_one()


async def _room_row(session_factory, room_id: str) -> Room:
    async with session_factory() as s:
        return (await s.execute(select(Room).where(Room.id == room_id))).scalar_one()


async def _version_rows(session_factory, room_id: str) -> list[ForumPolicyVersion]:
    async with session_factory() as s:
        rows = (
            (
                await s.execute(
                    select(ForumPolicyVersion)
                    .where(ForumPolicyVersion.room_id == room_id)
                    .order_by(ForumPolicyVersion.created_at)
                )
            )
            .scalars()
            .all()
        )
    return list(rows)


async def _event_payload(session_factory, room_id: str, event_type: str) -> dict | None:
    async with session_factory() as s:
        row = (
            await s.execute(
                text(
                    "SELECT payload FROM events "
                    "WHERE room_id = :rid AND event_type = :et "
                    "ORDER BY room_seq DESC LIMIT 1"
                ),
                {"rid": room_id, "et": event_type},
            )
        ).one_or_none()
    return dict(row[0]) if row is not None else None


# --- (a) create + freeze into the session ---------------------------------------


async def test_create_policy_version_freezes_into_session(client: TestClient, session_factory) -> None:
    """(a) overrides land in the frozen ``forum_policy_snapshot`` of the NEXT
    session: values, source ``policy_version``, and the row id."""
    room = _create_room_row(client)
    overrides = {"session_max_tokens": 12345, "session_max_activations": 40}
    r = client.post(
        f"/api/rooms/{room['id']}/policy-versions",
        headers={"Idempotency-Key": f"fpv-{runid()}"},
        json=overrides,
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["version"] == "v1"
    assert body["accepted"] is True
    assert body["sha256"] == soc.canonical_policy_sha256(soc.validate_policy(overrides)), (
        "the row's sha256 must be the canonical JSON hash of the validated policy"
    )

    # The room pointer moved to the new row.
    room_row = await _room_row(session_factory, room["id"])
    assert room_row.current_policy_version_id == body["policy_version_id"]

    # The row itself is immutable + complete (defaults + overrides).
    rows = await _version_rows(session_factory, room["id"])
    assert len(rows) == 1
    row = rows[0]
    assert row.version == "v1"
    assert row.created_by == "operator"
    assert row.policy["session_max_tokens"] == 12345
    assert row.policy["session_max_activations"] == 40
    assert row.sha256 == body["sha256"]
    normalized_row = {k: (tuple(v) if isinstance(v, list) else v) for k, v in row.policy.items()}
    assert normalized_row == soc.validate_policy(overrides)

    # The durable event carries the version ref + sha256 ONLY (§7.4).
    ev = await _event_payload(session_factory, room["id"], "forum.policy_changed")
    assert ev is not None
    assert ev["version"] == "v1"
    assert ev["sha256"] == body["sha256"]
    assert "policy" not in ev, "the event must not embed the full policy JSON"

    # (b) create_session freezes THIS policy into the run snapshot.
    svc = _mk_forums(session_factory)
    result = await svc.create_session(room_id=room["id"])
    assert not hasattr(result, "error_code"), f"create_session failed: {result}"
    run = await _run_row(session_factory, result["run_id"])
    assert run.kind == FORUM_SESSION_KIND
    snap = run.forum_policy_snapshot
    assert snap["source"] == "policy_version"
    assert snap["policy_version_id"] == body["policy_version_id"]
    assert snap["policy"]["session_max_tokens"] == 12345
    assert snap["policy"]["session_max_activations"] == 40
    # The frozen session budget derives from the overridden policy.
    assert run.config_snapshot["budget"]["max_tokens"] == 12345
    assert run.config_snapshot["budget"]["max_activations"] == 40

    # (b2) un-overridden fields equal the §4.1 defaults in the frozen snapshot
    # (JSONB round-trips tuples as lists — normalize before comparing).
    normalized = {k: (tuple(v) if isinstance(v, list) else v) for k, v in snap["policy"].items()}
    for k, v in soc.default_policy().items():
        if k not in overrides:
            assert normalized[k] == v, f"un-overridden field {k} must equal the default"


# --- (c) second version -----------------------------------------------------------


async def test_second_version_is_v2_and_pointer_moves(client: TestClient, session_factory) -> None:
    room = _create_room_row(client)
    r1 = client.post(
        f"/api/rooms/{room['id']}/policy-versions",
        headers={"Idempotency-Key": f"fpv-{runid()}"},
        json={"session_max_tokens": 111},
    )
    assert r1.status_code == 201, r1.text
    v1_id = r1.json()["policy_version_id"]
    assert r1.json()["version"] == "v1"

    r2 = client.post(
        f"/api/rooms/{room['id']}/policy-versions",
        headers={"Idempotency-Key": f"fpv-{runid()}"},
        json={"session_max_tokens": 222},
    )
    assert r2.status_code == 201, r2.text
    assert r2.json()["version"] == "v2"
    assert r2.json()["policy_version_id"] != v1_id

    # The room pointer moved to v2; v1 is still present (immutability: both rows).
    room_row = await _room_row(session_factory, room["id"])
    assert room_row.current_policy_version_id == r2.json()["policy_version_id"]
    rows = await _version_rows(session_factory, room["id"])
    assert [x.version for x in rows] == ["v1", "v2"]
    assert rows[0].policy["session_max_tokens"] == 111, "v1 must be untouched"
    assert rows[1].policy["session_max_tokens"] == 222

    # The NEXT session freezes v2.
    svc = _mk_forums(session_factory)
    result = await svc.create_session(room_id=room["id"])
    assert not hasattr(result, "error_code"), result
    run = await _run_row(session_factory, result["run_id"])
    assert run.forum_policy_snapshot["policy_version_id"] == r2.json()["policy_version_id"]
    assert run.forum_policy_snapshot["policy"]["session_max_tokens"] == 222


# --- (d) validation failures -------------------------------------------------------


async def test_unknown_key_is_422(client: TestClient) -> None:
    room = _create_room_row(client)
    r = client.post(
        f"/api/rooms/{room['id']}/policy-versions",
        headers={"Idempotency-Key": f"fpv-{runid()}"},
        json={"not_a_field": 1},
    )
    assert r.status_code == 422, r.text
    # Pydantic edge rejection (extra=forbid) OR the stable service code —
    # either way a 422, never a 500.
    body = r.json()
    assert "code" in body or "detail" in body


async def test_wrong_type_string_for_int_is_422(client: TestClient) -> None:
    room = _create_room_row(client)
    r = client.post(
        f"/api/rooms/{room['id']}/policy-versions",
        headers={"Idempotency-Key": f"fpv-{runid()}"},
        json={"session_max_tokens": "12345"},
    )
    assert r.status_code == 422, r.text


async def test_negative_int_is_422(client: TestClient) -> None:
    room = _create_room_row(client)
    r = client.post(
        f"/api/rooms/{room['id']}/policy-versions",
        headers={"Idempotency-Key": f"fpv-{runid()}"},
        json={"session_max_tokens": -5},
    )
    assert r.status_code == 422, r.text


async def test_malformed_fraction_num_gt_den_is_422(client: TestClient) -> None:
    room = _create_room_row(client)
    r = client.post(
        f"/api/rooms/{room['id']}/policy-versions",
        headers={"Idempotency-Key": f"fpv-{runid()}"},
        json={"ballot_approval_fraction": [5, 3]},
    )
    assert r.status_code == 422, r.text


async def test_validation_failure_writes_no_version(client: TestClient, session_factory) -> None:
    """A rejected create must not leave a version row (the effect rolls back)."""
    room = _create_room_row(client)
    r = client.post(
        f"/api/rooms/{room['id']}/policy-versions",
        headers={"Idempotency-Key": f"fpv-{runid()}"},
        json={"session_max_tokens": "bad"},
    )
    assert r.status_code == 422, r.text
    assert await _version_rows(session_factory, room["id"]) == []
    room_row = await _room_row(session_factory, room["id"])
    assert room_row.current_policy_version_id is None


async def test_unknown_room_is_404(client: TestClient) -> None:
    r = client.post(
        f"/api/rooms/{uuid.uuid4()}/policy-versions",
        headers={"Idempotency-Key": f"fpv-{runid()}"},
        json={"session_max_tokens": 1},
    )
    assert r.status_code == 404, r.text
    assert r.json()["code"] == "not_found"


# --- (e) no-policy regression guard -------------------------------------------------


async def test_room_without_policy_version_freezes_defaults(client: TestClient, session_factory) -> None:
    """(e) the NO-policy path is byte-identical to SOC-3: defaults +
    ``source == "defaults"`` + null policy_version_id."""
    room = _create_room_row(client)
    assert (await _room_row(session_factory, room["id"])).current_policy_version_id is None
    svc = _mk_forums(session_factory)
    result = await svc.create_session(room_id=room["id"])
    assert not hasattr(result, "error_code"), result
    run = await _run_row(session_factory, result["run_id"])
    snap = run.forum_policy_snapshot
    assert snap["source"] == "defaults"
    assert snap["policy_version_id"] is None
    # JSONB round-trips turn tuples into lists — normalize before comparing
    # to the §4.1 default table (the values must match field-for-field).
    normalized = {k: (tuple(v) if isinstance(v, list) else v) for k, v in snap["policy"].items()}
    assert normalized == soc.default_policy()


# --- (f) immutability: no update endpoint -------------------------------------------


def test_no_update_endpoint_for_policy_versions(client: TestClient) -> None:
    """(f) the row is immutable by design: the API surface exposes NO
    PUT/PATCH/DELETE for policy versions (only POST create-and-activate and
    the GET-free service path). A PUT/PATCH is a stable 405/404, never 200."""
    room = _create_room_row(client)
    for method in ("put", "patch"):
        r = getattr(client, method)(
            f"/api/rooms/{room['id']}/policy-versions",
            headers={"Idempotency-Key": f"fpv-{runid()}"},
            json={"session_max_tokens": 1},
        )
        assert r.status_code in (404, 405), f"{method} must not be a policy-version mutation: {r.status_code}"
        assert r.status_code != 200


def test_no_delete_endpoint_for_policy_versions(client: TestClient) -> None:
    room = _create_room_row(client)
    r = client.delete(
        f"/api/rooms/{room['id']}/policy-versions",
        headers={"Idempotency-Key": f"fpv-{runid()}"},
    )
    assert r.status_code in (404, 405), f"delete must not be a policy-version mutation: {r.status_code}"
    assert r.status_code != 200
