"""ADR-0066 (f5) — FORUM AGENT-EXECUTION integration test (dev DB, fake model).

Drives a REAL durable activation chain for a ``Run(kind=forum_session)`` with a
scripted :class:`FakeGateway` and asserts the REAL rows land:

  (a) forum activation completes; a ``publish_post`` batch creates a real
      ``Post`` row (thread-scoped) — the forum grammar (wire v2) is routed
      through ``ForumActionController`` (the research ``ActionController``
      cannot parse it);
  (b) a ``create_proposal`` batch (class-b delegation to the SAME durable
      SOC-10 service the REST surface uses) creates a real ``Proposal`` +
      ``ProposalVersion`` v1; ``submit_proposal`` moves it to DISCUSSION; an
      OPERATOR-opened ballot then accepts a ``cast_ballot`` from the SAME
      activation → a real ``BallotVote`` row (the ADR-0066 completion proof:
      forum room → activation → batch → Post + BallotVote);
  (c) denial case: an OBSERVER's ``publish_post`` is rejected — a
      ``action.rejected`` outcome row with ``missing_permission`` and NO
      Post row (the pure policy guard, not just schema parsing);
  (d) the per-activation forum_read cap (SOC 5: 3) — reads 1-3 succeed, the
      4th is a durable denied ``ToolCall`` row (``read_cap_exceeded``) with
      no crash;
  (e) ADR-SDX-014 (T-SDX-50 soak defect): a ``publish_post`` batch whose
      ``citations`` mix a REAL passage with a MODEL-INVENTED passage id
      completes — the post stays visible, the real citation is verified and
      stored, the fabricated one is SKIPPED (no PostCitation row) instead of
      ``NoResultFound`` killing the durable activation as ``workflow dead``.

Seeding mirrors test_worker.py (fake model + seeded room/run/member) with the
forum deltas: ``Room(mode=open_forum)``, ``Run(kind=forum_session,
phase=FORUM)``, and ``RunMember.forum_participation`` (the exact shape
``create_session`` writes — participant defaults, all flags but use_web).
The ballot test seeds THREE eligible participants because the default quorum
is ``ballot_min_participation=3`` (opening_feasible rejects smaller
electorates at opening).
"""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core import social as soc
from agora.core.budgets import derive_deadlines
from agora.core.errors import DomainError
from agora.core.social import participation_identity
from agora.db.models import (
    ActionOutcome,
    Activation,
    ActivationState,
    Agent,
    Ballot,
    BallotVote,
    ModelProfile,
    ModelProfileVersion,
    Passage,
    Post,
    PostCitation,
    Proposal,
    ProposalVersion,
    Room,
    RoomMember,
    Run,
    RunMember,
    Source,
    SourceVersion,
    Thread,
    ToolCall,
    ToolOutcome,
)
from agora.db.session import make_engine, make_session_factory
from agora.llm.gateway import FakeGateway
from agora.runtime.worker import Worker
from agora.services.forum_controller import ForumActionController
from agora.services.mutations import SYSTEM_STATE_ID, MutationService
from agora.services.proposals_ballots import ProposalBallotService
from agora.services.research_publication import ResearchPublicationService
from agora.settings import AgoraSettings, load_settings

pytestmark = [pytest.mark.integration]

FORUM_V2 = 2

# --- fixtures --------------------------------------------------------------------


@pytest.fixture(scope="module")
def engine():
    return make_engine(load_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


@pytest.fixture(scope="module")
def settings() -> AgoraSettings:
    # (a)+(b) need 4 decisions: (post, propose) → submit → vote → yield.
    base = load_settings()
    return base.model_copy(update={"AGORA_MAX_DECISIONS": 4, "AGORA_GLOBAL_ACTIVATION_SLOTS": 1})


def uid() -> str:
    return str(uuid.uuid4())


# --- forum seeding (mirrors create_session's rows) ---------------------------------


def _participant_participation() -> dict:
    # Exactly the shape create_session writes: participant + default flags.
    return {
        "role": soc.ForumRole.PARTICIPANT.value,
        "permissions": sorted(f.value for f in soc.PARTICIPANT_DEFAULT_PERMISSIONS),
    }


def _observer_participation() -> dict:
    return {
        "role": soc.ForumRole.OBSERVER.value,
        "permissions": [],
    }


async def _seed_room(session_factory, mode: str) -> str:
    async with session_factory() as session:
        await session.execute(
            text(
                "INSERT INTO system_state (id, scheduling_hold, kill_generation, "
                "thermal_hold, config_version, created_at) VALUES "
                "(:id, false, 0, false, 1, now()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": SYSTEM_STATE_ID},
        )
        room = Room(id=uid(), title=f"forum-{uuid.uuid4().hex[:8]}", mode=mode)
        session.add(room)
        await session.commit()
        return room.id


async def _seed_agent(session_factory, handle: str) -> str:
    async with session_factory() as session:
        agent = Agent(id=uid(), handle=handle, display_name=handle, default_role="investigator")
        session.add(agent)
        await session.commit()
        return agent.id


async def _seed_profile(session_factory) -> str:
    async with session_factory() as session:
        pid = uid()
        session.add(ModelProfile(id=pid, name=f"fake-{pid[:8]}", enabled=True))
        await session.flush()
        vid = uid()
        session.add(
            ModelProfileVersion(
                id=vid,
                profile_id=pid,
                version="v1",
                endpoint="fake",
                model_id="fake-model",
                temperature=0.2,
                top_p=1.0,
                input_limit=32000,
                output_limit=2048,
                output_mode="chat",
                fingerprint="f" * 16,
            )
        )
        await session.commit()
        return vid


async def _seed_forum_room(
    session_factory,
    profile_id: str,
    *,
    participants: int,
    observer: bool = False,
) -> tuple[str, list[str], str]:
    """Seed a forum room + N participant agents (+ 1 observer) all in one
    forum-session run. Returns (room_id, agent_ids, run_id)."""
    room_id = await _seed_room(session_factory, "open_forum")
    policy = soc.default_policy()
    budget = {
        "max_wall_seconds": int(policy["session_max_wall_seconds"]),
        "max_tokens": int(policy["session_max_tokens"]),
        "max_activations": int(policy["session_max_activations"]),
    }
    agent_ids: list[str] = []
    async with session_factory() as session:
        for i in range(participants):
            agent = Agent(
                id=uid(),
                handle=f"par-{uuid.uuid4().hex[:6]}",
                display_name=f"par-{i}",
                default_role="investigator",
            )
            session.add(agent)
            await session.flush()
            agent_ids.append(agent.id)
        if observer:
            obs = Agent(
                id=uid(),
                handle=f"obs-{uuid.uuid4().hex[:6]}",
                display_name="obs-0",
                default_role="investigator",
            )
            session.add(obs)
            await session.flush()
            agent_ids.append(obs.id)
        run = Run(
            room_id=room_id,
            state="active",
            phase=soc.ForumPhase.FORUM.value,
            kind=soc.RunKind.FORUM_SESSION.value,
            config_snapshot={
                "mode": "open_forum",
                "kind": soc.RunKind.FORUM_SESSION.value,
                "members": [{"agent_id": a, "role": "investigator", "stance": None} for a in agent_ids],
                "budget": budget,
                "auto_phase_exit": False,
                "composition_issues": [],
            },
            budget=budget,
            started_at=datetime.now(UTC),
            forum_policy_snapshot={
                "source": "defaults",
                "policy_version_id": None,
                "policy": policy,
            },
        )
        research_deadline, hard_deadline = derive_deadlines(budget)
        run.research_deadline = research_deadline
        run.hard_deadline = hard_deadline
        session.add(run)
        await session.flush()
        for idx, a in enumerate(agent_ids):
            is_obs = observer and idx == len(agent_ids) - 1
            session.add(
                RoomMember(
                    id=uid(),
                    room_id=room_id,
                    agent_id=a,
                    protocol_role="investigator",
                )
            )
            session.add(
                RunMember(
                    run_id=run.id,
                    agent_id=a,
                    frozen_role="investigator",
                    profile_version_id=profile_id,
                    tool_permissions={},
                    forum_participation=(
                        _observer_participation() if is_obs else _participant_participation()
                    ),
                )
            )
        await session.commit()
    return room_id, agent_ids, run.id


async def _seed_thread(session_factory, room_id: str) -> str:
    tid = uid()
    async with session_factory() as session:
        session.add(Thread(id=tid, room_id=room_id, title="discussion", creator="operator"))
        await session.commit()
    return tid


async def _seed_activation(session_factory, room_id: str, agent_id: str, run_id: str) -> str:
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        activation = Activation(
            id=uid(),
            run_id=run_id,
            room_id=room_id,
            agent_id=agent_id,
            epoch=room.control_epoch,
            phase_generation=1,
            state=ActivationState.queued,
        )
        session.add(activation)
        await session.commit()
        return activation.id


# --- scripted forum batches (wire v2, flat actions) --------------------------------


def _post_batch(thread_id: str, body: str) -> str:
    return json.dumps(
        {
            "schema_version": FORUM_V2,
            "summary": "forum post",
            "actions": [
                {
                    "type": "publish_post",
                    "thread_id": thread_id,
                    "kind": "comment",
                    "body": body,
                }
            ],
        },
        sort_keys=True,
    )


def _propose_batch(thread_id: str) -> str:
    """d1: publish_post + create_proposal in ONE batch (2 non-read actions)."""
    return json.dumps(
        {
            "schema_version": FORUM_V2,
            "summary": "post + propose",
            "actions": [
                {
                    "type": "publish_post",
                    "thread_id": thread_id,
                    "kind": "comment",
                    "body": "The durable read seam should ship.",
                },
                {
                    "type": "create_proposal",
                    "origin_thread_id": thread_id,
                    "proposal": {
                        "title": "Adopt the durable read path",
                        "question": "Should forum agents read via the durable ToolCall seam?",
                        "motivation": "Reads must be replay-safe and capped per activation.",
                        "expected_value": "Deterministic, auditable forum evidence reads.",
                        "scope": "The forum agent-execution read path (SOC 5).",
                        "suggested_method": "Ship the executor and the cap, then soak live.",
                        "requested_mode": "research",
                        "requested_outcome": "A live-verified forum read path with a cap.",
                    },
                },
            ],
        },
        sort_keys=True,
    )


def _submit_batch(proposal_id: str) -> str:
    return json.dumps(
        {
            "schema_version": FORUM_V2,
            "summary": "submit",
            "actions": [
                {
                    "type": "submit_proposal",
                    "proposal_id": proposal_id,
                    "expected_current_version": "1",
                }
            ],
        },
        sort_keys=True,
    )


def _vote_batch(ballot_id: str) -> str:
    return json.dumps(
        {
            "schema_version": FORUM_V2,
            "summary": "vote",
            "actions": [
                {
                    "type": "cast_ballot",
                    "ballot_id": ballot_id,
                    "proposal_version": "1",
                    "choice": "approve",
                    "rationale": "The durable read seam is the right call.",
                    "expected_vote_revision": 0,
                }
            ],
        },
        sort_keys=True,
    )


def _read_batch() -> str:
    return json.dumps(
        {
            "schema_version": FORUM_V2,
            "summary": "scan",
            "actions": [{"type": "forum_read", "read": {"read": "list_topics", "limit": 10}}],
        },
        sort_keys=True,
    )


def _yield_batch() -> str:
    return json.dumps(
        {
            "schema_version": FORUM_V2,
            "summary": "done",
            "actions": [{"type": "yield", "reason": "activation complete"}],
        },
        sort_keys=True,
    )


# --- helpers ------------------------------------------------------------------------


async def _poll(
    session_factory,
    predicate: Callable[[AsyncSession], Awaitable[Any]],
    *,
    what: str,
    timeout_s: float = 45.0,
) -> Any:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout_s
    while True:
        async with session_factory() as session:
            value = await predicate(session)
        if value is not None:
            return value
        if loop.time() >= deadline:
            raise TimeoutError(f"timed out waiting for {what}")
        await asyncio.sleep(0.25)


async def _activation_state(session_factory, activation_id: str) -> ActivationState:
    async with session_factory() as session:
        a = (await session.execute(select(Activation).where(Activation.id == activation_id))).scalar_one()
        return a.state


async def _wait_state(
    session_factory, activation_id: str, state: ActivationState, timeout_s: float = 90.0
) -> None:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout_s
    while loop.time() < deadline:
        if await _activation_state(session_factory, activation_id) is state:
            return
        await asyncio.sleep(0.25)
    raise TimeoutError(f"activation {activation_id} did not reach {state.value}")


def _run_worker(session_factory, settings, gateway, activation_id) -> Worker:
    return Worker(
        settings,
        session_factory,
        MutationService(session_factory),
        gateway,
        executor_id=f"ex-soc66-{activation_id[:8]}",
    )


# --- (a)+(b) forum activation → Post + Proposal + BallotVote -------------------------


class _BallotOrchestratingGateway(FakeGateway):
    """FakeGateway that, at the scripted d2/d3 decision keys, waits for the
    PREVIOUS decision's durable effect (proposal row / DISCUSSION state),
    then rewrites the script entry with the real ID. d3 also OPENS THE
    BALLOT through the operator service path (open_ballot is an operator
    effect — never an agent action) before serving the cast_ballot batch."""

    def __init__(
        self,
        session_factory,
        settings: AgoraSettings,
        room_id: str,
        agent_id: str,
        run_id: str,
        submit_key: str,
        vote_key: str,
        script: dict[str, list[dict[str, str]]],
    ) -> None:
        super().__init__(script=script)
        self._session_factory = session_factory
        self._settings = settings
        self._room_id = room_id
        self._agent_id = agent_id
        self._run_id = run_id
        self._submit_key = submit_key
        self._vote_key = vote_key
        self._proposal_id: str | None = None
        self._ballot_id: str | None = None

    async def _proposal_id_or_wait(self) -> str:
        if self._proposal_id is None:

            async def _find(s: AsyncSession) -> str | None:
                return (
                    (
                        await s.execute(
                            select(Proposal.id).where(
                                Proposal.room_id == self._room_id,
                                Proposal.author_id == self._agent_id,
                            )
                        )
                    )
                    .scalars()
                    .first()
                )

            row = await _poll(self._session_factory, _find, what="the d1 proposal row")
            assert row is not None
            self._proposal_id = row
        return self._proposal_id

    async def _ballot_id_or_open(self) -> str:
        if self._ballot_id is None:
            proposal_id = await self._proposal_id_or_wait()

            async def _in_discussion(s) -> Any:
                row = (
                    await s.execute(select(Proposal.lifecycle_state).where(Proposal.id == proposal_id))
                ).scalar_one()
                return proposal_id if row == "discussion" else None

            await _poll(self._session_factory, _in_discussion, what="proposal DISCUSSION")
            svc = ProposalBallotService(self._session_factory, self._settings)
            res = await svc.open_ballot(proposal_id=proposal_id, run_id=self._run_id)
            assert not isinstance(res, DomainError), f"open_ballot denied: {res}"
            self._ballot_id = res["ballot_id"]
        return self._ballot_id

    async def complete(self, req, *, cancel=None):  # type: ignore[override]
        if req.logical_key == self._submit_key:
            self._script[self._submit_key] = [{"content": _submit_batch(await self._proposal_id_or_wait())}]
        elif req.logical_key == self._vote_key:
            self._script[self._vote_key] = [{"content": _vote_batch(await self._ballot_id_or_open())}]
        return await super().complete(req, cancel=cancel)


async def test_forum_activation_posts_proposes_and_votes(session_factory, settings) -> None:
    room_id, agent_ids, run_id = await _seed_forum_room(
        session_factory, await _seed_profile(session_factory), participants=3
    )
    agent_id = agent_ids[0]
    thread_id = await _seed_thread(session_factory, room_id)
    activation_id = await _seed_activation(session_factory, room_id, agent_id, run_id)

    submit_key = f"act:{activation_id}:d2"
    vote_key = f"act:{activation_id}:d3"
    gw = _BallotOrchestratingGateway(
        session_factory,
        settings,
        room_id,
        agent_id,
        run_id,
        submit_key,
        vote_key,
        {
            f"act:{activation_id}:d1": [{"content": _propose_batch(thread_id)}],
            submit_key: [{"content": _yield_batch()}],  # placeholder, rewritten
            vote_key: [{"content": _yield_batch()}],  # placeholder, rewritten
            f"act:{activation_id}:d4": [{"content": _yield_batch()}],
        },
    )
    worker = _run_worker(session_factory, settings, gw, activation_id)
    try:
        await worker.start()
        await worker.enqueue_activation(activation_id)
        await _wait_state(session_factory, activation_id, ActivationState.completed)

        async with session_factory() as session:
            # (a) a real Post row in the seeded thread, authored by the agent.
            posts = (
                (
                    await session.execute(
                        select(Post).where(Post.thread_id == thread_id, Post.room_id == room_id)
                    )
                )
                .scalars()
                .all()
            )
            assert len(posts) == 1
            assert posts[0].body == "The durable read seam should ship."
            assert posts[0].activation_id == activation_id
            assert posts[0].author == agent_id

            # (b) the class-b delegation landed a real Proposal + Version v1,
            # moved to DISCUSSION by submit_proposal.
            proposals = (
                (
                    await session.execute(
                        select(Proposal).where(Proposal.room_id == room_id, Proposal.author_id == agent_id)
                    )
                )
                .scalars()
                .all()
            )
            assert len(proposals) == 1
            proposal = proposals[0]
            # open_ballot moves the proposal DISCUSSION -> BALLOT_OPEN.
            assert proposal.lifecycle_state == "ballot_open"
            assert proposal.current_version == 1
            versions = (
                (
                    await session.execute(
                        select(ProposalVersion).where(ProposalVersion.proposal_id == proposal.id)
                    )
                )
                .scalars()
                .all()
            )
            assert len(versions) == 1
            assert versions[0].version == 1

            # (b) the operator-opened ballot + a real BallotVote row.
            ballots = (
                (await session.execute(select(Ballot).where(Ballot.proposal_id == proposal.id)))
                .scalars()
                .all()
            )
            assert len(ballots) == 1
            assert ballots[0].state == "open"
            votes = (
                (
                    await session.execute(
                        select(BallotVote).where(
                            BallotVote.ballot_id == ballots[0].id,
                            BallotVote.agent_id == agent_id,
                        )
                    )
                )
                .scalars()
                .all()
            )
            assert len(votes) == 1
            assert votes[0].choice == "approve"
            assert votes[0].active is True
            assert votes[0].revision == 1

            # The forum grammar was routed to completion: 4 decisions (post+
            # propose, submit, vote, yield).
            a = (await session.execute(select(Activation).where(Activation.id == activation_id))).scalar_one()
            assert a.state is ActivationState.completed
            assert a.decision_counter == 4
    finally:
        await worker.stop()


# --- (c) observer denial: rejected outcome row, NO Post -----------------------------


async def test_forum_observer_post_denied(session_factory, settings) -> None:
    room_id, agent_ids, run_id = await _seed_forum_room(
        session_factory,
        await _seed_profile(session_factory),
        participants=1,
        observer=True,
    )
    observer_id = agent_ids[-1]
    thread_id = await _seed_thread(session_factory, room_id)
    activation_id = await _seed_activation(session_factory, room_id, observer_id, run_id)

    # The observer attempts to post (it has NO flags) — the pure policy guard
    # must deny it (missing_permission), then it yields.
    gw = FakeGateway(
        script={
            f"act:{activation_id}:d1": [{"content": _post_batch(thread_id, "observer tries to post")}],
            f"act:{activation_id}:d2": [{"content": _yield_batch()}],
        }
    )
    worker = _run_worker(session_factory, settings, gw, activation_id)
    try:
        await worker.start()
        await worker.enqueue_activation(activation_id)
        await _wait_state(session_factory, activation_id, ActivationState.completed)

        async with session_factory() as session:
            # NO post row was created for the observer.
            posts = (
                (
                    await session.execute(
                        select(Post).where(Post.thread_id == thread_id, Post.room_id == room_id)
                    )
                )
                .scalars()
                .all()
            )
            assert posts == []

            # A durable rejection outcome row with the machine reason.
            outcomes = (
                (
                    await session.execute(
                        select(ActionOutcome).where(
                            ActionOutcome.activation_id == activation_id,
                            ActionOutcome.state == "rejected",
                        )
                    )
                )
                .scalars()
                .all()
            )
            assert any(o.machine_reason == "missing_permission" for o in outcomes), (
                f"expected a missing_permission rejection, got {[o.machine_reason for o in outcomes]}"
            )
    finally:
        await worker.stop()


# --- (d) per-activation forum_read cap (SOC 5: 3) -----------------------------------


async def test_forum_read_cap_denies_fourth(session_factory, settings) -> None:
    room_id, agent_ids, run_id = await _seed_forum_room(
        session_factory, await _seed_profile(session_factory), participants=1
    )
    agent_id = agent_ids[0]
    activation_id = await _seed_activation(session_factory, room_id, agent_id, run_id)

    # 4 decisions, each a forum_read: d1-d3 read ok, d4 is a DURABLE denied
    # row (read_cap_exceeded) — not a crash, not a 4th successful read.
    keys = {f"act:{activation_id}:d{i}": [{"content": _read_batch()}] for i in (1, 2, 3, 4)}
    gw = FakeGateway(script=keys, default=[{"content": _yield_batch()}])
    worker = _run_worker(session_factory, settings, gw, activation_id)
    try:
        await worker.start()
        await worker.enqueue_activation(activation_id)
        await _wait_state(session_factory, activation_id, ActivationState.completed)

        async with session_factory() as session:
            rows = (
                (
                    await session.execute(
                        select(ToolCall).where(
                            ToolCall.activation_id == activation_id,
                            ToolCall.tool_name == "forum_read",
                        )
                    )
                )
                .scalars()
                .all()
            )
            ok = [r for r in rows if r.outcome is ToolOutcome.ok]
            denied = [r for r in rows if r.outcome is ToolOutcome.denied]
            assert len(ok) == 3, f"expected 3 successful reads, got {len(ok)}"
            assert len(denied) == 1
            assert denied[0].denial_reason == "read_cap_exceeded"
            assert denied[0].decision_number == 4
            # The 3 successful reads carry a real result payload.
            assert all(r.result for r in ok)
    finally:
        await worker.stop()


# --- (e) ADR-SDX-014: a model-invented citation must not kill the activation --------


async def _seed_passage(session_factory, body: str) -> str:
    """A real source + version + passage (the minimum the citation FK needs)."""
    h = uuid.uuid4().hex
    sv_id, pid = uid(), uid()
    async with session_factory() as session:
        src = Source(id=uid(), canonical_url=f"https://cite.example/{h}", domain="cite.example")
        session.add(src)
        await session.flush()
        session.add(
            SourceVersion(
                id=sv_id,
                source_id=src.id,
                fetch_status="ok",
                fetch_type="http",
                normalized_hash=h,
                normalization_version=1,
                extracted_text=body,
                original_length=len(body),
                normalized_length=len(body),
                raw_body_hash=h,
            )
        )
        await session.flush()
        session.add(
            Passage(
                id=pid,
                source_version_id=sv_id,
                ordinal=0,
                char_start=0,
                char_end=len(body),
                text=body,
                tsv=body,
            )
        )
        await session.commit()
    return pid


def _post_batch_cited(thread_id: str, body: str, citations: list[dict[str, str]]) -> str:
    return json.dumps(
        {
            "schema_version": FORUM_V2,
            "summary": "cite",
            "actions": [
                {
                    "type": "publish_post",
                    "thread_id": thread_id,
                    "kind": "comment",
                    "body": body,
                    "citations": citations,
                }
            ],
        },
        sort_keys=True,
    )


async def test_forum_publish_post_fabricated_citation_does_not_kill_activation(
    session_factory, settings
) -> None:
    """ADR-SDX-014 (T-SDX-50): a model that cites a passage id it was never
    given must degrade the citation — NOT crash the durable step.

    The live soak hit this exactly twice (``NoResultFound`` out of
    ``commit_batch_step`` → ``workflow dead``). Here the batch cites BOTH a
    real passage and a fabricated one in the same post: the post must land
    visible, the real citation must be stored verified, the fabricated one
    must leave NO PostCitation row, and the activation must complete.
    """
    room_id, agent_ids, run_id = await _seed_forum_room(
        session_factory, await _seed_profile(session_factory), participants=1
    )
    agent_id = agent_ids[0]
    thread_id = await _seed_thread(session_factory, room_id)
    activation_id = await _seed_activation(session_factory, room_id, agent_id, run_id)

    body = "Amber routes via the northern passes; the toll records confirm it."
    real_pid = await _seed_passage(session_factory, body)
    fabricated_pid = str(uuid.uuid4())
    citations = [
        {"passage_id": real_pid, "quote": "the toll records confirm it"},
        {"passage_id": fabricated_pid, "quote": "a line that does not exist anywhere"},
    ]
    gw = FakeGateway(
        script={
            f"act:{activation_id}:d1": [{"content": _post_batch_cited(thread_id, "Cited claim.", citations)}],
            f"act:{activation_id}:d2": [{"content": _yield_batch()}],
        }
    )
    worker = _run_worker(session_factory, settings, gw, activation_id)
    try:
        await worker.start()
        await worker.enqueue_activation(activation_id)
        await _wait_state(session_factory, activation_id, ActivationState.completed)

        async with session_factory() as session:
            # The post landed, visible, by the agent — the step did NOT die.
            post = (
                (
                    await session.execute(
                        select(Post).where(Post.thread_id == thread_id, Post.room_id == room_id)
                    )
                )
                .scalars()
                .first()
            )
            assert post is not None, "the cited post must still be committed"
            assert post.moderation_state == "visible"
            assert post.author == agent_id

            # Exactly ONE PostCitation: the real passage, verified. The
            # fabricated id was skipped — no FK row, no crash.
            cits = (
                (await session.execute(select(PostCitation).where(PostCitation.post_id == post.id)))
                .scalars()
                .all()
            )
            assert len(cits) == 1, f"expected exactly the real citation, got {[c.passage_id for c in cits]}"
            assert cits[0].passage_id == real_pid
            assert cits[0].verification_mode in ("exact_match", "normalized_match")

            a = (await session.execute(select(Activation).where(Activation.id == activation_id))).scalar_one()
            assert a.state is ActivationState.completed
            assert a.decision_counter == 2
    finally:
        await worker.stop()


# --- (f) ADR-SDX-038: prefix salvage end-to-end through the REAL controller --------
# The one confirm the offline A/B (42% on 60 captured r10+r11 breaks) and the
# parse-level unit tests cannot close: does a SALVAGED PREFIX batch actually
# DISPATCH — commit real Post rows — through the ForumActionController, with the
# broken tail action dropped and never fabricated? Zero GPU (fake model).


def _mid_string_break_batch(thread_id: str, *, body: str) -> str:
    """The 27B's dominant r10+r11 corruption, constructed (not captured): a
    2-action SDX-v2 batch whose SECOND action's body is cut off mid-string
    (finish=stop). Action #0 (a complete publish_post) is the salvageable
    prefix; the broken one is unrecoverable content."""
    good = json.dumps(
        {
            "schema_version": FORUM_V2,
            "summary": "post, then a long post that never finished",
            "actions": [
                {
                    "type": "publish_post",
                    "thread_id": thread_id,
                    "kind": "comment",
                    "body": "The salvageable prefix post: a complete, stand-alone comment.",
                },
                {
                    "type": "publish_post",
                    "thread_id": thread_id,
                    "kind": "comment",
                    "body": body,
                },
            ],
        }
    )
    # Truncate inside the 2nd action's body string (no closing brace for it).
    cut = good.index(body[:24]) + 24
    return good[:cut]


async def _drive_prefix_salvage(session_factory, settings, *, prefix_salvage: bool) -> tuple[list, Any]:
    """Seed one participant + thread, build the REAL ForumActionController the
    way workflow.py does (frozen participation → role/flags), execute the
    broken batch, and return the committed Post rows for the thread."""
    room_id, agent_ids, run_id = await _seed_forum_room(
        session_factory, await _seed_profile(session_factory), participants=1
    )
    agent_id = agent_ids[0]
    activation_id = await _seed_activation(session_factory, room_id, agent_id, run_id)
    thread_id = await _seed_thread(session_factory, room_id)
    async with session_factory() as session:
        member = (
            (
                await session.execute(
                    select(RunMember).where(RunMember.run_id == run_id, RunMember.agent_id == agent_id)
                )
            )
            .scalars()
            .first()
        )
        forum_role, permissions = participation_identity(member.forum_participation)

    ctrl = ForumActionController(
        room_id=room_id,
        run_id=run_id,
        activation_id=activation_id,
        agent_id=agent_id,
        role="investigator",
        phase=soc.ForumPhase.FORUM.value,
        decision_number=1,
        mutation_service=MutationService(session_factory),
        session_factory=session_factory,
        kind=soc.RunKind.FORUM_SESSION,
        forum_role=forum_role,
        permissions=permissions,
        proposal_ballot_service=ProposalBallotService(session_factory, settings),
        research_publication_service=ResearchPublicationService(session_factory, settings),
        prefix_salvage=prefix_salvage,
    )
    broken = _mid_string_break_batch(thread_id, body="Second post body that runs long and keeps g")
    ex = await ctrl.execute_batch(broken)
    async with session_factory() as session:
        return list(
            (await session.execute(select(Post).where(Post.thread_id == thread_id, Post.room_id == room_id)))
            .scalars()
            .all()
        ), ex


async def test_prefix_salvage_dispatches_prefix_posts_flag_on(session_factory, settings) -> None:
    posts, ex = await _drive_prefix_salvage(session_factory, settings, prefix_salvage=True)
    assert ex.verdict.structural, "flag ON: the salvaged prefix must be structural-valid"
    # EXACTLY the prefix: the 1 complete post commits; the broken 2nd is
    # dropped (not fabricated, not over-cap, never dispatched).
    assert len(posts) == 1
    assert posts[0].body == "The salvageable prefix post: a complete, stand-alone comment."
    assert posts[0].author is not None


async def test_prefix_salvage_flag_off_zero_effects(session_factory, settings) -> None:
    # The byte-identical pre-038 path: the same broken batch is a structural
    # rejection with NO post committed (the feature is genuinely gated).
    posts, ex = await _drive_prefix_salvage(session_factory, settings, prefix_salvage=False)
    assert ex.verdict.structural is False
    assert ex.verdict.reason == "structural_rejection"
    assert posts == []


# --- ADR-SDX-039: skip-invalid class-(c) salvage, real dispatch path ------------
# The controller's execute_batch is the REAL dispatch surface (the validator in
# workflow.py is its lockstep twin): a COMPLETE batch with one schema-invalid
# action at #0 and a valid publish_post at #1 must commit EXACTLY the valid
# post when the sibling flag is on, and zero effects when it is off.


def _class_c_dispatch_batch(thread_id: str, over_cap_body: bool = True) -> str:
    """A complete, valid-JSON SDX forum batch whose #0 action is schema-invalid
    (an over-cap post body — r12's dominant class-(c) shape) followed by one
    complete valid post. ``over_cap_body=False`` makes #0 valid too (the
    all-valid control: the salvage must leave a fine batch untouched)."""
    body = "x" * 8500 if over_cap_body else "A perfectly sized first body."
    return json.dumps(
        {
            "schema_version": 4,
            "summary": "two posts, first one too long",
            "actions": [
                {
                    "type": "publish_post",
                    "thread_id": thread_id,
                    "kind": "comment",
                    "body": body,
                },
                {
                    "type": "publish_post",
                    "thread_id": thread_id,
                    "kind": "comment",
                    "body": "The salvageable class-(c) survivor post.",
                },
            ],
        }
    )


async def _drive_schema_salvage(session_factory, settings, *, schema_salvage: bool) -> tuple[list, Any]:
    """Same drive as :func:`_drive_prefix_salvage` but feeds a COMPLETE
    class-(c) batch (json.loads succeeds; the batch model rejects #0)."""
    room_id, agent_ids, run_id = await _seed_forum_room(
        session_factory, await _seed_profile(session_factory), participants=1
    )
    agent_id = agent_ids[0]
    activation_id = await _seed_activation(session_factory, room_id, agent_id, run_id)
    thread_id = await _seed_thread(session_factory, room_id)
    async with session_factory() as session:
        member = (
            (
                await session.execute(
                    select(RunMember).where(RunMember.run_id == run_id, RunMember.agent_id == agent_id)
                )
            )
            .scalars()
            .first()
        )
        forum_role, permissions = participation_identity(member.forum_participation)

    ctrl = ForumActionController(
        room_id=room_id,
        run_id=run_id,
        activation_id=activation_id,
        agent_id=agent_id,
        role="investigator",
        phase=soc.ForumPhase.FORUM.value,
        decision_number=1,
        mutation_service=MutationService(session_factory),
        session_factory=session_factory,
        kind=soc.RunKind.FORUM_SESSION,
        forum_role=forum_role,
        permissions=permissions,
        proposal_ballot_service=ProposalBallotService(session_factory, settings),
        research_publication_service=ResearchPublicationService(session_factory, settings),
        schema_salvage=schema_salvage,
    )
    raw = _class_c_dispatch_batch(thread_id)
    ex = await ctrl.execute_batch(raw)
    async with session_factory() as session:
        return list(
            (await session.execute(select(Post).where(Post.thread_id == thread_id, Post.room_id == room_id)))
            .scalars()
            .all()
        ), ex


async def test_schema_salvage_dispatches_valid_survivor_flag_on(session_factory, settings) -> None:
    posts, ex = await _drive_schema_salvage(session_factory, settings, schema_salvage=True)
    assert ex.verdict.structural, "flag ON: the recovered tail must be structural-valid"
    # EXACTLY the valid survivor: the over-cap #0 is dropped (never
    # dispatched), the #1 post commits — the class-(b) stop-at-first rule
    # would have committed NOTHING here.
    assert len(posts) == 1
    assert posts[0].body == "The salvageable class-(c) survivor post."
    assert posts[0].author is not None


async def test_schema_salvage_flag_off_zero_effects(session_factory, settings) -> None:
    # The byte-identical pre-039 path: the same class-(c) batch is a
    # structural rejection with NO post committed (the sibling flag is
    # genuinely gated and independent of the prefix flag).
    posts, ex = await _drive_schema_salvage(session_factory, settings, schema_salvage=False)
    assert ex.verdict.structural is False
    assert ex.verdict.reason == "structural_rejection"
    assert posts == []
