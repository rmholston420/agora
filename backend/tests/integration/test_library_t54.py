"""T5.4 / §12.5 — library tools integration: access-filtered FTS + reads.

Live tests (no mocks) against the real schema:
* §12.5 visibility filter BEFORE ranking — a term unique to a peer's
  invisible passage yields ZERO results (not a shadowed/lower-ranked row),
  while the same term in a granted (operator-shared) passage is returned.
* `ts_rank_cd` ordering + deterministic tie-break (identical score → id).
* `read_passages`: per-ID access recheck, unified not_found (no existence
  leak between denied and unknown), caller order, de-dup, 1–10 bound.
* §10.3 cache-key isolation: one dimension change → different key.
"""

from __future__ import annotations

import hashlib
import uuid

import pytest
from sqlalchemy import select, text

from agora.core.errors import DomainError, ErrorCode
from agora.db.models import Activation, Agent, Passage, ProtocolRole, Room, Run, Source, SourceVersion
from agora.services import library, visibility
from agora.services.visibility import Principal, make_grant

PHASE_INDEPENDENT = visibility.PHASE_INDEPENDENT


def rid() -> str:
    return uuid.uuid4().hex[:10]


def uid() -> str:
    return str(uuid.uuid4())


@pytest.fixture(scope="module")
def engine():
    from agora.db.session import make_engine
    from agora.settings import load_settings

    return make_engine(load_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    from agora.db.session import make_session_factory

    return make_session_factory(engine)


async def _seed_room(session_factory, tag: str) -> str:
    r = Room(id=uid(), title=f"lib-{tag}-{rid()}", mode="research")
    async with session_factory() as session:
        session.add(r)
        await session.commit()
    return r.id


async def _seed_agent(session_factory, handle: str) -> str:
    a = Agent(
        id=uid(),
        handle=handle,
        display_name=handle,
        default_role=ProtocolRole.investigator,
    )
    async with session_factory() as session:
        session.add(a)
        await session.commit()
    return a.id


async def _seed_run(session_factory, room_id: str, phase: str = "independent", *, active: bool = True) -> str:
    r = Run(
        id=uid(),
        room_id=room_id,
        state=("active" if active else "completed"),
        phase=phase,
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
    bodies: str | list[str],
    *,
    fetching_activation_id: str | None = None,
    tag: str = "",
) -> tuple[str, list[str]]:
    """Source + version + passages (body may be a list of texts). Returns
    (source_version_id, passage_ids)."""
    bodies = [bodies] if isinstance(bodies, str) else list(bodies)
    h = hashlib.sha256(f"{rid()}-{tag}-{bodies}".encode()).hexdigest()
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
            id=uid(),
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
        pids: list[str] = []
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
        await session.commit()
        return sv.id, pids


def _agent(
    agent_id: str,
    room_id: str,
    *,
    run_id: str | None = None,
    activation_id: str | None = None,
) -> Principal:
    return Principal(
        role="agent",
        agent_id=agent_id,
        room_id=room_id,
        run_id=run_id,
        phase=PHASE_INDEPENDENT,
        activation_id=activation_id,
    )


def _operator(room_id: str) -> Principal:
    return Principal(role="operator", room_id=room_id)


async def _seed_world(session_factory) -> dict[str, str | list[str]]:
    """One room, agents A/B with own discoveries, an operator-shared
    source containing all the unique terms, plus a duplicate-score pair."""
    room = await _seed_room(session_factory, "w")
    a, b = await _seed_agent(session_factory, f"a-{rid()}"), await _seed_agent(session_factory, f"b-{rid()}")
    ra, rb = (
        await _seed_run(session_factory, room),
        await _seed_run(session_factory, room, active=False),
    )
    act_a = await _seed_activation(session_factory, room, a, ra)
    act_b = await _seed_activation(session_factory, room, b, rb)

    # A's own discovery: "zephyr" appears 3× (high ts_rank_cd density) — plus
    # the self-grant production issues via record_fetch_result (T5.2).
    sv_a, pa = await _seed_source(
        session_factory,
        "the zephyr zephyr zephyr dominates the western quadrant",
        fetching_activation_id=act_a,
        tag="a",
    )
    # B's own discovery: contains "quark" (invisible to A) and one "zephyr".
    sv_b, pb = await _seed_source(
        session_factory,
        "quark confinement in the lattice meets zephyr at the rim",
        fetching_activation_id=act_b,
        tag="b",
    )
    async with session_factory() as session:
        await make_grant(
            session,
            source_version_id=sv_a,
            room_id=room,
            granted_by="activation",
            owner_agent_id=a,
        )
        await make_grant(
            session,
            source_version_id=sv_b,
            room_id=room,
            granted_by="activation",
            owner_agent_id=b,
        )
        await session.commit()
    # Operator-shared: contains both unique terms (lower rank for either).
    sv_s, ps = await _seed_source(
        session_factory,
        [
            "zephyr and quark appear in the shared corpus",
            "identical score body",
            "identical score body",
        ],
        tag="shared",
    )
    async with session_factory() as session:
        await make_grant(session, source_version_id=sv_s, room_id=room, granted_by="operator")
        await session.commit()
    return {
        "room": room,
        "a": a,
        "b": b,
        "ra": ra,
        "rb": rb,
        "act_a": act_a,
        "act_b": act_b,
        "sv_a": sv_a,
        "sv_b": sv_b,
        "sv_s": sv_s,
        "pa": pa,
        "pb": pb,
        "ps": ps,
    }


# --- §12.5 visibility BEFORE ranking -------------------------------------------


async def test_search_invisible_unique_term_returns_zero(session_factory):
    w = await _seed_world(session_factory)
    a, room = w["a"], w["room"]
    pr = _agent(a, room, run_id=w["ra"], activation_id=w["act_a"])
    async with session_factory() as session:
        res = await library.library_search(session, pr, "quark")
    # B's discovery is the ONLY "quark" passage A cannot see…
    assert all(r["source_version_id"] != w["sv_b"] for r in res)
    # …and the operator-shared copy IS granted → exactly the shared hit.
    assert len(res) == 1
    assert res[0]["source_version_id"] == w["sv_s"]
    assert res[0]["passage_id"] == w["ps"][0]


async def test_search_ranked_and_deterministic_tie(session_factory):
    w = await _seed_world(session_factory)
    a, room = w["a"], w["room"]
    pr = _agent(a, room, run_id=w["ra"], activation_id=w["act_a"])
    async with session_factory() as session:
        res = await library.library_search(session, pr, "zephyr")
    # Own discovery ranks above the shared (single-lexeme short passage wins
    # ts_rank_cd) — proof ranking orders, not insertion order.
    assert [r["passage_id"] for r in res] == [w["pa"][0], w["ps"][0]]
    assert res[0]["rank"] >= res[1]["rank"] > 0.0

    # Identical texts → identical rank → deterministic id tie-break.
    async with session_factory() as session:
        t1 = [r["passage_id"] for r in await library.library_search(session, pr, "identical score body")]
        t2 = [r["passage_id"] for r in await library.library_search(session, pr, "identical score body")]
    assert t1 == t2
    assert t1 == sorted(t1)
    assert set(t1) == set(w["ps"][1:])


async def test_search_query_bounds(session_factory):
    w = await _seed_world(session_factory)
    a, room = w["a"], w["room"]
    pr = _agent(a, room, run_id=w["ra"], activation_id=w["act_a"])
    async with session_factory() as session:
        assert await library.library_search(session, pr, "   ") == []
        assert await library.library_search(session, pr, "x" * (library.MAX_LIBRARY_QUERY_CHARS + 1)) == []
        # limit clamp: 0 → 1, 999 → 20 (only 2 visible hits exist).
        one = await library.library_search(session, pr, "zephyr", limit=0)
        assert len(one) == 1
        many = await library.library_search(session, pr, "zephyr", limit=999)
        assert len(many) == 2


async def test_operator_sees_everything_agent_does_not(session_factory):
    w = await _seed_world(session_factory)
    room = w["room"]
    async with session_factory() as session:
        op = await library.library_search(session, _operator(room), "quark")
    assert {r["source_version_id"] for r in op} == {w["sv_b"], w["sv_s"]}


# --- §12.1 / §6.6 read_passages --------------------------------------------------


async def test_read_passages_order_and_meta(session_factory):
    w = await _seed_world(session_factory)
    a, room = w["a"], w["room"]
    pr = _agent(a, room, run_id=w["ra"], activation_id=w["act_a"])
    ids = [w["pa"][0], w["ps"][0], w["pa"][0]]  # dup + reverse-ish order
    async with session_factory() as session:
        out = await library.read_passages(session, pr, ids)
    # De-duped, caller order of FIRST occurrence.
    assert [r["passage_id"] for r in out] == [w["pa"][0], w["ps"][0]]
    first = out[0]
    assert first["text"] == "the zephyr zephyr zephyr dominates the western quadrant"
    assert first["canonical_url"].startswith("https://example.org/")
    assert first["source_id"] and first["source_version_id"] == w["sv_a"]
    assert first["ordinal"] == 0 and first["char_start"] == 0
    assert first["char_end"] == len(first["text"])


async def test_read_passages_denied_id_indistinguishable_from_unknown(session_factory):
    w = await _seed_world(session_factory)
    a, room = w["a"], w["room"]
    pr = _agent(a, room, run_id=w["ra"], activation_id=w["act_a"])
    denied = DomainError
    for bad_id in (w["pb"][0], "00000000-0000-0000-0000-00000000dead"):
        with pytest.raises(denied) as ei:
            async with session_factory() as session:
                await library.read_passages(session, pr, [w["pa"][0], bad_id])
        assert ei.value.code is ErrorCode.not_found
        # No partial disclosure: nothing was returned before the raise.
    # Operator reads the same peer passage fine.
    async with session_factory() as session:
        out = await library.read_passages(session, _operator(room), [w["pb"][0]])
    assert out[0]["passage_id"] == w["pb"][0]


async def test_read_passages_bounds(session_factory):
    w = await _seed_world(session_factory)
    a, room = w["a"], w["room"]
    pr = _agent(a, room, run_id=w["ra"], activation_id=w["act_a"])
    with pytest.raises(DomainError) as e1:
        async with session_factory() as session:
            await library.read_passages(session, pr, [])
    assert e1.value.code is ErrorCode.validation_error
    with pytest.raises(DomainError) as e2:
        async with session_factory() as session:
            await library.read_passages(session, pr, [w["pa"][0]] * 11)
    assert e2.value.code is ErrorCode.validation_error
    # 10 unique readable ids is legal (shared source has the duplicates).
    ids = [w["ps"][0]] * 10  # de-dupes to 1 → in range
    async with session_factory() as session:
        assert len(await library.read_passages(session, pr, ids)) == 1


# --- §10.3 / §12.5 cache key isolation --------------------------------------------


def test_cache_key_carries_isolation_generation(session_factory):
    room = "room-1"
    base = _agent("agent-1", room, run_id="run-1", activation_id="act-1")
    k = library.library_cache_key(base, "quantum lattice", 10)
    assert k.startswith("lib|") and len(k) > 40

    def vary(**kw) -> str:
        p = Principal(
            role="agent",
            agent_id=kw.get("agent_id", "agent-1"),
            room_id=room,
            run_id=kw.get("run_id", "run-1"),
            phase=kw.get("phase", "independent"),
            activation_id=kw.get("activation_id", "act-1"),
        )
        return library.library_cache_key(p, "quantum lattice", 10)

    # Every isolation dimension flips the key.
    assert vary(agent_id="agent-2") != k
    assert vary(run_id="run-2") != k
    assert vary(phase="cross_examination") != k
    assert vary(activation_id="act-2") != k
    # Query normalization: case/whitespace-stable; distinct query differs.
    assert library.library_cache_key(base, "  QUANTUM LATTICE  ", 10) == k
    assert library.library_cache_key(base, "quantum fermion", 10) != k
    # Limit clamp: 0 and 1 share the clamped key; 999 and 20 share theirs;
    # a different effective limit differs from k.
    k0 = library.library_cache_key(base, "quantum lattice", 0)
    k1 = library.library_cache_key(base, "quantum lattice", 1)
    k20 = library.library_cache_key(base, "quantum lattice", 20)
    k999 = library.library_cache_key(base, "quantum lattice", 999)
    assert k0 == k1
    assert k999 == k20
    assert k20 != k
    # Operators never share with agents.
    assert library.library_cache_key(_operator(room), "quantum lattice", 10) != k
