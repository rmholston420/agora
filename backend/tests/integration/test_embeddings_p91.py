"""P9.1 / ADR-0036 — embeddings + hybrid library search (live tests).

Live (no mocks of the DB) against the real schema with the pgvector
`passages.embedding` column. The EMBEDDER is a deterministic fake (a pure
Python object, exactly the seam `Embedder` exists for) — the vector leg,
RRF fusion, visibility, fallback, and backfill are all exercised against
the real Postgres.

Visibility model under test: the agent is IN `PHASE_INDEPENDENT`, so its
visible set is §6.6's independent set — own discoveries (sources fetched
by its activation) + operator grants with no owner agent. Sources
seeded with `granted_by="operator", owner_agent_id=None` are therefore
visible to the room's agents; a grant scoped to ANOTHER room is not.

Covers:
* disabled default: mode `fts` never calls the embedder, zero behavior
  change (a counting fake stays at 0 calls).
* hybrid: the vector leg ranks by embedding; mode tag present.
* visibility: the vector leg cannot rank what the FTS leg cannot see —
  a peer room's nearest-neighbor vector is still invisible.
* determinism: fusion order is stable across runs.
* fallback: an `http_error` embed outcome degrades to FTS and tags every
  hit `mode: "fts_fallback"` with the FTS results intact.
* cache key: `fts` vs `hybrid` differ; an embedder fingerprint change
  differs; T5.4 default keys unchanged.
* backfill: unembedded rows get vectors; a failing batch leaves its rows
  NULL while later batches still embed.
"""

from __future__ import annotations

import hashlib
import json
import uuid

import pytest
from sqlalchemy import select, text

from agora.db.models import Activation, Agent, Passage, ProtocolRole, Room, Run, Source, SourceVersion
from agora.llm.embedder import EmbedderResult
from agora.services import library
from agora.services.embed_backfill import embed_backfill
from agora.services.visibility import PHASE_INDEPENDENT, Principal, make_grant


def uid() -> str:
    return str(uuid.uuid4())


def rid() -> str:
    return uuid.uuid4().hex[:10]


# --- deterministic fake embedder (pure Python — the seam, not a mock DB) -------


class FakeEmbedder:
    """Maps texts to stable 4-dim vectors derived from a sha256 of the
    text; counts calls; `fail=True` returns the http_error degradation."""

    DIM = 4

    def __init__(self, *, model: str = "fake-emb", fail: bool = False) -> None:
        self.model = model
        self.fail = fail
        self.calls: list[list[str]] = []
        self.learned_dim: int | None = None

    @property
    def dim(self) -> int | None:
        return self.learned_dim or self.DIM

    @classmethod
    def _vec(cls, text: str) -> list[float]:
        h = hashlib.sha256(text.encode("utf-8")).digest()
        return [b / 255.0 for b in h[: cls.DIM]]

    def vec_for(self, text: str) -> list[float]:
        return self._vec(text)

    async def embed(self, texts: list[str]) -> EmbedderResult:
        self.calls.append(list(texts))
        if self.fail:
            return EmbedderResult(outcome="http_error", detail="endpoint down (test)")
        vectors = [self._vec(t) for t in texts]
        self.learned_dim = self.DIM
        return EmbedderResult(outcome="ok", vectors=vectors, dim=self.DIM)


# --- seeding (mirrors test_library_t54.py conventions) --------------------------


async def _seed_room(session_factory) -> str:
    r = Room(id=uid(), title=f"hyb-{rid()}", mode="research")
    async with session_factory() as session:
        session.add(r)
        await session.commit()
    return r.id


async def _seed_agent(session_factory, handle: str) -> str:
    a = Agent(id=uid(), handle=handle, display_name=handle, default_role=ProtocolRole.investigator)
    async with session_factory() as session:
        session.add(a)
        await session.commit()
    return a.id


async def _seed_run(session_factory, room_id: str) -> str:
    r = Run(
        id=uid(),
        room_id=room_id,
        state="active",
        phase="independent",
        phase_generation=1,
        config_snapshot={"mode": "research"},
        budget={"max": 1000},
        spent={},
        reserved={},
    )
    async with session_factory() as session:
        session.add(r)
        await session.commit()
    return r.id


async def _seed_activation(session_factory, room_id: str, agent_id: str, run_id: str) -> str:
    aid = uid()
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        session.add(
            Activation(
                id=aid,
                run_id=run_id,
                room_id=room_id,
                agent_id=agent_id,
                epoch=room.control_epoch,
                phase_generation=1,
            )
        )
        await session.commit()
    return aid


async def _seed_source(
    session_factory,
    bodies: list[str],
    *,
    tag: str = "",
    fetching_activation_id: str | None = None,
    room_id: str | None = None,
    owner_agent_id: str | None = None,
) -> tuple[str, list[str]]:
    """Source + version + passages. When `room_id` is given, issues the
    operator grant (`granted_by="operator"`, owner as passed) — the
    shared-evidence path of the §6.6 independent set. Returns
    (source_version_id, passage_ids)."""
    h = hashlib.sha256(f"{rid()}-{tag}".encode()).hexdigest()
    sv_id = uid()
    pids: list[str] = []
    async with session_factory() as session:
        src = Source(
            id=uid(),
            canonical_url=f"https://example.org/{h}",
            domain="example.org",
            display_title=f"fixture-{tag}",
        )
        session.add(src)
        await session.flush()
        sv = SourceVersion(
            id=sv_id,
            source_id=src.id,
            fetch_status="ok",
            fetch_type="http",
            normalized_hash=h,
            normalization_version=1,
            extracted_text="\n\n".join(bodies),
            original_length=sum(len(b) for b in bodies),
            normalized_length=sum(len(b) for b in bodies),
            raw_body_hash=h,
            fetching_activation_id=fetching_activation_id,
        )
        session.add(sv)
        await session.flush()
        offset = 0
        for ordinal, b in enumerate(bodies):
            pid = uid()
            pids.append(pid)
            session.add(
                Passage(
                    id=pid,
                    source_version_id=sv.id,
                    ordinal=ordinal,
                    char_start=offset,
                    char_end=offset + len(b),
                    text=b,
                    tsv=b,
                )
            )
            offset += len(b) + 2
        await session.flush()
        for pid in pids:
            await session.execute(
                text("UPDATE passages SET tsv = to_tsvector('english', text) WHERE id = :id"),
                {"id": pid},
            )
        if room_id is not None:
            await make_grant(
                session,
                source_version_id=sv_id,
                room_id=room_id,
                granted_by="operator",
                owner_agent_id=owner_agent_id,
            )
        await session.commit()
    return sv_id, pids


async def _set_embedding(session_factory, passage_id: str, vector: list[float]) -> None:
    async with session_factory() as session:
        await session.execute(
            text("UPDATE passages SET embedding = :v WHERE id = :id"),
            {"v": json.dumps(vector), "id": passage_id},
        )
        await session.commit()


async def _cleanup(session_factory, room_id: str) -> None:
    """FK-safe teardown: sweep source_versions by BOTH grants AND by the
    room's own activations (own discoveries have no grant row, but their
    `fetching_activation_id` still references the activation we must delete)."""
    async with session_factory() as session:
        grant_svs = (
            (
                await session.execute(
                    text("SELECT source_version_id FROM source_access_grants WHERE room_id = :r"),
                    {"r": room_id},
                )
            )
            .scalars()
            .all()
        )
        fetched_svs = (
            (
                await session.execute(
                    text(
                        "SELECT sv.id FROM source_versions sv "
                        "JOIN activations a ON a.id = sv.fetching_activation_id "
                        "WHERE a.room_id = :r"
                    ),
                    {"r": room_id},
                )
            )
            .scalars()
            .all()
        )
        svs = list({*grant_svs, *fetched_svs})
        if svs:
            await session.execute(
                text("DELETE FROM passages WHERE source_version_id = ANY(:ids)"), {"ids": svs}
            )
        await session.execute(text("DELETE FROM source_access_grants WHERE room_id = :r"), {"r": room_id})
        if svs:
            await session.execute(text("DELETE FROM source_versions WHERE id = ANY(:ids)"), {"ids": svs})
        await session.execute(text("DELETE FROM runs WHERE room_id = :r"), {"r": room_id})
        await session.execute(text("DELETE FROM activations WHERE room_id = :r"), {"r": room_id})
        await session.execute(text("DELETE FROM rooms WHERE id = :r"), {"r": room_id})
        await session.commit()


@pytest.fixture(scope="module")
def engine():
    from agora.db.session import make_engine
    from agora.settings import load_settings

    return make_engine(load_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    from agora.db.session import make_session_factory

    return make_session_factory(engine)


def _agent_principal(agent_id: str, room_id: str, activation_id: str) -> Principal:
    return Principal(
        role="agent",
        agent_id=agent_id,
        room_id=room_id,
        run_id=None,
        phase=PHASE_INDEPENDENT,
        activation_id=activation_id,
    )


async def _world(session_factory) -> dict:
    """Room + agent + 3 sources, all visible to the agent's independent
    set: A is its OWN discovery (fetched by its activation); B and C are
    operator-shared (grant, no owner). Each source = 1 passage.

    A: 'quark confinement in the lattice'      (FTS: quark/lattice)
    B: 'western quadrant weather patterns'      (FTS: unique words)
    C: 'quark lattice appears again'            (FTS: quark/lattice)
    """
    room = await _seed_room(session_factory)
    agent = await _seed_agent(session_factory, f"hyb-{rid()}")
    run = await _seed_run(session_factory, room)
    act = await _seed_activation(session_factory, room, agent, run)
    sv_a, pa = await _seed_source(
        session_factory,
        ["quark confinement in the lattice"],
        tag="A",
        fetching_activation_id=act,
    )
    sv_b, pb = await _seed_source(
        session_factory, ["western quadrant weather patterns"], tag="B", room_id=room
    )
    sv_c, pc = await _seed_source(session_factory, ["quark lattice appears again"], tag="C", room_id=room)
    return {
        "room": room,
        "agent": agent,
        "act": act,
        "sv_a": sv_a,
        "sv_b": sv_b,
        "sv_c": sv_c,
        "pa": pa,
        "pb": pb,
        "pc": pc,
    }


# --- disabled default (ADR-0036 §4: zero behavior change) -----------------------


async def test_mode_fts_default_never_calls_embedder(session_factory):
    w = await _world(session_factory)
    emb = FakeEmbedder()
    pr = _agent_principal(w["agent"], w["room"], w["act"])
    async with session_factory() as session:
        res = await library.library_search(session, pr, "quark", mode=library.MODE_FTS, embedder=emb)
    assert len(emb.calls) == 0, "fts mode must never call the embedder"
    # Result shape unchanged: no mode tag in fts mode (T5.4 forward-compat).
    assert all("mode" not in r for r in res)
    assert {r["source_version_id"] for r in res} == {w["sv_a"], w["sv_c"]}
    await _cleanup(session_factory, w["room"])


async def test_mode_hybrid_without_embedder_falls_back(session_factory):
    w = await _world(session_factory)
    pr = _agent_principal(w["agent"], w["room"], w["act"])
    async with session_factory() as session:
        res = await library.library_search(session, pr, "quark", mode=library.MODE_HYBRID, embedder=None)
    assert res, "FTS fallback must still return the keyword hits"
    assert all(r["mode"] == library.MODE_FTS_FALLBACK for r in res)
    await _cleanup(session_factory, w["room"])


# --- hybrid / vector semantics ----------------------------------------------------


async def test_vector_mode_ranks_by_embedding(session_factory):
    """Vector leg: the query's exact vector (the fake embedder IS the
    semantics) points at A → A is first. FTS for the same query is the
    lexical control."""
    w = await _world(session_factory)
    emb = FakeEmbedder()
    query = "confinement lattice quark"
    await _set_embedding(session_factory, w["pa"][0], emb.vec_for(query))
    await _set_embedding(session_factory, w["pb"][0], emb.vec_for("something entirely different"))
    await _set_embedding(session_factory, w["pc"][0], emb.vec_for("another unrelated passage"))
    pr = _agent_principal(w["agent"], w["room"], w["act"])
    async with session_factory() as session:
        vec = await library.library_search(session, pr, query, mode=library.MODE_VECTOR, embedder=emb)
        fts = await library.library_search(session, pr, query, mode=library.MODE_FTS)
    # Vector: A is the query's own vector → nearest (distance 0).
    assert vec and vec[0]["passage_id"] == w["pa"][0]
    assert all(r["mode"] == library.MODE_VECTOR for r in vec)
    # FTS control: websearch_to_tsquery AND-joins the words → only A has all
    # of 'confinement' + 'lattice' + 'quark' (C lacks 'confinement').
    assert {r["source_version_id"] for r in fts} == {w["sv_a"]}
    await _cleanup(session_factory, w["room"])


async def test_hybrid_fusion_deterministic_and_tagged(session_factory):
    w = await _world(session_factory)
    emb = FakeEmbedder()
    query = "lattice patterns"
    # Distinct stable vectors (hashed by passage id → never equal).
    for pid in (w["pa"][0], w["pb"][0], w["pc"][0]):
        await _set_embedding(session_factory, pid, emb.vec_for(pid))
    pr = _agent_principal(w["agent"], w["room"], w["act"])
    async with session_factory() as session:
        r1 = await library.library_search(session, pr, query, mode=library.MODE_HYBRID, embedder=emb)
        r2 = await library.library_search(session, pr, query, mode=library.MODE_HYBRID, embedder=emb)
    assert [x["passage_id"] for x in r1] == [x["passage_id"] for x in r2]
    assert r1, "hybrid must return the visible set (3 passages)"
    assert all(x["mode"] == library.MODE_HYBRID for x in r1)
    # RRF scores strictly decreasing when legs disagree on order.
    scores = [float(x["rrf_score"]) for x in r1]
    assert scores == sorted(scores, reverse=True)
    assert len(set(scores)) == len(scores)
    await _cleanup(session_factory, w["room"])


async def test_vector_leg_cannot_rank_invisible_passage(session_factory):
    """§10.3: a peer room's nearest-neighbor vector stays invisible. The
    nearest vector in the WHOLE table is source X (room 2); the agent in
    room 1 must never see it in either vector or hybrid mode."""
    room1 = await _seed_room(session_factory)
    agent1 = await _seed_agent(session_factory, f"vis-{rid()}")
    room2 = await _seed_room(session_factory)
    emb = FakeEmbedder()
    query = "invisible nearest neighbor probe"
    qv = emb.vec_for(query)

    # Room 1, agent1's activation fetches its own discovery (visible).
    run1 = await _seed_run(session_factory, room1)
    act1 = await _seed_activation(session_factory, room1, agent1, run1)
    sv_a, pa = await _seed_source(
        session_factory,
        ["visible passage alpha one"],
        tag="VA",
        fetching_activation_id=act1,
    )
    sv_b, pb = await _seed_source(session_factory, ["visible passage beta two"], tag="VB", room_id=room1)
    # Room 2: operator-granted to room 2 only → the global nearest vector.
    sv_x, px = await _seed_source(
        session_factory,
        ["invisible nearest neighbor body"],
        tag="XX",
        room_id=room2,
    )
    await _set_embedding(session_factory, px[0], qv)  # distance 0 — global nearest
    await _set_embedding(session_factory, pb[0], [qv[0] - 0.001, qv[1], qv[2], qv[3]])
    await _set_embedding(session_factory, pa[0], [qv[0] - 0.5, qv[1] - 0.5, qv[2], qv[3]])

    pr = _agent_principal(agent1, room1, act1)
    async with session_factory() as session:
        vec_res = await library.library_search(session, pr, query, mode=library.MODE_VECTOR, embedder=emb)
        hyb_res = await library.library_search(session, pr, query, mode=library.MODE_HYBRID, embedder=emb)
    visible = {sv_a, sv_b}
    assert vec_res, "visible vectors must be returned"
    assert all(r["source_version_id"] in visible for r in vec_res), "invisible nearest neighbor leaked"
    assert all(r["mode"] == library.MODE_VECTOR for r in vec_res)
    assert all(r["source_version_id"] in visible for r in hyb_res)
    await _cleanup(session_factory, room1)
    await _cleanup(session_factory, room2)


# --- fallback on embed failure ----------------------------------------------------


async def test_hybrid_embed_failure_degrades_to_fts(session_factory):
    w = await _world(session_factory)
    emb = FakeEmbedder(fail=True)
    pr = _agent_principal(w["agent"], w["room"], w["act"])
    async with session_factory() as session:
        fts = await library.library_search(session, pr, "quark", mode=library.MODE_FTS)
        hyb = await library.library_search(session, pr, "quark", mode=library.MODE_HYBRID, embedder=emb)
        vec = await library.library_search(session, pr, "quark", mode=library.MODE_VECTOR, embedder=emb)
    assert len(emb.calls) == 2, "hybrid + vector each attempted one embed call"
    assert all(r["mode"] == library.MODE_FTS_FALLBACK for r in hyb)
    assert all(r["mode"] == library.MODE_FTS_FALLBACK for r in vec)
    # FTS results intact (identical passage sets).
    assert {r["passage_id"] for r in fts} == {r["passage_id"] for r in hyb}
    assert {r["passage_id"] for r in fts} == {r["passage_id"] for r in vec}
    await _cleanup(session_factory, w["room"])


# --- cache key (ADR-0036 §3) -------------------------------------------------------


def test_cache_key_mode_and_embedder_fingerprint(session_factory):
    pr = _agent_principal("agent-1", "room-1", "act-1")
    k_fts = library.library_cache_key(pr, "quark", 10)
    k_hyb = library.library_cache_key(pr, "quark", 10, mode="hybrid")
    assert k_fts != k_hyb, "fts and hybrid must never share a cache entry"
    k_vec = library.library_cache_key(pr, "quark", 10, mode="vector")
    assert k_hyb != k_vec
    # Default (no mode arg) equals explicit fts — T5.4 keys unchanged.
    assert k_fts == library.library_cache_key(pr, "quark", 10, mode="fts")
    # Embedder fingerprint: any config change is a cache miss.
    k_a = library.library_cache_key(pr, "quark", 10, mode="hybrid", embedder_fp="emb|127.0.0.1:8091|m-1|512")
    k_b = library.library_cache_key(pr, "quark", 10, mode="hybrid", embedder_fp="emb|127.0.0.1:8091|m-2|512")
    k_c = library.library_cache_key(pr, "quark", 10, mode="hybrid", embedder_fp="emb|127.0.0.1:8091|m-1|768")
    assert k_a != k_b and k_a != k_c and k_b != k_c


def test_embedder_fingerprint_from_settings():
    from agora.llm.embedder import embedder_fingerprint, make_embedder
    from agora.settings import AgoraSettings

    disabled = AgoraSettings(_env_file=None)
    assert make_embedder(disabled) is None, "disabled by default (ADR-0036 §1)"
    assert embedder_fingerprint(disabled) == ""
    enabled = AgoraSettings(
        _env_file=None,
        AGORA_EMBED_BASE_URL="http://127.0.0.1:8091/v1",
        AGORA_EMBED_MODEL="local-emb",
        AGORA_EMBED_DIM=512,
    )
    emb = make_embedder(enabled)
    assert emb is not None and emb.dim == 512
    assert embedder_fingerprint(enabled) == "emb|127.0.0.1:8091|local-emb|512"


def test_embed_settings_safety_validation():
    from agora.settings import AgoraSettings, UnsafeSettingsError

    # Non-loopback embed host is rejected (no cloud embeddings, §10.6).
    with pytest.raises(UnsafeSettingsError):
        AgoraSettings(
            _env_file=None,
            AGORA_EMBED_BASE_URL="https://api.openai.com/v1",
            AGORA_EMBED_MODEL="text-embedding-3",
        ).validate_safety()
    # Enabled without a model ID is rejected.
    with pytest.raises(UnsafeSettingsError):
        AgoraSettings(_env_file=None, AGORA_EMBED_BASE_URL="http://127.0.0.1:8091/v1").validate_safety()
    # Loopback + model ID is fine.
    AgoraSettings(
        _env_file=None,
        AGORA_EMBED_BASE_URL="http://127.0.0.1:8091/v1",
        AGORA_EMBED_MODEL="local-emb",
    ).validate_safety()


# --- backfill ----------------------------------------------------------------------


async def test_backfill_embeds_null_rows_and_is_idempotent(session_factory):
    w = await _world(session_factory)
    our_ids = w["pa"] + w["pb"] + w["pc"]
    emb = FakeEmbedder()
    async with session_factory() as session:
        first = await embed_backfill(session, emb, batch_size=64, max_rows=3, passage_ids=our_ids)
        await session.commit()
    assert first.scanned == 3 and first.embedded == 3 and first.failed_batches == 0
    async with session_factory() as session:
        r = await session.execute(text("SELECT embedding FROM passages WHERE id = :id"), {"id": w["pa"][0]})
        vec = json.loads(r.scalar_one())
    assert len(vec) == FakeEmbedder.DIM
    # Idempotent: a re-run embeds none of OUR rows (they are no longer NULL).
    async with session_factory() as session:
        second = await embed_backfill(session, emb, batch_size=64, max_rows=3, passage_ids=our_ids)
        await session.commit()
    async with session_factory() as session:
        r = await session.execute(
            text("SELECT count(*) FROM passages WHERE id = ANY(:ids) AND embedding IS NULL"),
            {"ids": list(our_ids)},
        )
        assert r.scalar_one() == 0
    assert second.failed_batches == 0
    await _cleanup(session_factory, w["room"])


async def test_backfill_failed_batch_leaves_rows_null(session_factory):
    w = await _world(session_factory)

    class FailingFirstBatch(FakeEmbedder):
        async def embed(self, texts):
            self.calls.append(list(texts))
            if any("quark confinement" in t for t in texts):
                return EmbedderResult(outcome="http_error", detail="boom (test)")
            return await super().embed(texts)

    emb = FailingFirstBatch()
    our_ids = w["pa"] + w["pb"] + w["pc"]
    # batch_size=1 → each row is its own batch; A's batch fails, the rest embed.
    async with session_factory() as session:
        res = await embed_backfill(session, emb, batch_size=1, max_rows=3, passage_ids=our_ids)
        await session.commit()
    assert res.failed_batches == 1 and res.embedded == 2
    async with session_factory() as session:
        r = await session.execute(
            text("SELECT embedding IS NULL FROM passages WHERE id = :id"), {"id": w["pa"][0]}
        )
        assert r.scalar_one() is True, "the failed batch's row must stay NULL"
    await _cleanup(session_factory, w["room"])
