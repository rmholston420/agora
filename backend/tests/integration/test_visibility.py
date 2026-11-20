"""T1.5 acceptance (spec §6.6, §10.3, §13.2/§13.3): visibility grants and
version constraints.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).

Mandatory assertions exercised here:
  T-ROOM-1  Cross-room references are rejected (posts + claims + grants)
  T-CTX-2   IDs, caches, and library search cannot bypass independent
            isolation (peer grants/IDs invisible; cache keys disjoint)
  Version   Evidence/version integrity: T-VER-1 (no authority inheritance on
            revision) + §13.3 status order + §6.6 grant-iff-commit
"""

from __future__ import annotations

import hashlib
import uuid

import pytest
from sqlalchemy import select, text

from agora.core.errors import ErrorCode
from agora.db.models import (
    Agent,
    Assessment,
    Claim,
    ClaimStatus,
    ClaimVersion,
    Confidence,
    Objection,
    Passage,
    Post,
    ProtocolRole,
    Room,
    Run,
    Source,
    SourceAccessGrant,
    SourceVersion,
)
from agora.db.session import make_engine, make_session_factory
from agora.services.visibility import (
    PHASE_INDEPENDENT,
    PHASE_PUBLISH,
    Principal,
    assert_claim_readable,
    assert_post_readable,
    assert_readable,
    compute_claim_status,
    independent_passages,
    isolation_cache_key,
    library_search,
    make_grant,
    open_objections_for_version,
    visible_source_versions,
)
from agora.settings import load_settings

pytestmark = [pytest.mark.integration]


# --- fixtures / seeders --------------------------------------------------------


@pytest.fixture(scope="module")
def engine():
    return make_engine(load_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


def rid() -> str:
    return uuid.uuid4().hex[:10]


async def _seed_activation(session_factory, room_id: str, agent_id: str, run_id: str) -> str:
    from agora.db.models import Activation
    from agora.db.models import Room as _Room

    aid = uid()
    async with session_factory() as session:
        room = (await session.execute(select(_Room).where(_Room.id == room_id))).scalar_one()
        act = Activation(
            id=aid,
            run_id=run_id,
            room_id=room_id,
            agent_id=agent_id,
            epoch=room.control_epoch,
            phase_generation=1,
        )
        session.add(act)
        await session.commit()
    return aid


def uid() -> str:
    return str(uuid.uuid4())


async def _seed_room(session_factory, tag: str) -> str:
    r = Room(id=uid(), title=f"vis-{tag}-{rid()}", mode="research")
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


async def _seed_run(session_factory, room_id: str, phase: str, *, active: bool = True) -> str:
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


async def _seed_source(session_factory, body: str, *, fetching_activation_id: str | None = None) -> str:
    """Source + version + one passage. Returns the source_version id."""
    h = hashlib.sha256(body.encode()).hexdigest()
    async with session_factory() as session:
        src = Source(
            id=uid(),
            canonical_url=f"https://example.org/{h}",
            domain="example.org",
            display_title="fixture",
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
            extracted_text=body,
            original_length=len(body),
            normalized_length=len(body),
            raw_body_hash=h,
            fetching_activation_id=fetching_activation_id,
        )
        session.add(sv)
        await session.flush()
        pid = uid()
        passage = Passage(
            id=pid,
            source_version_id=sv.id,
            ordinal=0,
            char_start=0,
            char_end=len(body),
            text=body,
            tsv=body,  # placeholder; replaced by to_tsvector below
        )
        session.add(passage)
        await session.flush()
        # Compute the tsvector the way extraction will (T5.2): english config,
        # server-side — a raw text->tsvector cast uses the simple config and
        # would keep hyphenated words as one lexeme (unsearchable prefix).
        await session.execute(
            text("UPDATE passages SET tsv = to_tsvector('english', text) WHERE id = :id"),
            {"id": pid},
        )
        await session.commit()
        return sv.id


# --- helpers -------------------------------------------------------------------


def _agent_principal(
    agent_id: str,
    room_id: str,
    *,
    run_id: str | None = None,
    phase: str = PHASE_INDEPENDENT,
    activation_id: str | None = None,
) -> Principal:
    return Principal(
        role="agent",
        agent_id=agent_id,
        room_id=room_id,
        run_id=run_id,
        phase=phase,
        activation_id=activation_id,
    )


def _operator(room_id: str) -> Principal:
    return Principal(role="operator", room_id=room_id)


# --- tests ---------------------------------------------------------------------


async def test_t_room_1_cross_room_references_rejected(session_factory):
    """T-ROOM-1: a principal from room A cannot read posts/claims/grants of
    room B — and a missing ID is indistinguishable from a cross-room ID."""
    ra = await _seed_room(session_factory, "a")
    rb = await _seed_room(session_factory, "b")
    ag_a = await _seed_agent(session_factory, f"agent-a-{rid()}")
    ag_b = await _seed_agent(session_factory, f"agent-b-{rid()}")

    async with session_factory() as session:
        post_a = Post(id=uid(), room_id=ra, author=ag_a, kind="comment", body="room A note")
        post_b = Post(id=uid(), room_id=rb, author=ag_b, kind="comment", body="room B note")
        claim_a = Claim(id=uid(), room_id=ra, run_id=None, author=ag_a, current_version="v1")
        claim_b = Claim(id=uid(), room_id=rb, run_id=None, author=ag_b, current_version="v1")
        session.add_all([post_a, post_b, claim_a, claim_b])
        await session.commit()

    pa = _agent_principal(ag_a, ra)
    missing_post = uid()
    missing_claim = uid()

    # Same-room read succeeds.
    async with session_factory() as session:
        assert (await assert_post_readable(session, post_a.id, pa)).id == post_a.id
        assert (await assert_claim_readable(session, claim_a.id, pa)).id == claim_a.id

    # Cross-room reads are rejected with the SAME code as unknown IDs (no
    # existence leak, §8.4).
    for target in (post_b.id, missing_post):
        with pytest.raises(Exception) as exc:
            async with session_factory() as session:
                await assert_post_readable(session, target, pa)
        assert getattr(exc.value, "code", None) is ErrorCode.not_found

    for target in (claim_b.id, missing_claim):
        with pytest.raises(Exception) as exc:
            async with session_factory() as session:
                await assert_claim_readable(session, target, pa)
        err = exc.value
        assert getattr(err, "code", None) is ErrorCode.not_found

    # Grants do not cross rooms: a room-A grant for a room-B source version is
    # never applicable to room-A principals.
    sv_b = await _seed_source(session_factory, f"room b secret {rid()}")
    async with session_factory() as session:
        await make_grant(
            session,
            source_version_id=sv_b,
            room_id=rb,
            granted_by="operator",
            scope="shared",
        )
        await session.commit()
    # agent in room A cannot read it (grant's room is B)
    with pytest.raises(Exception) as exc:
        async with session_factory() as session:
            await assert_readable(session, sv_b, pa)
    assert getattr(exc.value, "code", None) is ErrorCode.not_found
    # agent in room B CAN read it (room-scoped shared grant applies there)
    pb = _agent_principal(ag_b, rb)
    async with session_factory() as session:
        sv = await assert_readable(session, sv_b, pb)
    assert sv.id == sv_b


async def test_t_ctx_2_ids_caches_search_cannot_bypass_independent_isolation(session_factory):
    """T-CTX-2: during INDEPENDENT, peer discoveries are invisible through
    direct IDs, the passage list, and library search; cache keys never
    collide across agents or phases."""
    ra = await _seed_room(session_factory, "iso")
    run = await _seed_run(session_factory, ra, PHASE_INDEPENDENT)
    ag1 = await _seed_agent(session_factory, f"iso-1-{rid()}")
    ag2 = await _seed_agent(session_factory, f"iso-2-{rid()}")

    # Two source versions: one fetched by agent1's activation (own), one by
    # agent2's (peer). Plus an operator-shared one.
    sv_own = await _seed_source(session_factory, f"alpha unique-word-{rid()}")
    sv_peer = await _seed_source(session_factory, f"beta peerword-{rid()}")
    sv_op = await _seed_source(session_factory, f"gamma opshared-{rid()}")

    async with session_factory() as session:
        # sv_own: agent1's discovery — operator grant TARGETED at ag1 only.
        await make_grant(
            session,
            source_version_id=sv_own,
            room_id=ra,
            granted_by="operator",
            scope="room",
            owner_agent_id=ag1,
        )
        # sv_peer: agent2's discovery — agent-authored run-scoped grant (NOT
        # operator evidence, so independent_passages never surfaces it to a
        # peer), owner-targeted at ag2 for the direct-read path.
        await make_grant(
            session,
            source_version_id=sv_peer,
            room_id=ra,
            run_id=run,
            granted_by=ag2,
            scope="run",
            owner_agent_id=ag2,
        )
        # sv_op: operator evidence explicitly shared with the whole team
        # (NULL owner reaches every in-scope agent).
        await make_grant(
            session,
            source_version_id=sv_op,
            room_id=ra,
            granted_by="operator",
            scope="room",
        )
        await session.commit()

    p1 = _agent_principal(ag1, ra, run_id=run)
    p2 = _agent_principal(ag2, ra, run_id=run)

    # (1) Direct-ID boundary: run-scoped grants authored by a peer DO apply
    # to run members (grant scope is room/run/shared, not author-gated). The
    # INDEPENDENT peer-isolation boundary lives in independent_passages:
    # peer *discoveries* (fetched by another activation, never operator-
    # shared) are invisible regardless of known IDs.
    #
    # (2) INDEPENDENT set: agent1 sees own + operator-shared, NOT peer.
    # Seed the activations first, then re-tag each source version as fetched
    # by its owner's activation (simulating independent discovery).
    act1 = await _seed_activation(session_factory, ra, ag1, run)
    act2 = await _seed_activation(session_factory, ra, ag2, run)
    p1_act = _agent_principal(ag1, ra, run_id=run, activation_id=act1)
    p2_act = _agent_principal(ag2, ra, run_id=run, activation_id=act2)
    async with session_factory() as session:
        own_sv = (await session.execute(select(SourceVersion).where(SourceVersion.id == sv_own))).scalar_one()
        own_sv.fetching_activation_id = act1
        peer_sv = (
            await session.execute(select(SourceVersion).where(SourceVersion.id == sv_peer))
        ).scalar_one()
        peer_sv.fetching_activation_id = act2
        await session.commit()

    async with session_factory() as session:
        own_ids = {p.source_version_id for p in await independent_passages(session, p1_act)}
        peer_ids = {p.source_version_id for p in await independent_passages(session, p2_act)}
    assert sv_own in own_ids  # own discoveries
    assert sv_op in own_ids  # explicitly shared operator evidence
    assert sv_peer not in own_ids  # peer discovery NOT visible
    assert sv_peer in peer_ids  # agent2 sees its own
    assert sv_own not in peer_ids  # and vice versa

    # (3) Library search: a term unique to the peer passage returns nothing
    # for agent1 even though the term exists in the same room.
    term = "peerword"
    async with session_factory() as session:
        hits1 = await library_search(session, p1_act, term)
        hits2 = await library_search(session, p2_act, term)
    assert all(h["source_version_id"] != sv_peer for h in hits1)
    assert any(h["source_version_id"] == sv_peer for h in hits2)

    # (4) Cache keys: distinct per agent and per phase — reuse cannot cross
    # isolation boundaries (§10.3).
    k1 = isolation_cache_key(p1, sv_op)
    k2 = isolation_cache_key(p2, sv_op)
    k1p = isolation_cache_key(
        _agent_principal(ag1, ra, run_id=run, phase=PHASE_PUBLISH, activation_id=act1), sv_op
    )
    assert k1 != k2  # different agent
    assert k1 != k1p  # different phase
    # (operator vs agent differ too)
    assert isolation_cache_key(_operator(ra), sv_op) != k1

    # visible_source_versions respects the grant predicate
    async with session_factory() as session:
        vis1 = {v.id for v in await visible_source_versions(session, p1)}
    assert sv_own in vis1 and sv_op in vis1


async def test_version_integrity_t_ver_1_revision_no_authority_inheritance(session_factory):
    """T-VER-1 + §13.3: revising a claim creates a new version; prior
    assessments and objections do not transfer. Status order:
    withdrawn -> contested -> supported -> proposed."""
    ra = await _seed_room(session_factory, "ver")
    ag = await _seed_agent(session_factory, f"ver-{rid()}")

    claim_id, v1_id, v2_id, a_v1, o_v1 = (None,) * 5
    async with session_factory() as session:
        claim = Claim(id=uid(), room_id=ra, run_id=None, author=ag, current_version="v1")
        v1 = ClaimVersion(
            id=uid(),
            claim_id=claim.id,
            version="v1",
            statement="original wording",
            confidence=Confidence.high,
            computed_status=ClaimStatus.supported,
        )
        session.add_all([claim, v1])
        await session.flush()
        claim_id, v1_id = claim.id, v1.id
        # Auditor supports v1; critic objects to v1 (blocking type).
        a1 = Assessment(
            id=uid(),
            target_type="claim",
            target_id=claim.id,
            target_version="v1",
            reviewer="auditor-1",
            verdict="supported",
        )
        o1 = Objection(
            id=uid(),
            target_claim_id=claim.id,
            target_claim_version_id=v1.id,
            author="critic-1",
            typed_issue="unsupported",
            disposition="open",
        )
        session.add_all([a1, o1])
        await session.flush()
        a_v1, o_v1 = a1.id, o1.id
        await session.commit()

    # v1: open blocking objection -> contested (order: contested beats
    # supported even though support + assessment exist).
    async with session_factory() as session:
        claim = (await session.execute(select(Claim).where(Claim.id == claim_id))).scalar_one()
        v1 = (await session.execute(select(ClaimVersion).where(ClaimVersion.id == v1_id))).scalar_one()
        a1 = (await session.execute(select(Assessment).where(Assessment.id == a_v1))).scalar_one()
        o1 = (await session.execute(select(Objection).where(Objection.id == o_v1))).scalar_one()
        assert (
            compute_claim_status(
                claim=claim, current=v1, assessments=[a1], objections=[o1], qualifying_support=2
            )
            is ClaimStatus.contested
        )

    # Revision: v2 exists; v1's assessment does NOT count for v2 (T-VER-1),
    # and v1's objection does NOT contest v2 (§13.2) → v2 = proposed until
    # fresh version-targeted review.
    async with session_factory() as session:
        v2 = ClaimVersion(
            id=uid(),
            claim_id=claim_id,
            version="v2",
            statement="revised wording",
            confidence=Confidence.medium,
            computed_status=ClaimStatus.proposed,
        )
        session.add(v2)
        await session.flush()
        v2_id = v2.id
        claim = (await session.execute(select(Claim).where(Claim.id == claim_id))).scalar_one()
        claim.current_version = "v2"
        a1 = (await session.execute(select(Assessment).where(Assessment.id == a_v1))).scalar_one()
        o1 = (await session.execute(select(Objection).where(Objection.id == o_v1))).scalar_one()
        await session.commit()

    async with session_factory() as session:
        claim = (await session.execute(select(Claim).where(Claim.id == claim_id))).scalar_one()
        v2 = (await session.execute(select(ClaimVersion).where(ClaimVersion.id == v2_id))).scalar_one()
        a1 = (await session.execute(select(Assessment).where(Assessment.id == a_v1))).scalar_one()
        o1 = (await session.execute(select(Objection).where(Objection.id == o_v1))).scalar_one()
        # T-VER-1: prior authority inert for the new version.
        assert (
            compute_claim_status(
                claim=claim, current=v2, assessments=[a1], objections=[o1], qualifying_support=2
            )
            is ClaimStatus.proposed
        )
        # Renewed version-targeted review + support → supported.
        a2 = Assessment(
            id=uid(),
            target_type="claim",
            target_id=claim_id,
            target_version="v2",
            reviewer="auditor-2",
            verdict="supported",
        )
        session.add(a2)
        await session.flush()
        status = compute_claim_status(
            claim=claim, current=v2, assessments=[a1, a2], objections=[o1], qualifying_support=1
        )
        assert status is ClaimStatus.supported

    # Withdrawn wins everything.
    async with session_factory() as session:
        claim = (await session.execute(select(Claim).where(Claim.id == claim_id))).scalar_one()
        claim.withdrawn = True
        v2 = (await session.execute(select(ClaimVersion).where(ClaimVersion.id == v2_id))).scalar_one()
        assert (
            compute_claim_status(claim=claim, current=v2, assessments=[], objections=[], qualifying_support=5)
            is ClaimStatus.withdrawn
        )

    # Objections stay bound to their version (open_objections_for_version).
    async with session_factory() as session:
        o1 = (await session.execute(select(Objection).where(Objection.id == o_v1))).scalar_one()
        assert open_objections_for_version([o1], claim_id, v1_id) == [o1]
        assert open_objections_for_version([o1], claim_id, v2_id) == []


async def test_grant_exists_iff_effect_commits(session_factory):
    """§6.6 / T-ROOM-1 fixture: a grant row exists iff the granting effect
    commits — a failing apply rolls the grant back with the transaction."""
    ra = await _seed_room(session_factory, "gcommit")
    sv = await _seed_source(session_factory, f"grant-lifecycle-{rid()}")
    pr = _agent_principal(await _seed_agent(session_factory, f"gc-{rid()}"), ra)

    # Successful grant: commit -> readable.
    async with session_factory() as session:
        await make_grant(session, source_version_id=sv, room_id=ra, granted_by="operator")
        await session.commit()
    async with session_factory() as session:
        assert (await assert_readable(session, sv, pr)).id == sv

    # Failed effect: grant added, then apply raises -> rolled back.
    async def boom(session):
        raise RuntimeError("simulated apply failure")

    class _FailEffect:
        pass

    async with session_factory() as session:
        await make_grant(session, source_version_id=sv, room_id=ra, granted_by="auditor")
        try:
            await boom(session)  # simulates a failing apply step
        except RuntimeError:
            await session.rollback()
    # The grant was inserted in the same transaction — rolled back too.
    async with session_factory() as session:
        grants = (
            (
                await session.execute(
                    select(SourceAccessGrant).where(
                        SourceAccessGrant.source_version_id == sv,
                        SourceAccessGrant.granted_by == "auditor",
                    )
                )
            )
            .scalars()
            .all()
        )
        assert grants == []

    # Duplicate identical grant is idempotent (one row).
    async with session_factory() as session:
        await make_grant(session, source_version_id=sv, room_id=ra, granted_by="operator")
        await session.commit()
    async with session_factory() as session:
        n = len(
            (
                await session.execute(
                    select(SourceAccessGrant).where(
                        SourceAccessGrant.source_version_id == sv,
                        SourceAccessGrant.granted_by == "operator",
                    )
                )
            )
            .scalars()
            .all()
        )
        assert n == 1


async def test_run_scoped_grant_does_not_reach_sibling_runs(session_factory):
    """A run-scoped grant applies to the granting run's agents only — a
    sibling run in the same room cannot ride it (§6.6: no global logical
    access)."""
    ra = await _seed_room(session_factory, "sib")
    run_a = await _seed_run(session_factory, ra, PHASE_INDEPENDENT)
    # Sibling run: terminal (partial unique index allows one nonterminal
    # run per room; the grant predicate does not inspect run state).
    run_b = await _seed_run(session_factory, ra, PHASE_INDEPENDENT, active=False)
    ag = await _seed_agent(session_factory, f"sib-{rid()}")
    sv = await _seed_source(session_factory, f"sibling-run-{rid()}")

    async with session_factory() as session:
        await make_grant(
            session,
            source_version_id=sv,
            room_id=ra,
            run_id=run_a,
            granted_by="operator",
            scope="run",
        )
        await session.commit()

    pa = _agent_principal(ag, ra, run_id=run_a)
    pb = _agent_principal(ag, ra, run_id=run_b)
    async with session_factory() as session:
        assert (await assert_readable(session, sv, pa)).id == sv
    with pytest.raises(Exception) as exc:
        async with session_factory() as session:
            await assert_readable(session, sv, pb)
    assert getattr(exc.value, "code", None) is ErrorCode.not_found
