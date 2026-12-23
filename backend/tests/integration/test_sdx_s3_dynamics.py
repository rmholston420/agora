"""SDX Phase S3 integration: dynamics edge projection + metric snapshots.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).

The pure formulas are covered by tests/unit/test_sdx_s3_dynamics.py. This
file exercises the DB-wired seams the unit tests cannot:
  * T-SDX-17 — edge extraction completeness: reply (posts.reply_target),
               mention (outbox direct_mention), reaction (post_reactions)
               all land in the projection with the §7.1 weights.
  * T-SDX-24 — INV-5: a post from a NON-TERMINAL child research run is
               excluded from edges + metrics until the run is terminal.
  * T-SDX-26/42 — recompute idempotency: a second pass on unchanged state
               writes ZERO new metric rows (unique digest dedup) and emits
               no second snapshot event.
  * T-SDX-21 — metric snapshots are immutable: the snapshot row carries
               formula_version + inputs_digest and is never updated (the
               service only ever INSERTs; a recompute on new input INSERTs a
               new row, never rewriting the old one).
  * T-SDX-41 — global kill: thermal/scheduling hold → run_pass is a no-op.
"""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from agora.db.models import (
    Event,
    Outbox,
    Post,
    PostReaction,
    Run,
    SdxDynamicsMetric,
    SdxInteractionEdge,
    SystemState,
    Thread,
)
from agora.db.session import make_engine, make_session_factory
from agora.main import create_app
from agora.services.dynamics_edges import derive_edges
from agora.services.dynamics_recompute import FORMULA_VERSION, DynamicsRecompute
from agora.services.mutations import SYSTEM_STATE_ID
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
        headers={"Idempotency-Key": f"sdxs3-{runid()}"},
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
        headers={"Idempotency-Key": f"sdxs3-{runid()}"},
        json={"family": family, "weights_id": f"sha256:{runid()}", "quant": "Q4_K_M", "runtime": "llama.cpp"},
    )
    assert r.status_code == 201, r.text
    # Agents reference the VERSION, not the profile.
    return prof["current_version_id"]


def mk_agent(client: TestClient, role: str, pvid: str) -> str:
    r = client.post(
        "/api/agents",
        headers={"Idempotency-Key": f"sdxs3-{runid()}"},
        json={
            "handle": f"sd3-{role}-{runid()}",
            "display_name": role,
            "default_role": role,
            "instructions": "You are a forum member.",
            "profile_version_id": pvid,
            "tool_permissions": {"search": True, "read": True},
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def mk_room(client: TestClient, agents: list[str]) -> str:
    # Protocol roles rotate over the member list (S2 convention).
    roles = ["investigator", "critic", "auditor"]
    members = [{"agent_id": a, "role": roles[i % len(roles)]} for i, a in enumerate(agents)]
    r = client.post(
        "/api/rooms",
        headers={"Idempotency-Key": f"sdxs3-{runid()}"},
        json={"title": f"sdxs3-{runid()}", "mode": "open_forum", "members": members},
    )
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


async def _mk_thread(session_factory, room_id: str) -> str:
    tid = uuid.uuid4().hex
    async with session_factory() as s:
        s.add(Thread(id=tid, room_id=room_id, title=f"thread-{runid()}"))
        await s.commit()
    return tid


async def _mk_run(session_factory, room_id: str, *, kind: str, state: str) -> str:
    rid = uuid.uuid4().hex
    async with session_factory() as s:
        s.add(
            Run(
                id=rid,
                room_id=room_id,
                state=state,  # type: ignore[arg-type]
                phase="INDEPENDENT",
                kind=kind,
                config_snapshot={},
                budget={},
            )
        )
        await s.commit()
    return rid


async def _mk_post(
    session_factory,
    room_id: str,
    author: str,
    *,
    thread_id: str | None = None,
    run_id: str | None = None,
    reply_target: str | None = None,
    intent: str | None = None,
) -> str:
    pid = uuid.uuid4().hex
    async with session_factory() as s:
        s.add(
            Post(
                id=pid,
                room_id=room_id,
                thread_id=thread_id,
                run_id=run_id,
                author=author,
                kind="comment",
                body=f"post-{pid[:8]}",
                reply_target=reply_target,
                intent=intent,
                tags=[],
            )
        )
        await s.commit()
    return pid


async def _mk_mention_outbox(session_factory, room_id: str, author: str, targets: list[str]) -> str:
    oid = uuid.uuid4().hex
    async with session_factory() as s:
        s.add(
            Outbox(
                id=oid,
                kind="forum.attention.derive",
                payload={
                    "room_id": room_id,
                    "reason": "direct_mention",
                    "author_agent_id": author,
                    "mention_agent_ids": targets,
                },
                deduplication_key=f"sdxs3-mention-{oid}",
            )
        )
        await s.commit()
    return oid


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


def _svc(session_factory) -> DynamicsRecompute:
    return DynamicsRecompute(_settings(), session_factory)


async def _edge_rows(session_factory, room_id: str) -> dict[tuple[str, str, str], float]:
    async with session_factory() as s:
        rows = (
            await s.execute(
                select(
                    SdxInteractionEdge.src_agent_id,
                    SdxInteractionEdge.dst_agent_id,
                    SdxInteractionEdge.edge_type,
                    SdxInteractionEdge.weight,
                ).where(SdxInteractionEdge.room_id == room_id)
            )
        ).all()
    return {(str(src), str(dst), str(t)): float(w) for src, dst, t, w in rows}


async def _metric_count(session_factory, room_id: str) -> int:
    async with session_factory() as s:
        n = (
            await s.execute(
                select(SdxDynamicsMetric.id)
                .where(SdxDynamicsMetric.room_id == room_id)
                .order_by(SdxDynamicsMetric.id)
            )
        ).all()
    return len(n)


async def _snapshot_events(session_factory, room_id: str) -> int:
    async with session_factory() as s:
        rows = (
            await s.execute(
                select(Event.id).where(Event.room_id == room_id, Event.event_type == "sdx.metrics.snapshot")
            )
        ).all()
    return len(rows)


# --- tests -------------------------------------------------------------------


async def test_edge_projection_completeness_t17(client: TestClient, session_factory):
    """T-SDX-17: reply + mention + reaction edges all land with §7.1 weights."""
    pa = mk_profile(client, "qwen")
    pb = mk_profile(client, "granite")
    ag_a = mk_agent(client, "investigator", pa)
    ag_b = mk_agent(client, "critic", pb)
    ag_c = mk_agent(client, "auditor", pb)
    room = mk_room(client, [ag_a, ag_b, ag_c])
    try:
        tid = await _mk_thread(session_factory, room)
        # a posts; b replies to a; b reacts to a's post; a mentions b.
        pa_post = await _mk_post(session_factory, room, ag_a, thread_id=tid)
        await _mk_post(session_factory, room, ag_b, thread_id=tid, reply_target=pa_post)
        await _mk_reaction(session_factory, room, pa_post, ag_b)
        await _mk_mention_outbox(session_factory, room, ag_a, [ag_b])

        svc = _svc(session_factory)
        edges_upserted, written, _digest = await _recompute(session_factory, svc, room)
        assert edges_upserted >= 3, edges_upserted
        assert written >= 1, written

        rows = await _edge_rows(session_factory, room)
        # reply: b -> a (1.0)
        assert rows.get((ag_b, ag_a, "reply")) == 1.0
        # reaction: b -> a (0.25)
        assert rows.get((ag_b, ag_a, "reaction")) == 0.25
        # mention: a -> b (0.5)
        assert rows.get((ag_a, ag_b, "mention")) == 0.5
        # No self-edges.
        assert not any(src == dst for (src, dst, _t) in rows)
    finally:
        await _cleanup(session_factory, room)


async def test_recompute_idempotent_t26_t42(client: TestClient, session_factory):
    """T-SDX-26/42: recompute on unchanged state writes ZERO new rows + no
    second event (digest-scoped dedup)."""
    pa = mk_profile(client, "qwen")
    ag_a = mk_agent(client, "investigator", pa)
    ag_b = mk_agent(client, "critic", pa)
    ag_c = mk_agent(client, "auditor", pa)
    room = mk_room(client, [ag_a, ag_b, ag_c])
    try:
        tid = await _mk_thread(session_factory, room)
        first = await _mk_post(session_factory, room, ag_a, thread_id=tid)
        await _mk_post(session_factory, room, ag_a, thread_id=tid, reply_target=first)
        # self-reply is dropped; the room still has posts → metrics written.

        svc = _svc(session_factory)
        await _recompute(session_factory, svc, room)
        first_metrics = await _metric_count(session_factory, room)
        first_events = await _snapshot_events(session_factory, room)
        assert first_metrics >= 1, first_metrics
        assert first_events == 1, first_events

        # Second pass on unchanged state → zero new metric rows, no event.
        await _recompute(session_factory, svc, room)
        assert await _metric_count(session_factory, room) == first_metrics
        assert await _snapshot_events(session_factory, room) == 1

        # Third pass (the digest must be STABLE across invocations).
        await _recompute(session_factory, svc, room)
        assert await _metric_count(session_factory, room) == first_metrics
        assert await _snapshot_events(session_factory, room) == 1
    finally:
        await _cleanup(session_factory, room)


async def test_child_run_excluded_until_terminal_t24(client: TestClient, session_factory):
    """T-SDX-24 (INV-5): a post from a NON-TERMINAL child research run is
    excluded from edges + metrics until the run is terminal."""
    pa = mk_profile(client, "qwen")
    pb = mk_profile(client, "granite")
    ag_a = mk_agent(client, "investigator", pa)
    ag_b = mk_agent(client, "critic", pb)
    ag_c = mk_agent(client, "auditor", pb)
    room = mk_room(client, [ag_a, ag_b, ag_c])
    try:
        tid = await _mk_thread(session_factory, room)
        # A non-terminal child research run.
        child_run = await _mk_run(session_factory, room, kind="research_protocol", state="active")
        # A post FROM the child run (excluded while active).
        hidden_post = await _mk_post(session_factory, room, ag_b, thread_id=tid, run_id=child_run)
        # ag_a replies to the hidden post. While the child run is active,
        # the hidden post is excluded → the reply edge must NOT appear.
        await _mk_post(session_factory, room, ag_a, thread_id=tid, reply_target=hidden_post)

        svc = _svc(session_factory)
        await _recompute(session_factory, svc, room)
        rows = await _edge_rows(session_factory, room)
        # The reply a→b must be absent (its target is excluded).
        assert (ag_a, ag_b, "reply") not in rows, rows

        # Now make the child run terminal (completed) → the post is
        # "published" and the reply edge appears on the next recompute.
        async with session_factory() as s:
            await s.execute(
                text("UPDATE runs SET state = 'completed' WHERE id = :id"),
                {"id": child_run},
            )
            await s.commit()
        await _recompute(session_factory, svc, room)
        rows = await _edge_rows(session_factory, room)
        assert (ag_a, ag_b, "reply") in rows, rows
    finally:
        await _cleanup(session_factory, room)


async def test_metric_snapshot_immutable_t21(client: TestClient, session_factory):
    """T-SDX-21: the snapshot row is immutable — it carries formula_version +
    inputs_digest, and a NEW input state INSERTs a new row (the old row is
    never rewritten)."""
    pa = mk_profile(client, "qwen")
    ag_a = mk_agent(client, "investigator", pa)
    ag_b = mk_agent(client, "critic", pa)
    ag_c = mk_agent(client, "auditor", pa)
    room = mk_room(client, [ag_a, ag_b, ag_c])
    try:
        tid = await _mk_thread(session_factory, room)
        await _mk_post(session_factory, room, ag_a, thread_id=tid)
        svc = _svc(session_factory)
        await _recompute(session_factory, svc, room)
        async with session_factory() as s:
            rows = (
                await s.execute(
                    select(
                        SdxDynamicsMetric.formula_version,
                        SdxDynamicsMetric.inputs_digest,
                        SdxDynamicsMetric.metric_key,
                    ).where(SdxDynamicsMetric.room_id == room)
                )
            ).all()
        assert len(rows) >= 1
        for fv, digest, key in rows:
            assert fv == FORMULA_VERSION
            assert digest is not None and len(digest) == 64
            assert key is not None

        # A NEW post changes the input state → the digest changes → a new
        # snapshot row set is INSERTed; the metric row count grows (the old
        # rows are NOT updated in place).
        await _mk_post(session_factory, room, ag_a, thread_id=tid)
        await _recompute(session_factory, svc, room)
        async with session_factory() as s:
            digests = {
                r[0]
                for (r,) in (
                    await s.execute(
                        select(SdxDynamicsMetric.inputs_digest).where(SdxDynamicsMetric.room_id == room)
                    )
                ).all()
            }
        # At least two distinct input digests: the original + the new state.
        assert len(digests) >= 2, digests
    finally:
        await _cleanup(session_factory, room)


async def test_run_pass_held_on_thermal_t41(client: TestClient, session_factory):
    """T-SDX-41: a thermal/scheduling hold makes run_pass a no-op (held)."""
    # Set the global system hold, run a pass (expect held), then clear it.
    async with session_factory() as s:
        system = (await s.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID))).scalar_one()
        prev = system.thermal_hold
        system.thermal_hold = True
        await s.commit()
    try:
        svc = _svc(session_factory)
        report = await svc.run_pass()
        assert report.held is True, report
        assert report.rooms == 0, report
    finally:
        async with session_factory() as s:
            await s.execute(
                text("UPDATE system_state SET thermal_hold = :v WHERE id = :id"),
                {"v": prev, "id": SYSTEM_STATE_ID},
            )
            await s.commit()


async def test_candidate_bound_active_recent_cold_sdx016(client: TestClient, session_factory):
    """ADR-SDX-016 (§7.2): the production pass (``room_ids=None``) is bounded to
    rooms with an **active** session (nonterminal run) or a **recently-closed**
    one (``ended_at`` within the 1h window). A **cold** room (no such run) and
    an **old-closed** room (``ended_at`` > 1h) are skipped. An explicit
    ``room_ids`` override still recomputes a cold room (T-SDX-45 / tests).

    The shared dev DB may hold other active forum rooms (the live soak room),
    so the assertions are RELATIVE to the seeded rooms, not absolute counts."""
    pa = mk_profile(client, "qwen")
    ag_a = mk_agent(client, "investigator", pa)
    ag_b = mk_agent(client, "critic", pa)
    ag_c = mk_agent(client, "auditor", pa)
    room_active = mk_room(client, [ag_a, ag_b, ag_c])
    room_recent = mk_room(client, [ag_a, ag_b, ag_c])
    room_cold = mk_room(client, [ag_a, ag_b, ag_c])
    room_old = mk_room(client, [ag_a, ag_b, ag_c])
    try:
        # Give every room committed content so a recompute WOULD write metrics.
        for room in (room_active, room_recent, room_cold, room_old):
            tid = await _mk_thread(session_factory, room)
            first = await _mk_post(session_factory, room, ag_a, thread_id=tid)
            await _mk_post(session_factory, room, ag_b, thread_id=tid, reply_target=first)

        # room_active: a nonterminal run → candidate.
        await _mk_run(session_factory, room_active, kind="research_protocol", state="active")
        # room_recent: a completed run whose ended_at is now (within the 1h window).
        recent_run = await _mk_run(session_factory, room_recent, kind="research_protocol", state="completed")
        # room_old: a completed run whose ended_at is 2h ago (OUTSIDE the window).
        old_run = await _mk_run(session_factory, room_old, kind="research_protocol", state="completed")
        async with session_factory() as s:
            await s.execute(text("UPDATE runs SET ended_at = now() WHERE id = :id"), {"id": recent_run})
            await s.execute(
                text("UPDATE runs SET ended_at = now() - interval '2 hours' WHERE id = :id"),
                {"id": old_run},
            )
            # room_cold: leave it with no run at all.
            await s.commit()

        svc = _svc(session_factory)
        # --- Production pass (room_ids=None): bounded to the §7.2 set -------
        await svc.run_pass(now=datetime.now(UTC))
        assert await _metric_count(session_factory, room_active) >= 1, "active room must be recomputed"
        assert await _metric_count(session_factory, room_recent) >= 1, (
            "recently-closed room must be recomputed"
        )
        assert await _metric_count(session_factory, room_cold) == 0, (
            "cold room must be skipped by the §7.2 bound"
        )
        assert await _metric_count(session_factory, room_old) == 0, "old-closed (>1h) room must be skipped"

        # --- Override pass (room_ids={room_cold}): bypasses the bound -------
        await svc.run_pass(now=datetime.now(UTC), room_ids={room_cold})
        assert await _metric_count(session_factory, room_cold) >= 1, (
            "room_ids override must bypass the recency gate"
        )
    finally:
        for room in (room_active, room_recent, room_cold, room_old):
            await _cleanup(session_factory, room)


async def test_extract_room_edges_pure_layer(client: TestClient, session_factory):
    """T-SDX-17 pure-layer: derive_edges accumulates weight per (src,dst,type)."""
    from agora.services.dynamics_edges import EdgeInput

    ins = [
        EdgeInput(src="a", dst="b", edge_type="reply"),
        EdgeInput(src="a", dst="b", edge_type="reply"),
        EdgeInput(src="a", dst="b", edge_type="mention"),
        EdgeInput(src="a", dst="a", edge_type="reply"),  # self → dropped
    ]
    out = derive_edges(ins)
    by = {(e.src, e.dst, e.edge_type): e.weight for e in out}
    assert by[("a", "b", "reply")] == 2.0
    assert by[("a", "b", "mention")] == 0.5
    assert not any(e.src == e.dst for e in out)


async def test_projection_rebuild_script_t45(client: TestClient, session_factory):
    """T-SDX-45: `sdx_rebuild_projections.py` reproduces the edge projection
    from committed state and is IDEMPOTENT — a second run on unchanged state
    writes 0 new rows (spec §10.3). The script is the literal acceptance
    criterion, so this drives it as a SUBPROCESS (the same binary the
    operator runs), not the service directly."""
    import os
    import subprocess
    from pathlib import Path

    repo = Path(__file__).resolve().parents[3]
    script = repo / "scripts" / "sdx_rebuild_projections.py"
    venv_python = repo / "backend" / ".venv" / "bin" / "python"
    # Subprocess is a fresh process: strip ambient AGORA_* product config
    # (conftest scrub covers os.environ, but never trust inheritance here).
    script_env = {
        k: v
        for k, v in os.environ.items()
        if not (k.startswith("AGORA_") and k not in {"AGORA_DATABASE_URL", "DBOS_SYSTEM_DATABASE_URL"})
    }
    script_env["AGORA_FEATURE_SOCIAL_DYNAMICS"] = "1"
    # The script loads .env.local via setdefault; pin loopback explicitly so
    # a docker-internal AGORA_SEARXNG_URL there cannot SEC-4-fail the run.
    script_env["AGORA_SEARXNG_URL"] = "http://127.0.0.1:8889"

    pa = mk_profile(client, "qwen")
    a1 = mk_agent(client, "investigator", pa)
    a2 = mk_agent(client, "critic", pa)
    a3 = mk_agent(client, "auditor", pa)
    room = mk_room(client, [a1, a2, a3])
    try:
        # Committed interactions: a reply (weight 1.0) + a reaction (0.25) +
        # a mention outbox intent (0.5) — the three v1.1 edge sources.
        p1 = await _mk_post(session_factory, room, a1)
        await _mk_post(session_factory, room, a2, reply_target=p1)
        await _mk_reaction(session_factory, room, p1, a2)
        await _mk_mention_outbox(session_factory, room, a1, [a2])

        # Run 1: the rebuild reproduces the projection from committed state.
        r1 = subprocess.run(
            [str(venv_python), str(script), "--room", room],
            env=script_env,
            capture_output=True,
            text=True,
        )
        assert r1.returncode == 0, r1.stderr
        edges = await _edge_rows(session_factory, room)
        assert (a2, a1, "reply") in edges, "rebuild reproduced the reply edge (replyer→parent author)"
        assert (a2, a1, "reaction") in edges, "rebuild reproduced the reaction edge (reactor→post author)"
        assert (a1, a2, "mention") in edges, "rebuild reproduced the mention edge (mentioner→mentioned)"
        m1 = await _metric_count(session_factory, room)
        assert m1 > 0, "rebuild wrote metric snapshots"

        # Run 2: unchanged state → the script writes 0 new rows (idempotent).
        r2 = subprocess.run(
            [str(venv_python), str(script), "--room", room],
            env=script_env,
            capture_output=True,
            text=True,
        )
        assert r2.returncode == 0, r2.stderr
        assert "new_metrics=0" in r2.stdout, r2.stdout
        edges2 = await _edge_rows(session_factory, room)
        assert edges2 == edges, "re-run did not alter the projection"
        assert await _metric_count(session_factory, room) == m1, "re-run wrote no new metrics"
    finally:
        await _cleanup(session_factory, room)


# --- regression: operator pseudo-author poison edge (2026-12-02 r7) ---------


async def test_operator_note_reply_does_not_poison_dynamics_sdx020(client: TestClient, session_factory):
    """ADR-SDX-020 (r7 crash): an agent REPLYING TO (or reacting to) an
    operator nudge note used to yield a reply/reaction edge with
    ``"operator"`` (a bare String, NOT an agent UUID) as an endpoint. The
    SdxInteractionEdge upsert binds endpoints into UUID FK columns, so the
    dynamics pass threw ``invalid UUID 'operator'`` on EVERY 0.5s worker tick.
    Because the dynamics pass runs in the worker's main loop (no per-room
    isolation), one such room crash-restarted the whole worker process.
    r7 solo arm: the agent answered the round-1 nudge. The operator is a
    control actor, not a panel member — agent<->operator edges are not panel
    dynamics; the query layer must drop them so the pass survives."""
    pa = mk_profile(client, "qwen")
    pb = mk_profile(client, "granite")
    ag_a = mk_agent(client, "investigator", pa)
    ag_b = mk_agent(client, "critic", pb)
    ag_c = mk_agent(client, "auditor", pb)  # open_forum needs 3-6 members (ADR-0039)
    room = mk_room(client, [ag_a, ag_b, ag_c])
    try:
        tid = await _mk_thread(session_factory, room)
        # The operator nudge note (T4.3: Post.author = "operator", a String).
        op_post = await _mk_post(session_factory, room, "operator", thread_id=tid)
        # The agent ANSWERS the nudge (ADR-0066f expects this) + reacts to it.
        await _mk_post(session_factory, room, ag_b, thread_id=tid, reply_target=op_post)
        await _mk_reaction(session_factory, room, op_post, ag_b)
        # A normal agent<->agent reply must still project.
        pa_post = await _mk_post(session_factory, room, ag_a, thread_id=tid)
        await _mk_post(session_factory, room, ag_b, thread_id=tid, reply_target=pa_post)

        svc = _svc(session_factory)
        # Pre-fix this RAISED (invalid UUID) — the production entry point is
        # the worker-tick path that died.
        edges_upserted, written, _ = await _recompute(session_factory, svc, room)
        assert edges_upserted >= 1, edges_upserted

        rows = await _edge_rows(session_factory, room)
        # No 'operator' endpoint in ANY projected edge.
        assert not any("operator" in (src, dst) for (src, dst, _t) in rows), rows
        # The agent<->agent reply still lands with the §7.1 weight.
        assert rows.get((ag_b, ag_a, "reply")) == 1.0
    finally:
        await _cleanup(session_factory, room)


# --- plumbing ----------------------------------------------------------------


async def _recompute(session_factory, svc: DynamicsRecompute, room_id: str):
    """Drive one room through the PRODUCTION entry point (run_pass restricted
    to the room) so the snapshot event is emitted exactly as in the worker
    tick. Returns ``(edges_upserted, metrics_written, digest=None)`` — the
    digest is per-room internal, the report carries aggregate counters."""
    report = await svc.run_pass(now=datetime.now(UTC), room_ids={room_id})
    return report.edges_upserted, report.metrics_written, None


async def _cleanup(session_factory, room_id: str) -> None:
    """Best-effort teardown of the room + its SDX projections."""
    async with session_factory() as s:
        try:
            await s.execute(text("DELETE FROM rooms WHERE id = :id"), {"id": room_id})
            await s.commit()
        except BaseException:
            await s.rollback()
