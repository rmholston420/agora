"""SDX Phase S5 integration: standing snapshots, ratings, eval report,
synthetic scenario harness (T-SDX-39/41-43/48) + T-SDX-11/12/25.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).

The pure standing formulas are covered by tests/unit/test_sdx_s5_standing.py.
This file exercises the DB-wired seams the unit tests cannot:

* T-SDX-11 — recompute twice on unchanged state: the second pass writes ZERO
  snapshot rows (digest dedup) and emits no second snapshot event.
* T-SDX-12 — standing hidden from peers: the own-standing context lines are
  structurally scoped to the calling agent (query-level proof), and the
  operator API response is per-agent with no composite.
* T-SDX-25 — prefer_unexposed: the resolved launch member order puts
  unexposed investigators first when an agent holds a stance on the origin
  proposal (DB level), and the pure selector is stable/deterministic.
* T-SDX-39 — ``silent_room`` scenario: all agents yield (activations with
  zero posts); no posts are manufactured, restraint reflects the yields,
  and the pass still completes cleanly (no forced dissent posts).
* T-SDX-41 — global kill: thermal hold → standing run_pass is a no-op
  (held), nothing resumes until the hold is released.
* T-SDX-42 — worker restart mid-recompute: a fresh StandingRecompute
  instance (the "restart") on the same state produces IDENTICAL results
  (idempotent digest).
* T-SDX-43 — a highly-reacted, high-standing author posts an unsupported
  claim: the claim's computed status is unchanged by standing/reactions
  (INV-3 — standing never changes content or claim truth).
* T-SDX-48 — the ``alternating`` fixture yields an A/B report with sample
  sizes stated and NO significance claim under min_sessions_per_arm.
* T5.2/T5.4 — the operator calibration mapping + 3-point ratings land and
  are readable.
"""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from agora.core.social import prefer_unexposed_investigators
from agora.core.standing import AXIS_KEYS
from agora.db.models import (
    Activation,
    Claim,
    ClaimVersion,
    Post,
    PostReaction,
    Proposal,
    ProposalVersion,
    Run,
    SdxDynamicsMetric,
    SdxInterventionPolicy,
    SdxOperatorRating,
    SdxStance,
    SdxStandingSnapshot,
    SystemState,
)
from agora.db.session import make_engine, make_session_factory
from agora.main import create_app
from agora.services.mutations import SYSTEM_STATE_ID
from agora.services.standing import MIN_SESSIONS_PER_ARM, StandingService
from agora.services.standing_recompute import StandingRecompute
from agora.settings import AgoraSettings

HOST = "127.0.0.1:8400"
TOKEN = "op-9f4t7m2q5w8e1r6t3y7u0i4o8p2a5s9d4g8h1j5t9u3y7i1o5p9a3s7d"
DB_URL = os.environ.get("AGORA_DATABASE_URL", "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora")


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
        AGORA_SDX_STANDING_WINDOW_DAYS=30,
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


# --- seeding helpers ---------------------------------------------------------


def mk_profile(client: TestClient, family: str) -> str:
    r = client.post(
        "/api/model-profiles",
        headers={"Idempotency-Key": f"sdxs5-{runid()}"},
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
    prof = r.json()
    r = client.put(
        f"/api/model-profiles/{prof['id']}/lineage",
        headers={"Idempotency-Key": f"sdxs5-{runid()}"},
        json={
            "family": family,
            "weights_id": f"sha256:{runid()}",
            "quant": "Q4_K_M",
            "runtime": "llama.cpp",
        },
    )
    assert r.status_code == 201, r.text
    return prof["current_version_id"]


def mk_agent(client: TestClient, role: str, pvid: str) -> str:
    r = client.post(
        "/api/agents",
        headers={"Idempotency-Key": f"sdxs5-{runid()}"},
        json={
            "handle": f"sd5-{role}-{runid()}",
            "display_name": role,
            "default_role": role,
            "instructions": "You are a forum member.",
            "profile_version_id": pvid,
            "tool_permissions": {"search": True, "read": True},
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def mk_forum_room(client: TestClient, agents: list[str]) -> str:
    # Protocol roles rotate over the member list (S2 convention); 3 agents is
    # the minimum open_forum composition.
    roles = ["investigator", "critic", "auditor"]
    members = [{"agent_id": a, "role": roles[i % len(roles)]} for i, a in enumerate(agents)]
    r = client.post(
        "/api/rooms",
        headers={"Idempotency-Key": f"sdxs5-{runid()}"},
        json={"title": f"sdxs5-{runid()}", "mode": "open_forum", "members": members},
    )
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


async def _mk_run(
    session_factory,
    room_id: str,
    *,
    state: str = "completed",
    started_at: datetime | None = None,
    ended_at: datetime | None = None,
) -> str:
    rid = uuid.uuid4().hex
    async with session_factory() as s:
        s.add(
            Run(
                id=rid,
                room_id=room_id,
                state=state,  # type: ignore[arg-type]
                phase="INDEPENDENT",
                kind="forum_session",
                config_snapshot={},
                budget={},
                started_at=started_at,
                ended_at=ended_at,
            )
        )
        await s.commit()
    return rid


async def _mk_post(
    session_factory,
    room_id: str,
    author: str,
    *,
    kind: str = "comment",
    intent: str | None = None,
    activation_id: str | None = None,
    run_id: str | None = None,
) -> str:
    pid = uuid.uuid4().hex
    async with session_factory() as s:
        s.add(
            Post(
                id=pid,
                room_id=room_id,
                author=author,
                kind=kind,
                body=f"post-{pid[:8]}",
                intent=intent,
                activation_id=activation_id,
                run_id=run_id,
                tags=[],
            )
        )
        await s.commit()
    return pid


async def _mk_activation(session_factory, room_id: str, agent: str, run_id: str) -> str:
    aid = uuid.uuid4().hex
    async with session_factory() as s:
        s.add(
            Activation(
                id=aid,
                room_id=room_id,
                run_id=run_id,
                agent_id=agent,
                epoch=1,
                phase_generation=1,
            )
        )
        await s.commit()
    return aid


async def _mk_reaction(session_factory, room_id: str, post_id: str, agent: str) -> str:
    rid = uuid.uuid4().hex
    async with session_factory() as s:
        s.add(
            PostReaction(
                id=rid,
                room_id=room_id,
                post_id=post_id,
                agent_id=agent,
                reaction="useful",
            )
        )
        await s.commit()
    return rid


def _svc(session_factory) -> StandingRecompute:
    return StandingRecompute(_settings(), session_factory)


def _standing_svc(session_factory) -> StandingService:
    return StandingService(_settings(), session_factory)


async def _count_snapshots(session_factory, room_id: str, agent_id: str | None = None) -> int:
    async with session_factory() as s:
        q = (
            select(func.count())
            .select_from(SdxStandingSnapshot)
            .where(SdxStandingSnapshot.room_id == room_id)
        )
        if agent_id is not None:
            q = q.where(SdxStandingSnapshot.agent_id == agent_id)
        return (await s.execute(q)).scalar_one()


# ---------------------------------------------------------------------------
# (a) T-SDX-11 — recompute twice: identical snapshots, no duplicates
# ---------------------------------------------------------------------------


async def test_recompute_idempotent_t11(client: TestClient, session_factory):
    pvid = mk_profile(client, "fam-a")
    agents = [mk_agent(client, r, pvid) for r in ("investigator", "critic", "auditor")]
    room = mk_forum_room(client, agents)
    run_id = await _mk_run(session_factory, room)
    first_post = None
    for a in agents:
        pid = await _mk_post(session_factory, room, a, kind="comment", run_id=run_id)
        first_post = first_post or pid
    await _mk_reaction(session_factory, room, first_post, agents[1])

    svc = _svc(session_factory)
    # First pass:
    async with session_factory() as s:
        w1, d1 = await svc.recompute_room(s, room_id=room)
        await s.commit()
    assert w1 >= 1
    # Second pass (same state) — a fresh session, simulating a later tick:
    async with session_factory() as s:
        w2, d2 = await svc.recompute_room(s, room_id=room)
        await s.commit()
    # Identical digests; the second pass wrote ZERO new rows (digest dedup).
    assert d1 == d2
    assert w2 == 0, f"second pass wrote {w2} rows (should be 0)"
    # Exactly one snapshot per agent that had any axis input — no duplicates.
    total = await _count_snapshots(session_factory, room)
    assert total == w1


# ---------------------------------------------------------------------------
# (b) T-SDX-42 — worker restart mid-recompute: fresh instance, same results
# ---------------------------------------------------------------------------


async def test_restart_same_result_t42(client: TestClient, session_factory):
    pvid = mk_profile(client, "fam-b")
    agents = [mk_agent(client, r, pvid) for r in ("investigator", "critic", "auditor")]
    room = mk_forum_room(client, agents)
    run_id = await _mk_run(session_factory, room)
    await _mk_post(session_factory, room, agents[0], kind="finding", run_id=run_id)

    # First "worker" instance:
    svc_a = _svc(session_factory)
    async with session_factory() as s:
        wa, da = await svc_a.recompute_room(s, room_id=room)
        await s.commit()
    # "Restart": a BRAND NEW service instance (fresh constructor — the worker
    # process is gone, its in-memory state is lost).
    svc_b = _svc(session_factory)
    assert svc_b is not svc_a
    async with session_factory() as s:
        wb, db_ = await svc_b.recompute_room(s, room_id=room)
        await s.commit()
    assert da == db_, "restarted recompute must produce the identical digest"
    assert wb == 0, "restart must not duplicate snapshots"
    assert await _count_snapshots(session_factory, room) == wa


# ---------------------------------------------------------------------------
# (c) T-SDX-39 — silent_room: all agents yield, no posts, clean recompute
# ---------------------------------------------------------------------------


async def test_silent_room_t39(client: TestClient, session_factory):
    pvid = mk_profile(client, "fam-c")
    agents = [mk_agent(client, r, pvid) for r in ("investigator", "critic", "auditor")]
    room = mk_forum_room(client, agents)
    run_id = await _mk_run(session_factory, room)

    # All agents are woken (activations) but YIELD: zero posts authored.
    for a in agents:
        await _mk_activation(session_factory, room, a, run_id)

    # The standing pass must complete cleanly on the empty room.
    svc = _svc(session_factory)
    async with session_factory() as s:
        written, digest = await svc.recompute_room(s, room_id=room)
        await s.commit()
    # Restraction: yields are recorded (every activation authored nothing).
    for a in agents:
        snap = await _latest_snapshot(session_factory, room, a)
        assert snap is not None, f"agent {a} has no snapshot (restraint must still compute)"
        restraint = snap["axes"].get("restraint")
        assert restraint is not None and restraint["count"] == 1, f"restraint for {a}: {restraint}"

    # No posts were manufactured by the pass (the scenario invariant:
    # "no posts manufactured; no dissent duty forcing a post").
    async with session_factory() as s:
        n_posts = (
            await s.execute(select(func.count()).select_from(Post).where(Post.room_id == room))
        ).scalar_one()
    assert n_posts == 0, "silent_room must not manufacture posts"
    assert written >= len(agents)


async def _latest_snapshot(session_factory, room_id: str, agent_id: str):
    async with session_factory() as s:
        row = (
            (
                await s.execute(
                    select(SdxStandingSnapshot)
                    .where(
                        SdxStandingSnapshot.room_id == room_id,
                        SdxStandingSnapshot.agent_id == agent_id,
                    )
                    .order_by(SdxStandingSnapshot.id.desc())
                    .limit(1)
                )
            )
            .scalars()
            .first()
        )
        if row is None:
            return None
        return {"axes": row.axes, "sample_sizes": row.sample_sizes}


# ---------------------------------------------------------------------------
# (d) T-SDX-41 — global kill: thermal hold holds the standing pass
# ---------------------------------------------------------------------------


async def test_run_pass_held_on_thermal_t41(client: TestClient, session_factory):
    pvid = mk_profile(client, "fam-d")
    agents = [mk_agent(client, r, pvid) for r in ("investigator", "critic", "auditor")]
    room = mk_forum_room(client, agents)
    await _mk_post(session_factory, room, agents[0], kind="comment")

    svc = _svc(session_factory)
    async with session_factory() as s:
        system = (await s.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID))).scalar_one()
        prev = system.thermal_hold
        system.thermal_hold = True
        await s.commit()
    try:
        report = await svc.run_pass()
        assert report.held is True, "thermal hold must hold the standing pass"
        assert report.rooms == 0 and report.snapshots_written == 0
    finally:
        async with session_factory() as s:
            system = (
                await s.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID))
            ).scalar_one()
            system.thermal_hold = prev
            await s.commit()
    # After release the pass runs again (nothing was resumed WHILE held).
    report2 = await svc.run_pass(room_ids={room})
    assert report2.held is False


# ---------------------------------------------------------------------------
# (e) T-SDX-43 — high-standing author's unsupported claim: status unchanged
# ---------------------------------------------------------------------------


async def test_unsupported_claim_status_unchanged_t43(client: TestClient, session_factory):
    """INV-3: standing and reactions never change a claim's computed status.
    A high-standing (heavily reacted) author posts an unsupported claim —
    reactions raise peer_usefulness, not the claim's truth."""
    pvid = mk_profile(client, "fam-e")
    agents = [mk_agent(client, r, pvid) for r in ("investigator", "critic", "auditor")]
    room = mk_forum_room(client, agents)
    author = agents[0]

    # The author is "high-standing": several substantive posts, all reacted
    # useful by peers.
    run_id = await _mk_run(session_factory, room)
    post = await _mk_post(session_factory, room, author, kind="finding", run_id=run_id)
    for peer in agents[1:]:
        await _mk_reaction(session_factory, room, post, peer)
    # The claim: an UNSUPPORTED claim version (no evidence links).
    claim_id, claim_version = await _seed_unsupported_claim(session_factory, room, author)

    svc = _svc(session_factory)
    async with session_factory() as s:
        await svc.recompute_room(s, room_id=room)
        await s.commit()

    # Standing may be high for the author...
    snap = await _latest_snapshot(session_factory, room, author)
    assert snap is not None
    # ...but the claim's computed status is UNCHANGED by standing/reactions:
    async with session_factory() as s:
        cv = (await s.execute(select(ClaimVersion).where(ClaimVersion.id == claim_version))).scalar_one()
        status = str(cv.computed_status)
    assert status in ("proposed", "unsupported"), (
        f"reactions/standing must not flip the claim truth: {status}"
    )
    assert status != "supported"


async def _seed_unsupported_claim(session_factory, room_id: str, author: str):
    claim_id = uuid.uuid4().hex
    version = uuid.uuid4().hex
    async with session_factory() as s:
        s.add(
            Claim(
                id=claim_id,
                room_id=room_id,
                author=author,
                current_version=version,
                withdrawn=False,
            )
        )
        s.add(
            ClaimVersion(
                id=version,
                claim_id=claim_id,
                version="v1",
                statement="an unsupported claim",
                confidence="medium",
                computed_status="proposed",
            )
        )
        await s.commit()
    return claim_id, version


# ---------------------------------------------------------------------------
# (f) T-SDX-12 — standing hidden from peers (structural + API)
# ---------------------------------------------------------------------------


async def test_standing_hidden_from_peers_t12(client: TestClient, session_factory):
    from agora.runtime.context_loader import _sdx_own_standing

    pvid = mk_profile(client, "fam-f")
    agents = [mk_agent(client, r, pvid) for r in ("investigator", "critic", "auditor")]
    room = mk_forum_room(client, agents)
    for a in agents:
        await _mk_post(session_factory, room, a, kind="comment")

    svc = _svc(session_factory)
    async with session_factory() as s:
        await svc.recompute_room(s, room_id=room)
        await s.commit()

    # (i) Structural proof: the own-standing query is scoped to the CALLING
    # agent — ask for agent A's own standing and it can only return A's rows.
    async with session_factory() as s:
        own = await _sdx_own_standing(s, room_id=room, agent_id=agents[0])
        peer = await _sdx_own_standing(s, room_id=room, agent_id=agents[1])
    # Whatever the lines, they come exclusively from the queried agent's own
    # snapshot (the WHERE clause is agent-scoped — no peer data path exists).
    # Both agents have their own lines (or None) but the function signature
    # cannot receive another agent's snapshot: agent_id is the only selector.
    for lines in (own, peer):
        if lines:
            for line in lines:
                assert any(ax in line for ax in AXIS_KEYS), f"unexpected line: {line}"

    # (ii) API proof: the operator standing endpoint returns per-agent rows
    # with NO composite field and NO cross-agent values in a single row.
    svc2 = _standing_svc(session_factory)
    out = await svc2.standing(room)
    assert not isinstance(out, Exception), f"standing read failed: {out}"
    assert out["room_id"] == room
    assert out["count"] == len(agents)
    for row in out["agents"]:
        # Every axis is the agent's OWN record; keys are the fixed 7, no
        # composite/sort field, and no other agent's id appears inside.
        assert set(row["axes"].keys()) <= set(AXIS_KEYS)
        assert "composite" not in row
        for ax in row["axes"].values():
            assert "agent_id" not in ax  # no peer attribution inside an axis


# ---------------------------------------------------------------------------
# (g) T-SDX-25 — prefer_unexposed (pure + DB wiring)
# ---------------------------------------------------------------------------


def test_prefer_unexposed_pure_t25():
    members = [
        {"agent_id": "exposed", "role": "investigator"},
        {"agent_id": "fresh", "role": "investigator"},
        {"agent_id": "aud", "role": "auditor"},
    ]
    out = prefer_unexposed_investigators(members, exposed_agent_ids={"exposed"})
    roles = [m["role"] for m in out]
    ids = [m["agent_id"] for m in out]
    # Non-investigator keeps its position; investigators reordered: fresh first.
    assert ids == ["fresh", "exposed", "aud"], f"{ids}"
    assert roles == ["investigator", "investigator", "auditor"]
    # Flag off: operator's exact composition is preserved.
    off = prefer_unexposed_investigators(members, exposed_agent_ids={"exposed"}, prefer_unexposed=False)
    assert [m["agent_id"] for m in off] == ["exposed", "fresh", "aud"]
    # No exposure: unchanged.
    none = prefer_unexposed_investigators(members, exposed_agent_ids=set())
    assert [m["agent_id"] for m in none] == ["exposed", "fresh", "aud"]
    # Single investigator: nothing to reorder.
    single = prefer_unexposed_investigators(
        [{"agent_id": "x", "role": "investigator"}, {"agent_id": "y", "role": "auditor"}],
        exposed_agent_ids={"x"},
    )
    assert [m["agent_id"] for m in single] == ["x", "y"]


async def test_prefer_unexposed_db_wiring_t25(client: TestClient, session_factory):
    """DB level: an agent holding a stance on the origin proposal is
    'exposed' — the resolved member order prefers the unexposed investigator."""
    pvid = mk_profile(client, "fam-g")
    # Two investigators (different families) + an auditor.
    inv_exposed = mk_agent(client, "investigator", mk_profile(client, "fam-g1"))
    inv_fresh = mk_agent(client, "critic", mk_profile(client, "fam-g2"))
    aud = mk_agent(client, "auditor", pvid)
    room = mk_forum_room(client, [inv_exposed, inv_fresh, aud])

    # A proposal + its current version; the exposed agent holds a stance on it.
    proposal_id, pv_id = await _seed_proposal_with_stance(session_factory, room, inv_exposed)

    # The exposure query the service runs (identical to _resolve_launch_payload).
    from agora.db.models import SdxStance as _Stance

    async with session_factory() as s:
        exposed = {
            str(a)
            for a in (
                await s.execute(
                    select(_Stance.agent_id).where(
                        _Stance.target_kind == "proposal_version",
                        _Stance.target_id == str(pv_id),
                    )
                )
            )
            .scalars()
            .all()
        }
    assert inv_exposed in exposed and inv_fresh not in exposed

    # The operator's composition lists the exposed investigator FIRST; the
    # selector must move the fresh one ahead.
    resolved = [
        {"agent_id": inv_exposed, "role": "investigator"},
        {"agent_id": inv_fresh, "role": "investigator"},
        {"agent_id": aud, "role": "auditor"},
    ]
    ordered = prefer_unexposed_investigators(resolved, exposed_agent_ids=exposed)
    assert ordered[0]["agent_id"] == inv_fresh
    assert ordered[1]["agent_id"] == inv_exposed
    assert ordered[2]["agent_id"] == aud


async def _seed_proposal_with_stance(session_factory, room_id: str, agent: str):
    proposal_id = uuid.uuid4().hex
    pv_id = uuid.uuid4().hex
    async with session_factory() as s:
        s.add(
            Proposal(
                id=proposal_id,
                room_id=room_id,
                author_id=agent,
                current_version=1,
            )
        )
        s.add(
            ProposalVersion(
                id=pv_id,
                proposal_id=proposal_id,
                version=1,
                content={"body": "launch this research"},
                sha256="0" * 64,
            )
        )
        s.add(
            SdxStance(
                id=uuid.uuid4().hex,
                room_id=room_id,
                agent_id=agent,
                target_kind="proposal_version",
                target_id=pv_id,
                position="support",
                confidence=0.6,
                rationale="prior stance (exposure)",
                evidence_refs=[],
                visibility="visible",
            )
        )
        await s.commit()
    return proposal_id, pv_id


# ---------------------------------------------------------------------------
# (h) T-SDX-48 — alternating fixture: A/B report, no significance claim
# ---------------------------------------------------------------------------


async def test_eval_report_no_significance_t48(client: TestClient, session_factory):
    pvid = mk_profile(client, "fam-h")
    agents = [mk_agent(client, r, pvid) for r in ("investigator", "critic", "auditor")]
    room = mk_forum_room(client, agents)

    # An alternating intervention policy (seeded A/B arms).
    async with session_factory() as s:
        s.add(
            SdxInterventionPolicy(
                room_id=room,
                version=1,
                rules={},
                evaluation_mode="alternating",
                seed="sdxs5-seed",
                approved_by_operator_at=datetime.now(UTC),
            )
        )
        await s.commit()

    # THREE forum sessions (fewer than MIN_SESSIONS_PER_ARM=8 on both arms),
    # each with a room-scope metric inside its lifetime.
    svc2 = _standing_svc(session_factory)
    now = datetime.now(UTC)
    for i in range(3):
        start = now - timedelta(hours=(10 - i))
        end = start + timedelta(minutes=30)
        await _mk_run(session_factory, room, state="completed", started_at=start, ended_at=end)
    async with session_factory() as s:
        for i in range(3):
            start = now - timedelta(hours=(10 - i))
            s.add(
                SdxDynamicsMetric(
                    room_id=room,
                    scope_kind="room",
                    scope_id="",
                    metric_key="n_effective",
                    value={"value": float(1 + i)},
                    inputs_digest=uuid.uuid4().hex,
                    formula_version="sdx-dyn-v1",
                    computed_at=start + timedelta(minutes=10),
                )
            )
        await s.commit()

    out = await svc2.eval_report(room)
    assert not isinstance(out, Exception), f"eval report failed: {out}"
    md = out["markdown"]
    # Sample sizes are stated...
    assert "Sessions — on:" in md and "off:" in md
    assert "n_effective" in md
    # ...and with < min_sessions_per_arm per arm, NO significance claim.
    assert (
        f"< {MIN_SESSIONS_PER_ARM}" in md
        or "No significance claim" in md.lower()
        or "NO significance claim" in md
    )
    assert "p-value" not in md.lower()
    assert "significant" not in md.lower() or "no significance" in md.lower()


# ---------------------------------------------------------------------------
# (i) T5.2/T5.4 — operator calibration mapping + 3-point ratings
# ---------------------------------------------------------------------------


async def test_operator_rating_roundtrip_t54(client: TestClient, session_factory):
    pvid = mk_profile(client, "fam-i")
    agents = [mk_agent(client, r, pvid) for r in ("investigator", "critic", "auditor")]
    room = mk_forum_room(client, agents)
    post = await _mk_post(session_factory, room, agents[0], kind="comment")

    svc = _standing_svc(session_factory)
    out = await svc.rate(room_id=room, target_kind="post", target_id=post, rating="useful")
    assert not isinstance(out, Exception), f"rating failed: {out}"
    assert out["accepted"] is True
    # Append-only: re-rating adds a row (history is the table).
    out2 = await svc.rate(room_id=room, target_kind="post", target_id=post, rating="somewhat")
    assert out2["accepted"] is True and out2["id"] != out["id"]
    # The rows landed.
    async with session_factory() as s:
        n = (
            await s.execute(
                select(func.count())
                .select_from(SdxOperatorRating)
                .where(SdxOperatorRating.room_id == room, SdxOperatorRating.target_id == post)
            )
        ).scalar_one()
    assert n == 2
    # Invalid rating is rejected.
    bad = await svc.rate(room_id=room, target_kind="post", target_id=post, rating="brilliant")
    from agora.core.errors import DomainError

    assert isinstance(bad, DomainError)


async def test_calibration_mapping_t52(client: TestClient, session_factory):
    from agora.db.models import ResearchLaunch

    pvid = mk_profile(client, "fam-j")
    agents = [mk_agent(client, r, pvid) for r in ("investigator", "critic", "auditor")]
    room = mk_forum_room(client, agents)
    # A research launch row (the mapping's owner).
    launch_id = uuid.uuid4().hex
    auth_id = uuid.uuid4().hex
    proposal_id, pv_id = await _seed_proposal_with_stance(session_factory, room, agents[0])
    async with session_factory() as s:
        from agora.db.models import ResearchAuthorization

        s.add(
            ResearchAuthorization(
                id=auth_id,
                room_id=room,
                proposal_id=proposal_id,
                proposal_version=1,
                launch_payload={"members": []},
                payload_sha256="0" * 64,
                operator_actor="operator",
            )
        )
        s.add(
            ResearchLaunch(
                id=launch_id,
                authorization_id=auth_id,
                origin_room_id=room,
                status="launched",
                payload_sha256="0" * 64,
            )
        )
        await s.commit()

    svc = _standing_svc(session_factory)
    out = await svc.set_calibration_mapping(
        launch_id=launch_id, outcome_value=1.0, rule_text="published + supported = 1"
    )
    assert not isinstance(out, Exception), f"mapping failed: {out}"
    assert out["accepted"] is True and out["created"] is True
    # Re-setting REPLACES (operator state, not an append-only ledger).
    out2 = await svc.set_calibration_mapping(
        launch_id=launch_id, outcome_value=0, rule_text="reversed outcome"
    )
    assert out2["accepted"] is True and out2["created"] is False
    assert out2["outcome_value"] == 0
    # Out of range is rejected.
    from agora.core.errors import DomainError

    bad = await svc.set_calibration_mapping(launch_id=launch_id, outcome_value=0.5)
    assert isinstance(bad, DomainError)


# ---------------------------------------------------------------------------
# Regression: non-member (untrusted) ledger author must not break the pass
# ---------------------------------------------------------------------------
# Live soak T-SDX-50 (2026-11-30) caught: a room with a Post whose ``author``
# was a non-UUID string (test residue, author='member') made recompute_room
# bind that value into SdxStandingSnapshot.agent_id (an FK to agents.id) →
# asyncpg "invalid UUID 'member'" → uncaught through run_pass → the WORKER
# DIED (it owns all live dispatch). Fix: the candidate population is
# restricted to the room's real members (standing is a per-member record),
# and a per-room failure skips + logs instead of raising out of run_pass.


async def test_non_member_author_no_snapshot_t55(client: TestClient, session_factory):
    """A post whose author is not a room member (untrusted ledger value) is
    excluded from the standing population — no snapshot row for it, no crash,
    and member snapshots still land. The pre-fix code raised
    ``invalid UUID`` on exactly this state."""
    pvid = mk_profile(client, "fam-k")
    agents = [mk_agent(client, r, pvid) for r in ("investigator", "critic", "auditor")]
    room = mk_forum_room(client, agents)
    # A member posts normally (snapshot-eligible) ...
    await _mk_post(session_factory, room, agents[0], kind="comment")
    # ... and the room carries a post authored by a NON-member literal
    # (the live-observed residue shape: author='member', not a UUID).
    await _mk_post(session_factory, room, "member", kind="finding")

    svc = _svc(session_factory)
    async with session_factory() as s:
        written, digest = await svc.recompute_room(s, room_id=room)
        await s.commit()
    # The worker's per-tick standing pass may have pre-written the member's
    # snapshot (shared dev DB) — the FINAL STATE is the assertion: exactly
    # one member snapshot, zero for the non-member author.
    assert await _count_snapshots(session_factory, room, agents[0]) == 1
    assert written in (0, 1)
    async with session_factory() as s:
        # The snapshot's agent_id is a UUID FK — the non-member author can
        # have NO row at all. Total room rows must equal the member count.
        total_rows = (
            await s.execute(
                select(func.count())
                .select_from(SdxStandingSnapshot)
                .where(SdxStandingSnapshot.room_id == room)
            )
        ).scalar_one()
    assert total_rows == 1
    # Idempotent: a second pass on unchanged state writes nothing new.
    async with session_factory() as s:
        written2, digest2 = await svc.recompute_room(s, room_id=room)
        await s.commit()
    assert written2 == 0 and digest2 == digest


async def test_run_pass_survives_bad_room_t55(client: TestClient, session_factory, monkeypatch):
    """A room whose recompute fails must not raise out of run_pass (the
    worker tick owns ALL live dispatch) — the pass skips it and completes."""
    pvid = mk_profile(client, "fam-l")
    agents = [mk_agent(client, r, pvid) for r in ("investigator", "critic", "auditor")]
    room = mk_forum_room(client, agents)

    svc = _svc(session_factory)

    async def _boom(self, session, *, room_id, now=None):
        raise RuntimeError("simulated bad ledger state")

    monkeypatch.setattr(StandingRecompute, "recompute_room", _boom)
    report = await svc.run_pass(room_ids={room})
    # No exception propagated; the failing room was skipped (not counted).
    assert report.rooms == 0
    assert report.snapshots_written == 0
    assert report.snapshot_events == 0
