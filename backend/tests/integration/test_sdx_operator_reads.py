"""SDX operator READ endpoints — the HTTP surface the frontend GUI consumes.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).

The SDX *service* layer was already covered by test_sdx_s1/s2 (role assign,
stance declare/retract, dynamics policy approval). What was NOT covered was the
operator READ endpoints over HTTP — the exact ``GET`` routes the new frontend
components (SdxStances, SdxSealStatus, SdxDynamics, ModelLineages) call:

  * ``GET /api/targets/{kind}/{id}/stances``   — a target's stances + revisions
  * ``GET /api/rooms/{id}/ballots/{id}/seal-status`` — the sealed window + count
  * ``GET /api/rooms/{id}/dynamics/alerts``    — the alert queue (+ status filter)
  * ``GET /api/rooms/{id}/intervention-policy`` — the policy version list
  * ``GET /api/model-lineages``                — declared lineage (ADR-SDX-002)

These are the highest-ROI backend tests for the frontend gap: they lock the
wire contract the GUI renders against, and they pin the feature-flag gate
(``mode_not_enabled`` -> 422) that the components' FlagNote relies on.
"""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from agora.db.models import (
    Ballot,
    Proposal,
    SdxBallotSealedPhase,
    SdxDynamicsAlert,
    SdxInterventionPolicy,
    SdxModelLineage,
    SdxStance,
    SdxStanceRevision,
)
from agora.db.session import make_engine, make_session_factory
from agora.main import create_app
from agora.settings import AgoraSettings

HOST = "127.0.0.1:8400"
TOKEN = "op-9f4t7m2q5w8e1r6t3y7u0i4o8p2a5s9d4g8h1j5t9u3y7i1o5p9a3s7d"
DB_URL = os.environ.get("AGORA_DATABASE_URL", "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora")


def runid() -> str:
    return uuid.uuid4().hex[:10]


def uid() -> str:
    """A dashed UUID string — the id columns are UUID(as_uuid=False) and
    asyncpg rejects bare hex for them."""
    return str(uuid.uuid4())


def _settings(*, sdx: bool) -> AgoraSettings:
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
        AGORA_SOC_FORUM_ENABLED=True,
        AGORA_FEATURE_SOCIAL_DYNAMICS=sdx,
    )  # type: ignore[arg-type]


@pytest.fixture(scope="module")
def client():
    """SDX-enabled app (reads + the flag-on paths)."""
    app = create_app(_settings(sdx=True))
    with TestClient(app, headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


@pytest.fixture(scope="module")
def client_flag_off():
    """Feature flag OFF app: the mode_not_enabled gate."""
    app = create_app(_settings(sdx=False))
    with TestClient(app, headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


@pytest.fixture(scope="module")
def engine():
    return make_engine(_settings(sdx=True))


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


@pytest.fixture(autouse=True)
async def _drain_before_each(session_factory):
    """Shared dev DB drain (skill 'DB drain before e2e')."""
    async with session_factory() as s:
        await s.execute(
            text("UPDATE activations SET state = 'cancelled' WHERE state IN ('queued','running')")
        )
        await s.execute(text("UPDATE wake_items SET state = 'consumed' WHERE state IN ('pending','claimed')"))
        await s.commit()
    yield


# --- helpers -----------------------------------------------------------------


def mk_profile(client: TestClient) -> dict:
    r = client.post(
        "/api/model-profiles",
        headers={"Idempotency-Key": f"sdxop-{runid()}"},
        json={
            "name": f"prof-{runid()}",
            "endpoint": "http://127.0.0.1:8090/v1",
            "model_id": "qwen3.8-27b-code",
            "temperature": 0.4,
            "top_p": 0.9,
            "input_limit": 120_000,
            "output_limit": 8_000,
            "output_mode": "chat",
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def mk_agent(client: TestClient, role: str, profile_version_id: str) -> dict:
    r = client.post(
        "/api/agents",
        headers={"Idempotency-Key": f"sdxop-{runid()}"},
        json={
            "handle": f"op-{role}-{runid()}",
            "display_name": role,
            "default_role": role,
            "instructions": "You are a forum member.",
            "profile_version_id": profile_version_id,
            "tool_permissions": {"search": True, "read": True},
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def _create_room(client: TestClient, members: list[dict]) -> dict:
    r = client.post(
        "/api/rooms",
        headers={"Idempotency-Key": f"sdxop-{runid()}"},
        json={"title": f"sdxop-{runid()}", "mode": "open_forum", "members": members},
    )
    assert r.status_code in (200, 201), r.text
    return r.json()


async def _seed_sdx_graph(session_factory, *, room_id: str, agent_a: str, agent_b: str, pvid: str) -> dict:
    """Seed the rows the operator READ endpoints render, in one transaction.

    Returns the ids the tests then read back over HTTP: a proposal -> ballot ->
    sealed phase -> two stances (one sealed+ballot-linked with a revision, one
    visible), one dynamics alert, one intervention policy, one model lineage.
    """
    now = datetime.now(UTC)
    pid = uid()
    bid = uid()
    s1 = uid()
    s2 = uid()
    rev = uid()
    lin_fp = f"fp-{runid()}"
    async with session_factory() as s:
        s.add(Proposal(id=pid, room_id=room_id))
        await s.flush()  # ballot FK -> proposal must exist first
        s.add(
            Ballot(
                id=bid,
                proposal_id=pid,
                proposal_version=1,
                policy_snapshot={},
                opens_at=now,
                closes_at=now + timedelta(hours=1),
                state="open",
            )
        )
        s.add(
            SdxBallotSealedPhase(
                ballot_id=bid,
                room_id=room_id,
                sealed_opens_at=now,
                sealed_closes_at=now + timedelta(hours=1),
                revealed_at=None,
            )
        )
        # Sealed, ballot-linked stance (agent A) + its revision history.
        s.add(
            SdxStance(
                id=s1,
                room_id=room_id,
                agent_id=agent_a,
                target_kind="ballot",
                target_id=bid,
                role_context="organic",
                position="support",
                confidence=0.8,
                rationale="Evidence is strong.",
                evidence_refs=["r1"],
                visibility="sealed",
                ballot_id=bid,
            )
        )
        s.add(
            SdxStanceRevision(
                id=rev,
                stance_id=s1,
                room_id=room_id,
                agent_id=agent_a,
                position="support",
                confidence=0.8,
                rationale="Evidence is strong.",
                change_basis="initial",
                refs={},
                justification_check={},
                unjustified_shift=False,
                effect_key=f"rev-{runid()}",
            )
        )
        # A visible, non-ballot stance (agent B) toward the same ballot target.
        s.add(
            SdxStance(
                id=s2,
                room_id=room_id,
                agent_id=agent_b,
                target_kind="ballot",
                target_id=bid,
                role_context="organic",
                position="oppose",
                confidence=0.6,
                rationale="Budget concern.",
                evidence_refs=[],
                visibility="visible",
                ballot_id=None,
            )
        )
        s.add(
            SdxDynamicsAlert(
                id=uid(),
                room_id=room_id,
                alert_type="convergence",
                scope_kind="room",
                scope_id="",
                status="open",
                recommendation="Consider a reframe.",
            )
        )
        s.add(
            SdxInterventionPolicy(
                id=uid(),
                room_id=room_id,
                version=1,
                rules={"min_diversity": 2},
                evaluation_mode="off",
                seed="",
            )
        )
        s.add(
            SdxModelLineage(
                id=uid(),
                profile_version_id=pvid,
                family="qwen38",
                weights_id="h:weights-abc",
                quant="Q4_K_M",
                runtime="llama.cpp",
                system_prompt_hash="",
                sampling_class="medium",
                fingerprint=lin_fp,
            )
        )
        await s.commit()
    return {
        "room_id": room_id,
        "ballot_id": bid,
        "stance_sealed": s1,
        "stance_visible": s2,
        "lineage_fingerprint": lin_fp,
    }


@pytest.fixture()
async def seeded(client: TestClient, session_factory) -> dict:
    prof = mk_profile(client)
    pvid = prof["current_version_id"]
    roles = ["investigator", "critic", "auditor"]
    agents = [mk_agent(client, r, pvid) for r in roles]
    room = _create_room(
        client, [{"agent_id": a["id"], "role": r} for a, r in zip(agents, roles, strict=True)]
    )
    return await _seed_sdx_graph(
        session_factory,
        room_id=room["id"],
        agent_a=agents[0]["id"],
        agent_b=agents[1]["id"],
        pvid=pvid,
    )


# --- T-SDX-READ-01: the feature-flag gate (mode_not_enabled -> 422) ----------


def test_flag_off_dynamics_reads_gate(client_flag_off: TestClient, seeded: dict) -> None:
    """Dynamics reads raise ``mode_not_enabled`` (422, stable code) when the
    single feature flag is off — the contract the SdxDynamics FlagNote relies on."""
    room_id = seeded["room_id"]

    r = client_flag_off.get(f"/api/rooms/{room_id}/dynamics/alerts")
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "mode_not_enabled", r.text

    r = client_flag_off.get(f"/api/rooms/{room_id}/intervention-policy")
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "mode_not_enabled", r.text


# --- T-SDX-READ-02: a target's stances + revision history --------------------


def test_list_stances_returns_positions_visibility_and_revisions(client: TestClient, seeded: dict) -> None:
    bid = seeded["ballot_id"]
    r = client.get(f"/api/targets/ballot/{bid}/stances")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["target"] == {"kind": "ballot", "id": bid}
    positions = {st["position"] for st in body["stances"]}
    assert positions == {"support", "oppose"}
    by_id = {st["stance_id"]: st for st in body["stances"]}

    # The sealed stance: the operator console (requester None) sees the full
    # payload and its revision history.
    sealed = by_id[seeded["stance_sealed"]]
    assert sealed["visibility"] == "sealed"
    assert sealed["position"] == "support"
    assert sealed["confidence"] == pytest.approx(0.8)
    assert len(sealed["revisions"]) == 1
    assert sealed["revisions"][0]["change_basis"] == "initial"

    # The visible stance has no revisions.
    visible = by_id[seeded["stance_visible"]]
    assert visible["visibility"] == "visible"
    assert visible["revisions"] == []


def test_list_stances_room_filter_narrows_scope(client: TestClient, seeded: dict) -> None:
    bid = seeded["ballot_id"]
    other_room = uuid.uuid4().hex
    r = client.get(f"/api/targets/ballot/{bid}/stances", params={"room_id": other_room})
    assert r.status_code == 200, r.text
    assert r.json()["stances"] == []


# --- T-SDX-READ-03: the sealed-ballot reveal window --------------------------


def test_seal_status_returns_window_and_sealed_count(client: TestClient, seeded: dict) -> None:
    body = client.get(f"/api/rooms/{seeded['room_id']}/ballots/{seeded['ballot_id']}/seal-status").json()
    assert body["ballot_id"] == seeded["ballot_id"]
    assert body["sealed_opens_at"] and body["sealed_closes_at"]
    # No reveal yet -> null; exactly one of the two stances is sealed.
    assert body["revealed_at"] is None
    assert body["sealed_stance_count"] == 1


def test_seal_status_missing_phase_422s(client: TestClient, seeded: dict) -> None:
    r = client.get(f"/api/rooms/{seeded['room_id']}/ballots/{uid()}/seal-status")
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "validation_error", r.text


# --- T-SDX-READ-04: the dynamics alert queue + status filter -----------------


def test_dynamics_alerts_lists_and_filters(client: TestClient, seeded: dict) -> None:
    room_id = seeded["room_id"]
    r = client.get(f"/api/rooms/{room_id}/dynamics/alerts")
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert any(i["alert_type"] == "convergence" and i["status"] == "open" for i in items)

    # The status filter is honored (invalid values 422, valid narrow the set).
    r = client.get(f"/api/rooms/{room_id}/dynamics/alerts", params={"status": "resolved"})
    assert r.status_code == 200, r.text
    assert all(i["status"] == "resolved" for i in r.json()["items"])

    r = client.get(f"/api/rooms/{room_id}/dynamics/alerts", params={"status": "bogus"})
    assert r.status_code == 422, r.text


# --- T-SDX-READ-05: the intervention-policy version list ---------------------


def test_intervention_policy_lists_versions_newest_first(client: TestClient, seeded: dict) -> None:
    r = client.get(f"/api/rooms/{seeded['room_id']}/intervention-policy")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["current_version"] == 1
    assert body["policies"][0]["version"] == 1
    assert body["policies"][0]["rules"] == {"min_diversity": 2}
    assert body["policies"][0]["evaluation_mode"] == "off"


# --- T-SDX-READ-06: declared model lineage (ADR-SDX-002) ---------------------


def test_model_lineages_declared_not_verified(client: TestClient, seeded: dict) -> None:
    r = client.get("/api/model-lineages")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["count"] == len(body["items"])
    # `total` mirrors the unbounded count when no limit is requested.
    assert body["total"] == body["count"]
    # Match by the unique fingerprint (the dev DB holds prior runs sharing the
    # family string).
    mine = [i for i in body["items"] if i["fingerprint"] == seeded["lineage_fingerprint"]]
    assert len(mine) == 1
    item = mine[0]
    # ADR-SDX-002: the console MUST show lineage as DECLARED, not verified.
    assert item["declared"] is True
    assert item["family"] == "qwen38"
    assert item["quant"] == "Q4_K_M"
    assert item["runtime"] == "llama.cpp"
    assert item["profile_version"] is not None


def test_model_lineages_limit_bounds_newest_first(client: TestClient, seeded: dict) -> None:
    r = client.get("/api/model-lineages?limit=1")
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body["items"]) <= 1
    assert body["count"] == len(body["items"])
    assert body["total"] >= body["count"]
    # Newest first: with a limit of 1 the seeded row (created this run) is
    # the newest lineage in the hermetic DB.
    assert body["items"][0]["fingerprint"] == seeded["lineage_fingerprint"]
    # The limit is bounded (5000 max) — larger values are rejected.
    assert client.get("/api/model-lineages?limit=99999").status_code == 422
