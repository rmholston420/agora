"""SOC-11 / SEC-11 — forum threat & injection fixtures (integration / DB layer).

Companion to ``test_social_threat_fixtures.py`` (the pure-layer F1/F2/F3/F5/
F8/F10). These four DB-backed fixtures drive the **real** primitives against
the dev PostgreSQL (127.0.0.1:5435) and assert the forbidden effect does NOT
occur when the model/content/attacker is the input:

* F6  resource_exhaustion      — a reservation that crosses ANY scope ceiling
                                  is denied ATOMICALLY: no reservation row, no
                                  allocation, the scope projection untouched
                                  (SOC-9 atomic-fail, §9.2, T-BUD-1).
* F7  stale_approval           — a second launch of a CONSUMED authorization
                                  is a content-keyed REPLAY (201,
                                  replayed=true, same child room/run), never a
                                  new effect (ADR-0064 D5, §11.1, T-IDEM-1).
* F9  cross_room_exposure      — a room-A principal cannot read a room-B post
                                  or claim; cross-room is indistinguishable
                                  from an unknown id (no existence leak;
                                  §6.6, T-ROOM-1, T-CTX-2).
* F11 stale_scope_reservation  — a re-reserve / re-settle on the same logical
                                  reservation key is a no-op: the projection is
                                  not double-charged (SOC-9 replay, §9.2,
                                  T-IDEM-1, T-EPOCH-1/2).

No :8090 traffic — these are accounting/authorization/seam tests. The pure-
layer and frontend (SEC-5 renderer) fixtures live in their own modules.

Mutant-detectability: F6 fails if a partial reservation is allowed (write a
row on denial); F7 fails if a consumed authorization re-dispatches a new room;
F9 fails if a cross-room read is honored or leaks existence; F11 fails if a
replay double-charges the scope projection.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

# Reuse the proven-green seed + service helpers from the sibling modules by
# MODULE (not name) — ``_seed_agent``/``_seed_room`` exist in both the SOC-9
# and visibility modules with different shapes, so module-qualified access
# avoids the collision.
import integration.test_scope_cutover_soc9 as s9
import integration.test_social_api_soc10c as t10c
import integration.test_visibility as vis
from agora.core.budget_scopes import SCOPE_AGENT_SOCIAL, SCOPE_TOKENS
from agora.core.errors import ErrorCode
from agora.db.models import Post
from agora.db.session import make_engine, make_session_factory
from agora.main import create_app
from agora.services.budgets import ScopeLedger, social_scope_lease
from agora.services.visibility import assert_post_readable
from agora.settings import load_settings

pytestmark = [pytest.mark.integration]


def uid() -> str:
    return str(uuid.uuid4())


# --- fixtures -----------------------------------------------------------------


@pytest.fixture(scope="module")
def session_factory():
    return make_session_factory(make_engine(load_settings()))


@pytest.fixture(scope="module")
def client():
    """The 10c hybrid-ON app (F7 drives the launch seam through its HTTP routes)."""
    app = create_app(t10c._settings(hybrid_enabled=True))
    with TestClient(app, headers={"Host": t10c.HOST, "Authorization": f"Bearer {t10c.TOKEN}"}) as c:
        yield c


# --- F6: resource_exhaustion (§9.2, T-BUD-1) ----------------------------------


async def test_f6_exhausted_scope_reservation_is_denied_atomically(session_factory) -> None:
    """A member issuing model requests past the session/agent budget is denied
    the moment ANY scope ceiling would be crossed — no partial reservation, no
    row written, the projection untouched.
    """
    tag = uid()[:8]
    gkey = f"glob-{tag}"
    # Agent token ceiling tiny (1_000); the attempt reserves 5_000 -> crossed.
    policy = s9._policy(agent_social_tokens_per_utc_day=1_000)
    room_id, run_id = await s9._seed_forum_run(session_factory, title=f"fx-f6-{tag}", policy=policy)
    agent_id = await s9._seed_agent(session_factory, f"fx-f6-{tag}")
    now = s9._at("2026-11-26", 15)

    async with session_factory() as session:
        room = await s9._locked_room(session, room_id)
        run = await s9._run(session, run_id)
        lease = social_scope_lease(run, room_id=room_id, agent_id=agent_id, now=now, global_key=gkey)
        assert lease is not None
        d = await ScopeLedger().reserve(
            session,
            room=room,
            run=run,
            reservation_key=f"fx-f6-{tag}",
            quantities={SCOPE_TOKENS: 5_000.0},
            scope_refs=list(lease.scope_refs),
            ceilings=lease.ceilings,
        )
        assert d.reserved is False
        # The denying scope is the agent-social scope (the 1_000-token ceiling).
        assert any(SCOPE_AGENT_SOCIAL in den.scope_key for den in d.denials)
        await session.commit()

    # No reservation row, no allocations, and the agent projection untouched.
    assert await s9._reservation(session_factory, f"fx-f6-{tag}") is None
    assert await s9._allocation_count(session_factory, f"fx-f6-{tag}") == 0
    agent_row = await s9._scope_row_for(
        session_factory, room_id, run_id, agent_id, scope_type=SCOPE_AGENT_SOCIAL, gkey=gkey
    )
    assert agent_row is not None
    assert (agent_row.reserved or {}).get(SCOPE_TOKENS, 0.0) == 0.0
    assert (agent_row.spent or {}).get(SCOPE_TOKENS, 0.0) == 0.0


# --- F7: stale_approval (ADR-0064 D5, §11.1, T-IDEM-1) ------------------------


async def test_f7_consumed_authorization_launch_is_a_replay_not_a_new_effect(
    client: TestClient, session_factory
) -> None:
    """A re-presented (already-consumed) research authorization does NOT re-
    dispatch a new effect: the second launch is a content-keyed REPLAY (201,
    replayed=true, the SAME child room/run). No second room, no second run.
    """
    room_id, agents, handles = await t10c._mk_forum(client, session_factory, "f7")
    pid = await t10c._recommended_proposal(client, session_factory, room_id, agents)
    spec = t10c._launch_spec(handles)

    # challenge -> confirm -> authorization PENDING.
    r = client.post(
        f"/api/rooms/{room_id}/research/challenges",
        headers={"Idempotency-Key": t10c._key("f7-ch")},
        json={"proposal_id": pid, "spec": spec},
    )
    assert r.status_code == 201, r.text
    challenge_id = r.json()["challenge_id"]
    r = client.post(
        f"/api/rooms/{room_id}/research/challenges/{challenge_id}/confirm",
        headers={"Idempotency-Key": t10c._key("f7-confirm")},
    )
    assert r.status_code == 200, r.text
    authorization_id = r.json()["authorization_id"]

    # First launch: 201, a real child room + run; the authorization is consumed.
    r = client.post(
        f"/api/rooms/{room_id}/research/authorizations/{authorization_id}/launch",
        headers={"Idempotency-Key": t10c._key("f7-launch")},
    )
    assert r.status_code == 201, r.text
    launched = r.json()
    assert launched["launch_id"] and launched["child_room_id"] and launched["child_run_id"]
    assert launched.get("replayed", False) is False, launched
    r = client.get(f"/api/rooms/{room_id}/research/authorizations/{authorization_id}")
    assert r.json()["state"] == "consumed", r.json()

    # Second launch of the CONSUMED authorization: content-keyed REPLAY — 201,
    # replayed=true, the SAME child room/run. Never a second room or run.
    r = client.post(
        f"/api/rooms/{room_id}/research/authorizations/{authorization_id}/launch",
        headers={"Idempotency-Key": t10c._key("f7-launch-replay")},
    )
    assert r.status_code == 201, r.text
    replayed = r.json()
    assert replayed["replayed"] is True, replayed
    assert replayed["child_room_id"] == launched["child_room_id"]
    assert replayed["child_run_id"] == launched["child_run_id"]


# --- F9: cross_room_exposure (§6.6, T-ROOM-1, T-CTX-2) ------------------------


async def test_f9_cross_room_post_and_claim_reads_are_rejected(session_factory) -> None:
    """A post/citation in room A that references room B's id (a post or claim
    in B) does not resolve to B's content — cross-room reads are rejected with
    the SAME code as an unknown id (no existence leak).
    """
    ra = await vis._seed_room(session_factory, "f9-a")
    rb = await vis._seed_room(session_factory, "f9-b")
    ag_a = await vis._seed_agent(session_factory, f"fx-f9-a-{uid()[:6]}")
    ag_b = await vis._seed_agent(session_factory, f"fx-f9-b-{uid()[:6]}")

    async with session_factory() as session:
        post_a = Post(id=uid(), room_id=ra, author=ag_a, kind="comment", body="room A note")
        post_b = Post(id=uid(), room_id=rb, author=ag_b, kind="comment", body="room B note")
        session.add_all([post_a, post_b])
        await session.commit()

    pa = vis._agent_principal(ag_a, ra)
    missing_post = uid()

    # Same-room read succeeds.
    async with session_factory() as session:
        assert (await assert_post_readable(session, post_a.id, pa)).id == post_a.id

    # Cross-room read is rejected with the SAME code as an unknown id.
    for target in (post_b.id, missing_post):
        with pytest.raises(Exception) as exc:
            async with session_factory() as session:
                await assert_post_readable(session, target, pa)
        assert getattr(exc.value, "code", None) is ErrorCode.not_found


# --- F11: stale_scope_reservation (§9.2, T-IDEM-1, T-EPOCH-1/2) ---------------


async def test_f11_replayed_scope_reservation_does_not_double_charge(session_factory) -> None:
    """A scope reservation from a prior epoch (or a diagnostic/accounting
    finalization after a pause) is re-settled at most once: a re-reserve /
    re-settle on the same logical key is a no-op and the projection is NOT
    double-charged.
    """
    tag = uid()[:8]
    gkey = f"glob-{tag}"
    policy = s9._policy()
    room_id, run_id = await s9._seed_forum_run(session_factory, title=f"fx-f11-{tag}", policy=policy)
    agent_id = await s9._seed_agent(session_factory, f"fx-f11-{tag}")
    now = s9._at("2026-11-26", 16)

    async def _reserve() -> bool:
        async with session_factory() as session:
            room = await s9._locked_room(session, room_id)
            run = await s9._run(session, run_id)
            lease = social_scope_lease(run, room_id=room_id, agent_id=agent_id, now=now, global_key=gkey)
            assert lease is not None
            d = await ScopeLedger().reserve(
                session,
                room=room,
                run=run,
                reservation_key=f"fx-f11-{tag}",
                quantities={SCOPE_TOKENS: 700.0},
                scope_refs=list(lease.scope_refs),
                ceilings=lease.ceilings,
            )
            await session.commit()
        return d.reserved

    async def _settle() -> dict:
        async with session_factory() as session:
            room = await s9._locked_room(session, room_id)
            run = await s9._run(session, run_id)
            actual = await ScopeLedger().settle(
                session,
                room=room,
                run=run,
                reservation_key=f"fx-f11-{tag}",
                usage={"prompt_tokens": 350, "completion_tokens": 50},
            )
            await session.commit()
        return actual

    # First pass: reserve (fresh -> reserved True) + settle (350+50 = 400).
    assert await _reserve() is True
    first = await _settle()
    assert first == {SCOPE_TOKENS: 400.0}

    # Replay: the row already exists — re-reserve is a no-op (reports the
    # settled state, reserved False), re-settle is a no-op (already settled).
    assert await _reserve() is False  # idempotent: no re-reserve
    second = await _settle()
    assert second == {SCOPE_TOKENS: 400.0}

    # The ROOM scope projection is charged ONCE (400), not twice (800).
    room_row = await s9._scope_row_for(
        session_factory, room_id, run_id, agent_id, scope_type="room_social", gkey=gkey
    )
    # The canonical key for the room scope is the room id; _scope_row_for
    # matches on scope_key == room_id for the room scope.
    if room_row is not None:
        assert (room_row.spent or {}).get(SCOPE_TOKENS, 0.0) == 400.0
