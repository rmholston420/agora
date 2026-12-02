"""SDX Phase S3 integration -- context-layer consumers (spec Section 12.2,
6.5, 6.6, 7.3; acceptance tests T-SDX-19/20/21/22).

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).

The pure dashboard/priors/framing functions are covered by
tests/unit/test_sdx_s3_dashboard.py. This file exercises the DB-wired seam
the unit tests cannot: the context loader (``load_context_inputs``)
consuming the pure core under the room's CURRENT active effect rows, and
proving WHERE each piece lands:

  * T-SDX-19 -- show-priors: only the agent's OWN counts + room aggregates
    appear in context; no peer-specific values (structural isolation).
  * T-SDX-20 -- operator non-directive post: rendered with the trusted
    framing in the model-visible posts; operator_echo_rate computed in the
    operator-only inspection record.
  * T-SDX-21 -- hub scenario: hub cap applied to a non-direct participant's
    dashboard; selection_reason recorded per item (operator-only -- agents
    are NOT told which intervention shaped the dashboard); a direct
    participant in the top thread is never capped.
  * T-SDX-22 -- bridging quota: dashboards include out-of-community items
    when available (displacing lowest-priority in-community items); degrade
    gracefully when fewer out-of-community items exist.
  * (gate) -- a session frozen with SDX off renders byte-identical to
    SRC-1.0: no excluded records, no sdx frame keys, posts unframed
    (ADR-SDX-001 session-boundary gate).
"""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from agora.core.policy import Role
from agora.core.social import ForumPhase, RunKind
from agora.db.models import (
    ModelProfile,
    ModelProfileVersion,
    Post,
    Run,
    RunMember,
    SdxDynamicsEffect,
    SdxDynamicsMetric,
    SdxInteractionEdge,
    SdxStance,
    SdxStanceRevision,
    Thread,
)
from agora.db.session import make_engine, make_session_factory
from agora.main import create_app
from agora.runtime.context_loader import load_context_inputs
from agora.settings import AgoraSettings

HOST = "127.0.0.1:8400"
TOKEN = "op-9f4t7m2q5w8e1r6t3y7u0i4o8p2a5s9d4g8h1j5t9u3y7i1o5p9a3s7d"
DB_URL = os.environ.get("AGORA_DATABASE_URL", "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora")

OPERATOR_FRAME_LABEL = "Operator note"


def runid() -> str:
    return uuid.uuid4().hex[:10]


def _settings(*, sdx: bool = True) -> AgoraSettings:
    return AgoraSettings(
        _env_file=None,  # type: ignore[call-overload]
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
    app = create_app(_settings())
    with TestClient(app, headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


@pytest.fixture(scope="module")
def engine():
    return make_engine(_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


# --- seeding helpers ----------------------------------------------------------


def _mk_family_pvid(client: TestClient, tag: str, family: str) -> str:
    """Profile + version + lineage row (agent -> version -> family join)."""
    r = client.post(
        "/api/model-profiles",
        headers={"Idempotency-Key": f"sdxctx-prof-{runid()}"},
        json={
            "name": f"sdxctx-{tag}-{runid()}",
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
    prof = r.json()
    client.put(
        f"/api/model-profiles/{prof['id']}/lineage",
        headers={"Idempotency-Key": f"sdxctx-lin-{runid()}"},
        json={"family": family, "weights_id": f"sha256:{runid()}", "quant": "Q4_K_M", "runtime": "llama.cpp"},
    )
    return prof["current_version_id"]


def mk_agent(client: TestClient, tag: str, pvid: str) -> str:
    handle = f"sdxctx-{tag}-{runid()}"
    r = client.post(
        "/api/agents",
        headers={"Idempotency-Key": f"sdxctx-agnet-{handle}"},
        json={
            "handle": handle,
            "display_name": tag,
            "default_role": "investigator",
            "instructions": "You are a forum member.",
            "profile_version_id": pvid,
            "tool_permissions": {"search": True, "read": True},
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def mk_room(client: TestClient, agents: list[str]) -> str:
    roles = ["investigator", "critic", "auditor"]
    members = [{"agent_id": a, "role": roles[i % len(roles)]} for i, a in enumerate(agents)]
    r = client.post(
        "/api/rooms",
        headers={"Idempotency-Key": f"sdxctx-room-{runid()}"},
        json={"title": f"sdxctx-{runid()}", "mode": "open_forum", "members": members},
    )
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


async def _seed_forum_run(session_factory, room_id: str, agents: list[str], *, sdx_enabled: bool) -> str:
    """A FORUM_SESSION run + member rows with the FROZEN sdx snapshot
    (ADR-SDX-001: the session-boundary marker is the context gate). Each
    agent gets a fresh profile version on its member row (the loader
    requires a frozen profile version)."""
    rid = str(uuid.uuid4())
    async with session_factory() as s:
        snapshot = (
            {"sdx": {"enabled": True, "roles": {}, "lineages": {}}}
            if sdx_enabled
            else {"sdx": {"enabled": False, "roles": {}, "lineages": {}}}
        )
        s.add(
            Run(
                id=rid,
                room_id=room_id,
                state="active",  # type: ignore[arg-type]
                phase=ForumPhase.FORUM.value,
                kind=RunKind.FORUM_SESSION.value,
                config_snapshot={"topic": "sdxctx", "assignment": ""},
                budget={},
                forum_policy_snapshot=snapshot,
            )
        )
        await s.flush()  # Run must exist before its members (real FK)
        for agent_id in agents:
            pid = str(uuid.uuid4())
            pvid = str(uuid.uuid4())
            s.add(ModelProfile(id=pid, name=f"ctx-{pvid[:8]}", enabled=True))
            await s.flush()
            s.add(
                ModelProfileVersion(
                    id=pvid,
                    profile_id=pid,
                    version="v1",
                    endpoint="fake",
                    model_id="fake-model",
                    temperature=0.2,
                    top_p=1.0,
                    input_limit=120_000,
                    output_limit=8_000,
                    output_mode="chat",
                    fingerprint="f" * 16,
                )
            )
            s.add(
                RunMember(
                    id=str(uuid.uuid4()),
                    run_id=rid,
                    agent_id=agent_id,
                    frozen_role="investigator",
                    forum_participation={"role": "participant", "permissions": []},
                    profile_version_id=pvid,
                )
            )
        await s.commit()
    return rid


async def _mk_thread(session_factory, room_id: str) -> str:
    tid = str(uuid.uuid4())
    async with session_factory() as s:
        s.add(Thread(id=tid, room_id=room_id, title=f"t-{runid()}"))
        await s.commit()
    return tid


async def _mk_post(
    session_factory,
    room_id: str,
    author: str,
    *,
    thread_id: str | None = None,
    created_at: datetime | None = None,
    body: str | None = None,
) -> str:
    pid = str(uuid.uuid4())
    async with session_factory() as s:
        s.add(
            Post(
                id=pid,
                room_id=room_id,
                thread_id=thread_id,
                author=author,
                kind="comment",
                body=body if body is not None else f"post-{pid[:8]}",
                tags=[],
                created_at=created_at,
            )
        )
        await s.commit()
    return pid


async def _mk_edge(session_factory, room_id: str, src: str, dst: str, weight: float = 3.0) -> None:
    async with session_factory() as s:
        s.add(
            SdxInteractionEdge(
                room_id=room_id,
                src_agent_id=src,
                dst_agent_id=dst,
                edge_type="reply",
                weight=weight,
            )
        )
        await s.commit()


async def _mk_effect(
    session_factory,
    room_id: str,
    run_id: str,
    kind: str,
    value: dict,
) -> None:
    async with session_factory() as s:
        s.add(
            SdxDynamicsEffect(
                room_id=room_id,
                effect_kind=kind,
                target_id=None,
                value=value,
                active=True,
                policy_version=1,
                session_run_id=run_id,
            )
        )
        await s.commit()


async def _mk_metric(session_factory, room_id: str, key: str, value: float) -> None:
    mid = str(uuid.uuid4())
    async with session_factory() as s:
        s.add(
            SdxDynamicsMetric(
                id=mid,
                room_id=room_id,
                scope_kind="room",
                scope_id="",
                metric_key=key,
                value={"value": value},
                inputs_digest=runid(),
                formula_version="sdx-dyn-v1",
            )
        )
        await s.commit()


async def _load(session_factory, *, room_id: str, run_id: str, agent_id: str):
    async with session_factory() as s:
        return await load_context_inputs(
            s,
            room_id=room_id,
            run_id=run_id,
            activation_id=uuid.uuid4().hex,
            agent_id=agent_id,
            role=Role.investigator,
            platform_instructions="PLATFORM",
            action_schema="SCHEMA",
        )


def _selection_reasons(excluded: object) -> list[str]:
    out: list[str] = []
    for e in excluded if isinstance(excluded, list) else []:
        if isinstance(e, dict) and e.get("type") == "sdx.selection_reason":
            r = e.get("selection_reason")
            if isinstance(r, str):
                out.append(r)
    return out


def _dropped_reasons(excluded: object) -> list[str]:
    out: list[str] = []
    for e in excluded if isinstance(excluded, list) else []:
        if isinstance(e, dict) and e.get("type") == "sdx.dashboard_dropped":
            r = e.get("reason")
            if isinstance(r, str):
                out.append(r)
    return out


# --- T-SDX-19: show-priors (own + room only) ----------------------------------


async def test_t19_show_priors_own_and_room_only(client, session_factory) -> None:
    """Only the agent's own counts + room aggregates appear; no peer values."""
    a_pvid = _mk_family_pvid(client, "t19a", "famA")
    b_pvid = _mk_family_pvid(client, "t19b", "famB")
    c_pvid = _mk_family_pvid(client, "t19c", "famC")
    agent_a = mk_agent(client, "t19a", a_pvid)
    agent_b = mk_agent(client, "t19b", b_pvid)
    agent_c = mk_agent(client, "t19c", c_pvid)
    room = mk_room(client, [agent_a, agent_b, agent_c])
    run_id = await _seed_forum_run(session_factory, room, [agent_a, agent_b, agent_c], sdx_enabled=True)

    # Agent A: one visible post + one unjustified-shift revision on a stance.
    await _mk_post(session_factory, room, agent_a, body="alpha post by A")
    stance_id = str(uuid.uuid4())
    async with session_factory() as s:
        s.add(
            SdxStance(
                id=stance_id,
                room_id=room,
                agent_id=agent_a,
                target_kind="proposal",
                target_id="p1",
                position="support",
                confidence=0.6,
                rationale="r",
            )
        )
        await s.flush()
        s.add(
            SdxStanceRevision(
                id=str(uuid.uuid4()),
                stance_id=stance_id,
                room_id=room,
                agent_id=agent_a,
                position="support",
                confidence=0.6,
                rationale="r",
                change_basis="new_evidence",
                unjustified_shift=True,
                effect_key="sdxctx:shift:1",
            )
        )
        await s.commit()

    # Room aggregate metric (visible to all) + a PEER (B) with many posts --
    # B's count must NOT leak into A's priors.
    await _mk_metric(session_factory, room, "attention_hhi", 0.42)
    for i in range(6):
        await _mk_post(session_factory, room, agent_b, body=f"beta post {i} by B")

    _inputs, _prof = await _load(session_factory, room_id=room, run_id=run_id, agent_id=agent_a)
    priors = _inputs.run_frame.get("sdx_priors")
    assert isinstance(priors, str) and priors, "sdx_priors section missing from trusted run frame"
    assert "your:" in priors
    assert "room:" in priors
    # Own post count = 1; room aggregate present.
    assert "posts=1" in priors
    assert "attention_hhi" in priors
    # Structural isolation: peer B's post count (6) must not appear as a peer
    # value. (A's own count is 1; B's 6 is absent.)
    assert "posts=6" not in priors
    # Peer-specific stance/shift detail for B is structurally impossible: the
    # priors only ever carry A's own rows + the room aggregate.
    assert "beta" not in priors


# --- T-SDX-20: operator non-directive framing + echo rate ---------------------


async def test_t20_operator_framing_and_echo_rate(client, session_factory) -> None:
    pvid = _mk_family_pvid(client, "t20", "famA")
    agent = mk_agent(client, "t20", pvid)
    pad = [mk_agent(client, f"t20pad{i}", pvid) for i in range(2)]
    agents = [agent] + pad
    room = mk_room(client, agents)
    run_id = await _seed_forum_run(session_factory, room, agents, sdx_enabled=True)

    tid = await _mk_thread(session_factory, room)
    # Operator post (the "operator" literal principal) + an agent ECHO in the
    # same thread (shares a 6-word run) so the echo rate is > 0.
    op_body = "the reactor double wall reduces the containment failure risk substantially"
    op_pid = await _mk_post(session_factory, room, "operator", thread_id=tid, body=op_body)
    await _mk_post(
        session_factory,
        room,
        agent,
        thread_id=tid,
        body="i agree the reactor double wall reduces the containment failure risk substantially",
    )

    inputs, _ = await _load(session_factory, room_id=room, run_id=run_id, agent_id=agent)
    # Model-visible: the operator post is rendered with the trusted non-
    # directive framing (spec 6.6) and tagged author_role=operator.
    op_items = [p for p in inputs.posts if p.id == op_pid]
    assert op_items, "operator post not present in the agent's visible posts"
    assert OPERATOR_FRAME_LABEL in op_items[0].text
    assert "not a directive" in op_items[0].text
    assert op_items[0].author_role == "operator"
    # Operator-only inspection record carries the echo rate (an agent never
    # sees it as peer data).
    echo = [e for e in inputs.excluded if e.get("type") == "sdx.operator_echo_rate"]
    assert echo and echo[0]["rate"] > 0.0, "operator_echo_rate missing or not > 0 in inspection record"


# --- T-SDX-21: hub cap + selection_reason -------------------------------------


async def test_t21_hub_cap_selection_reason(client, session_factory) -> None:
    """Non-direct participant: top thread capped; reasons recorded operator-only."""
    pvid = _mk_family_pvid(client, "t21", "famA")
    subject = mk_agent(client, "t21s", pvid)
    others = [mk_agent(client, f"t21o{i}", pvid) for i in range(3)]
    agents = [subject] + others
    room = mk_room(client, agents)
    run_id = await _seed_forum_run(session_factory, room, agents, sdx_enabled=True)

    hub = await _mk_thread(session_factory, room)
    side = await _mk_thread(session_factory, room)
    base = datetime(2026, 1, 1, tzinfo=UTC)
    # The subject's own post lives in the SIDE thread (not the hub) so the
    # subject is NOT a direct participant in the top thread.
    await _mk_post(session_factory, room, subject, thread_id=side, created_at=base)
    # 24 posts in the hub thread authored by the others -> top thread.
    for i in range(24):
        await _mk_post(
            session_factory,
            room,
            others[i % 3],
            thread_id=hub,
            created_at=base + _timedelta_minutes(i),
        )

    await _mk_effect(session_factory, room, run_id, "hub_cap", {"cap": 0.4})

    inputs, _ = await _load(session_factory, room_id=room, run_id=run_id, agent_id=subject)
    reasons = _selection_reasons(inputs.excluded)
    dropped = _dropped_reasons(inputs.excluded)
    # The hub cap fired for the non-direct participant: some kept top-thread
    # items were dropped with the hub_cap reason (operator-only record).
    assert any(r == "hub_cap" for r in reasons + dropped), (
        "expected at least one hub_cap reason in the operator-only inspection record"
    )
    # selection_reason 'direct_reply' marks the subject's own (side-thread) post.
    assert any(r == "direct_reply" for r in reasons)


async def test_t21b_direct_participant_never_capped(client, session_factory) -> None:
    """A direct participant in the top thread is never hub-capped."""
    pvid = _mk_family_pvid(client, "t21b", "famA")
    subject = mk_agent(client, "t21bs", pvid)
    others = [mk_agent(client, f"t21bo{i}", pvid) for i in range(3)]
    agents = [subject] + others
    room = mk_room(client, agents)
    run_id = await _seed_forum_run(session_factory, room, agents, sdx_enabled=True)

    hub = await _mk_thread(session_factory, room)
    base = datetime(2026, 1, 1, tzinfo=UTC)
    # The subject IS in the hub thread (authored there) -> direct participant.
    await _mk_post(session_factory, room, subject, thread_id=hub, created_at=base)
    for i in range(24):
        await _mk_post(
            session_factory,
            room,
            others[i % 3],
            thread_id=hub,
            created_at=base + _timedelta_minutes(i + 1),
        )
    await _mk_effect(session_factory, room, run_id, "hub_cap", {"cap": 0.4})

    inputs, _ = await _load(session_factory, room_id=room, run_id=run_id, agent_id=subject)
    dropped = _dropped_reasons(inputs.excluded)
    reasons = _selection_reasons(inputs.excluded)
    # No hub_cap reason: the direct participant's own thread is exempt.
    assert not any(r == "hub_cap" for r in reasons + dropped), (
        "direct participant in the top thread must not be hub-capped"
    )


def _timedelta_minutes(n: int):
    from datetime import timedelta

    return timedelta(minutes=n)


# --- T-SDX-22: bridge quota ---------------------------------------------------


async def test_t22_bridge_quota_includes_out_of_community(client, session_factory) -> None:
    """Out-of-community items are included (displacing in-community) when available."""
    a_pvid = _mk_family_pvid(client, "t22a", "famA")
    q_pvid = _mk_family_pvid(client, "t22q", "famQ")
    subject = mk_agent(client, "t22s", a_pvid)
    peer = mk_agent(client, "t22p", a_pvid)  # same family/community as subject
    out1 = mk_agent(client, "t22o1", q_pvid)  # different community
    out2 = mk_agent(client, "t22o2", q_pvid)
    agents = [subject, peer, out1, out2]
    room = mk_room(client, agents)
    run_id = await _seed_forum_run(session_factory, room, agents, sdx_enabled=True)

    # Two disconnected pairs -> two communities: {subject,peer} and {out1,out2}.
    await _mk_edge(session_factory, room, subject, peer, 3.0)
    await _mk_edge(session_factory, room, out1, out2, 3.0)

    base = datetime(2026, 1, 1, tzinfo=UTC)
    # 21 in-community posts (newest) fill the dashboard; 2 out-of-community
    # posts (oldest) are the bridge-quota candidates.
    for i in range(21):
        await _mk_post(
            session_factory,
            room,
            subject if i % 2 == 0 else peer,
            created_at=base + _timedelta_minutes(100 + i),
        )
    await _mk_post(session_factory, room, out1, created_at=base)
    await _mk_post(session_factory, room, out2, created_at=base + _timedelta_minutes(1))

    await _mk_effect(session_factory, room, run_id, "bridge_quota", {"quota": 1, "of": 5})

    inputs, _ = await _load(session_factory, room_id=room, run_id=run_id, agent_id=subject)
    reasons = _selection_reasons(inputs.excluded)
    # The bridge quota fired: at least one kept item is marked bridge_quota
    # (an out-of-community item was guaranteed a slot).
    assert any(r == "bridge_quota" for r in reasons), (
        "expected a bridge_quota selection_reason for an out-of-community item"
    )


async def test_t22b_bridge_degrades_gracefully(client, session_factory) -> None:
    """Quota exceeds available out-of-community items -> keep what exists, no error."""
    a_pvid = _mk_family_pvid(client, "t22b", "famA")
    q_pvid = _mk_family_pvid(client, "t22bq", "famQ")
    subject = mk_agent(client, "t22bs", a_pvid)
    peer = mk_agent(client, "t22bp", a_pvid)
    out1 = mk_agent(client, "t22bo", q_pvid)
    out2 = mk_agent(client, "t22bo2", q_pvid)
    agents = [subject, peer, out1, out2]
    room = mk_room(client, agents)
    run_id = await _seed_forum_run(session_factory, room, agents, sdx_enabled=True)

    # Two communities: {subject,peer} and {out1,out2}. Only out1 posts.
    await _mk_edge(session_factory, room, subject, peer, 3.0)
    await _mk_edge(session_factory, room, out1, out2, 3.0)
    base = datetime(2026, 1, 1, tzinfo=UTC)
    for i in range(21):
        await _mk_post(
            session_factory,
            room,
            subject if i % 2 == 0 else peer,
            created_at=base + _timedelta_minutes(100 + i),
        )
    # Only ONE out-of-community item exists; quota asks for 3 -> keep the one.
    await _mk_post(session_factory, room, out1, created_at=base)
    await _mk_effect(session_factory, room, run_id, "bridge_quota", {"quota": 3, "of": 5})

    inputs, _ = await _load(session_factory, room_id=room, run_id=run_id, agent_id=subject)
    reasons = _selection_reasons(inputs.excluded)
    # Graceful: exactly one bridge_quota item (the only out-of-community post),
    # and the load did not raise.
    assert sum(1 for r in reasons if r == "bridge_quota") == 1, (
        "bridge quota should degrade to the available out-of-community item"
    )


# --- gate: SDX-off session is byte-identical to SRC-1.0 ------------------------


async def test_sdx_off_session_byte_identical_to_src10(client, session_factory) -> None:
    """A session frozen with SDX off applies no dynamics (ADR-SDX-001)."""
    pvid = _mk_family_pvid(client, "gate", "famA")
    subject = mk_agent(client, "gates", pvid)
    pad = [mk_agent(client, f"gatepad{i}", pvid) for i in range(2)]
    agents = [subject] + pad
    room = mk_room(client, agents)
    run_id = await _seed_forum_run(session_factory, room, agents, sdx_enabled=False)
    base = datetime(2026, 1, 1, tzinfo=UTC)
    tid = await _mk_thread(session_factory, room)
    await _mk_post(session_factory, room, "operator", thread_id=tid, created_at=base, body="op note")
    await _mk_post(session_factory, room, subject, created_at=base + _timedelta_minutes(1))
    # An effect row even exists -- but the frozen snapshot disables it.
    await _mk_effect(session_factory, room, run_id, "hub_cap", {"cap": 0.4})

    inputs, _ = await _load(session_factory, room_id=room, run_id=run_id, agent_id=subject)
    assert not inputs.excluded, "SDX-off session must carry no operator-only SDX inspection records"
    assert "sdx_priors" not in inputs.run_frame
    # Operator post is NOT framed (SDX-off renders it plain, as SRC-1.0).
    assert all(OPERATOR_FRAME_LABEL not in p.text for p in inputs.posts)
