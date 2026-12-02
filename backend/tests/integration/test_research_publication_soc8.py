"""SOC-8 (8d) / ADR-0061 §15 acceptance: §12 research publication (the child
artifact published back into the origin forum as a server-authored
``research_result`` post — a purpose-specific PROJECTION, never the raw child
artifact, never a model call).

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker). NO
:8090 — publication is operator + deterministic projection work. Acceptance:

  (a) mode gate: with AGORA_SOC_HYBRID_ENABLED=False approve raises
      mode_not_enabled and writes NOTHING.
  (b) happy path: approve a committed child synthesis -> ONE immutable
      research_publications record (manifest + SHA-256, state pending) +
      research.publication_approved on the ORIGIN room; publish -> the server
      authors the deterministic research_result post from the FROZEN manifest,
      binds origin_post_id, flips state published, emits
      research.result_published. The projection carries the frozen provenance
      (child run/artifact/snapshot), supported + contested findings, material
      objections, evidence gaps + open questions, and resource uncertainty.
  (c) §7.2 idempotency: replaying approve returns the SAME publication id +
      sha and writes no second record; replaying publish returns the SAME post
      id and writes no second post.
  (d) denials: an artifact from ANOTHER run (artifact_wrong_run) and a launch
      whose frozen publication policy is `none` (publication_policy_forbids)
      are RETURNED machine-code denials that write nothing.

The seed reuses the (8b)/(8c) recipe (room -> RECOMMENDED proposal -> challenge
-> confirm -> launch) so approval drives a REAL launched child run; the child's
committed synthesis is then injected directly (the research protocol is
out of scope for (8d) — §23: SOC-8 does not touch it).
"""

from __future__ import annotations

import os
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from agora.core.errors import DomainError, ErrorCode
from agora.core.events import validate_event_type_payload
from agora.core.ids import new_id
from agora.db.models import (
    Claim,
    ClaimVersion,
    Confidence,
    Event,
    Objection,
    ObjectionDisposition,
    Post,
    PostKind,
    ResearchPublication,
    SynthesisArtifact,
)
from agora.db.session import make_engine, make_session_factory
from agora.main import create_app
from agora.services.research_launch import ResearchLaunchService
from agora.services.research_publication import (
    ARTIFACT_WRONG_RUN,
    POLICY_FORBIDS,
    ResearchPublicationService,
)

# Reuse the (8b) seed recipe (room -> RECOMMENDED proposal -> challenge) + the
# authorization service so a publication test drives a REAL launched child run.
from integration.test_research_authorizations_soc8 import (  # noqa: E402
    _auth_svc,
    _challenge,
    _recommended_proposal,
    _settings,
    _three_member_room,
)

pytestmark = [pytest.mark.integration]

HOST = "127.0.0.1:8400"
TOKEN = "op-9f4t7m2q5w8e1r6t3y7u0i4o8p2a5s9d4g8h1j5t9u3y7i1o5p9a3s7d"
DB_URL = os.environ.get("AGORA_DATABASE_URL", "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora")


def runid() -> str:
    return uuid.uuid4().hex[:10]


def _research_spec(handles: list[str], *, policy: str = "approved_only") -> dict:
    """A launch spec with a VALID research composition (§14.2): investigator +
    synthesizer + auditor, plus the operator's frozen publication policy."""
    return {
        "members": [
            {"agent_handle": handles[0], "role": "investigator"},
            {"agent_handle": handles[1], "role": "synthesizer"},
            {"agent_handle": handles[2], "role": "auditor"},
        ],
        "child_mode": "research",
        "child_title": "child investigation",
        "brief": "Investigate the archive funding question end to end.",
        "budget": {"usd": 5.0, "llm_calls": 40},
        "grants": {"search": True, "read": True},
        "publication_policy": policy,
        "ttl_hours": 24,
    }


@pytest.fixture(scope="module")
def client():
    app = create_app(_settings(hybrid_enabled=True))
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


async def _pub_svc(session_factory, *, hybrid_enabled: bool = True) -> ResearchPublicationService:
    return ResearchPublicationService(session_factory, _settings(hybrid_enabled=hybrid_enabled))


async def _launched_child(
    client: TestClient, session_factory, *, policy: str = "approved_only"
) -> tuple[str, str, str]:
    """Drive a REAL launched child run: room -> RECOMMENDED proposal -> challenge
    -> confirm (PENDING auth) -> launch. Returns (launch_id, child_run_id,
    origin_room_id)."""
    room, agents = _three_member_room(client)
    pid, _ = await _recommended_proposal(client, session_factory, room, agents)
    handles = [a["handle"] for a in agents]
    challenged = await _challenge(session_factory, pid, spec=_research_spec(handles, policy=policy))
    assert not isinstance(challenged, DomainError), challenged
    confirmed = await (await _auth_svc(session_factory)).confirm_challenge(
        challenge_id=challenged.challenge_id
    )
    assert not isinstance(confirmed, DomainError), confirmed
    launched = await ResearchLaunchService(session_factory, _settings()).launch(
        authorization_id=confirmed.authorization_id
    )
    assert not isinstance(launched, DomainError), launched
    return launched.launch_id, launched.child_run_id, room["id"]


def _artifact_payload() -> dict:
    """A committed SynthesisRef-shaped child artifact payload (two supported
    findings, one contested finding, gaps + open questions + an engaged
    objection id the test's material objection resolves to)."""
    oid = new_id()
    return {
        "question": "Does the archive funding cut materially degrade the reading room?",
        "supported_findings": [
            {
                "statement": "Reading-room hours were cut by 40 percent after the funding decision.",
                "claim_refs": [{"kind": "claim", "id": "c1"}],
                "evidence_link_ids": [new_id()],
                "objection_ids": [],
            },
            {
                "statement": "Attendance fell in lockstep with the reduced hours.",
                "claim_refs": [{"kind": "claim", "id": "c2"}],
                "evidence_link_ids": [],
                "objection_ids": [],
            },
        ],
        "contested_or_unresolved": [
            {
                "statement": "The attendance decline may instead track a seasonal baseline shift.",
                "claim_refs": [{"kind": "claim", "id": "c3"}],
                "evidence_link_ids": [],
                "objection_ids": [oid],
            },
        ],
        "open_questions": ["Was a comparable seasonal baseline ever measured?"],
        "evidence_gaps": ["No independent attendance log for the prior two years."],
        "method_notes": [],
        "_engaged_objection_id": oid,
    }


async def _insert_committed_synthesis(
    session_factory, *, child_run_id: str, origin_room_id: str
) -> tuple[str, str]:
    """Inject a COMMITTED child synthesis artifact (out-of-protocol; the research
    protocol is not (8d)'s surface). Returns (artifact_id, engaged_objection_id)
    — the objection is created on a child-run claim so the material-objections
    projection resolves it."""
    payload = _artifact_payload()
    engaged_oid = payload.pop("_engaged_objection_id")
    artifact_id = new_id()
    claim_id = new_id()
    version_id = new_id()
    async with session_factory() as s:
        s.add(
            Claim(
                id=claim_id,
                room_id=origin_room_id,
                run_id=child_run_id,
                author="agent:investigator",
                current_version="1",
                withdrawn=False,
            )
        )
        s.add(
            ClaimVersion(
                id=version_id,
                claim_id=claim_id,
                version="1",
                statement="The seasonal baseline hypothesis is unverified.",
                confidence=Confidence.medium,
                rationale="no prior-year log",
            )
        )
        s.add(
            Objection(
                id=engaged_oid,
                target_claim_id=claim_id,
                target_claim_version_id=version_id,
                author="agent:critic",
                typed_issue="unsupported",
                rationale="the claim lacks a measured prior-year baseline",
                requested_resolution="obtain the prior-year attendance log",
                disposition=ObjectionDisposition.open,
            )
        )
        s.add(
            SynthesisArtifact(
                id=artifact_id,
                run_id=child_run_id,
                payload=payload,
                rendered_markdown="# Synthesis (committed child artifact — never published raw)",
                validation_version=1,
                state="complete",
                referenced_seq=1,
            )
        )
        # A deterministic resource-uncertainty fact to project (the run row is
        # created by the launch; this is its frozen uncertainty record).
        await s.execute(
            text("UPDATE runs SET uncertain = jsonb_build_object('llm_calls', 2) WHERE id = :id"),
            {"id": child_run_id},
        )
        await s.commit()
    return artifact_id, engaged_oid


def _error(result) -> DomainError:
    assert isinstance(result, DomainError), f"expected DomainError, got {result!r}"
    return result


async def _events(session_factory, room_id: str, event_type: str) -> list[Event]:
    async with session_factory() as s:
        rows = (
            (
                await s.execute(
                    select(Event)
                    .where(Event.room_id == room_id, Event.event_type == event_type)
                    .order_by(Event.room_seq.desc())
                )
            )
            .scalars()
            .all()
        )
    return list(rows)


async def _publication(session_factory, publication_id: str) -> ResearchPublication:
    async with session_factory() as s:
        return (
            await s.execute(select(ResearchPublication).where(ResearchPublication.id == publication_id))
        ).scalar_one()


# --- (a) mode gate --------------------------------------------------------------


async def test_mode_gate_denies_when_hybrid_disabled(session_factory) -> None:
    svc = await _pub_svc(session_factory, hybrid_enabled=False)
    with pytest.raises(DomainError) as exc:
        await svc.approve_publication(launch_id=new_id(), artifact_id=new_id())
    assert exc.value.code is ErrorCode.mode_not_enabled


# --- (b) happy path --------------------------------------------------------------


async def test_approve_then_publish_authors_research_result(client, session_factory) -> None:
    launch_id, child_run, origin_room = await _launched_child(client, session_factory)
    artifact_id, engaged_oid = await _insert_committed_synthesis(
        session_factory, child_run_id=child_run, origin_room_id=origin_room
    )

    svc = await _pub_svc(session_factory)
    approved = await svc.approve_publication(launch_id=launch_id, artifact_id=artifact_id)
    assert not isinstance(approved, DomainError), approved
    assert not approved.replayed

    # ONE immutable pending record (manifest + sha) for (launch, artifact).
    pub = await _publication(session_factory, approved.publication_id)
    assert pub.state == "pending"
    assert pub.launch_id == launch_id
    assert pub.artifact_id == artifact_id
    assert pub.manifest_sha256 == approved.manifest_sha256
    assert pub.origin_post_id is None
    manifest = pub.manifest
    # The projection is purpose-specific (never the raw artifact).
    assert manifest["question"].startswith("Does the archive funding cut")
    assert len(manifest["supported_findings"]) == 2
    assert len(manifest["contested_or_unresolved"]) == 1
    # Provenance: the child run + the FROZEN origin snapshot (from the auth).
    assert manifest["provenance"]["child_run_id"] == child_run
    assert manifest["provenance"]["artifact_id"] == artifact_id
    assert isinstance(manifest["provenance"]["snapshot_seq"], int)
    assert manifest["provenance"]["snapshot_seq"] >= 0
    assert manifest["resource_uncertainty"] == {"llm_calls": 2}
    assert manifest["body"]  # the deterministic markdown is frozen in the manifest
    # The material objection is resolved from the child-run claim.
    mats = manifest["material_objections"]
    assert len(mats) == 1 and mats[0]["objection_id"] == engaged_oid
    assert mats[0]["typed_issue"] == "unsupported" and mats[0]["disposition"] == "open"

    # research.publication_approved on the ORIGIN room (catalog-valid).
    approved_events = await _events(session_factory, origin_room, "research.publication_approved")
    assert len(approved_events) == 1
    validate_event_type_payload("research.publication_approved", approved_events[0].payload)
    assert approved_events[0].payload["publication_id"] == approved.publication_id
    assert approved_events[0].payload["manifest_sha256"] == approved.manifest_sha256

    # Publish: the server authors the research_result post from the FROZEN body.
    published = await svc.publish_result(publication_id=approved.publication_id)
    assert not isinstance(published, DomainError), published
    assert not published.replayed

    pub = await _publication(session_factory, approved.publication_id)
    assert pub.state == "published"
    assert pub.origin_post_id == published.post_id
    async with session_factory() as s:
        post = (await s.execute(select(Post).where(Post.id == published.post_id))).scalar_one()
    assert post.kind is PostKind.research_result
    assert post.room_id == origin_room  # published back into the ORIGIN forum
    assert post.author == "operator"
    assert post.body == manifest["body"]  # exactly the frozen projection
    assert post.body.startswith("# Research result:")
    assert f"artifact {artifact_id[:8]}" in post.body
    assert "Material objections" in post.body

    # research.result_published on the ORIGIN room (catalog-valid).
    published_events = await _events(session_factory, origin_room, "research.result_published")
    assert len(published_events) == 1
    validate_event_type_payload("research.result_published", published_events[0].payload)
    assert published_events[0].payload["publication_id"] == approved.publication_id
    assert published_events[0].payload["post_id"] == published.post_id


# --- (c) §7.2 idempotency ---------------------------------------------------------


async def test_approve_and_publish_replay_are_idempotent(client, session_factory) -> None:
    launch_id, child_run, origin_room = await _launched_child(client, session_factory)
    artifact_id, _ = await _insert_committed_synthesis(
        session_factory, child_run_id=child_run, origin_room_id=origin_room
    )
    svc = await _pub_svc(session_factory)

    first = await svc.approve_publication(launch_id=launch_id, artifact_id=artifact_id)
    assert not isinstance(first, DomainError), first
    again = await svc.approve_publication(launch_id=launch_id, artifact_id=artifact_id)
    assert not isinstance(again, DomainError), again
    assert again.replayed
    assert again.publication_id == first.publication_id
    assert again.manifest_sha256 == first.manifest_sha256

    # No second record for (launch, artifact).
    pubs = await (await _pub_svc(session_factory)).publications_for_launch(launch_id=launch_id)
    assert len(pubs) == 1

    first_pub = await svc.publish_result(publication_id=first.publication_id)
    assert not isinstance(first_pub, DomainError), first_pub
    again_pub = await svc.publish_result(publication_id=first.publication_id)
    assert not isinstance(again_pub, DomainError), again_pub
    assert again_pub.replayed
    assert again_pub.post_id == first_pub.post_id

    async with session_factory() as s:
        n_posts = (
            await s.execute(
                text("SELECT count(*) FROM posts WHERE room_id = :room AND kind = 'research_result'"),
                {"room": origin_room},
            )
        ).scalar_one()
    assert n_posts == 1


# --- (d) denials ------------------------------------------------------------------


async def test_artifact_from_another_run_is_denied(client, session_factory) -> None:
    _launch_a, child_a, origin_a = await _launched_child(client, session_factory)
    launch_b, _child_b, _origin_b = await _launched_child(client, session_factory)
    artifact_a, _ = await _insert_committed_synthesis(
        session_factory, child_run_id=child_a, origin_room_id=origin_a
    )
    # Approving child_a's artifact against child_b's launch: the artifact does
    # not belong to that launch's child run.
    svc = await _pub_svc(session_factory)
    err = _error(await svc.approve_publication(launch_id=launch_b, artifact_id=artifact_a))
    assert (err.details or {}).get("error_code") == ARTIFACT_WRONG_RUN
    assert await (await _pub_svc(session_factory)).publications_for_launch(launch_id=launch_b) == []


async def test_policy_none_launch_is_denied(client, session_factory) -> None:
    launch_id, child_run, origin_room = await _launched_child(client, session_factory, policy="none")
    artifact_id, _ = await _insert_committed_synthesis(
        session_factory, child_run_id=child_run, origin_room_id=origin_room
    )
    svc = await _pub_svc(session_factory)
    err = _error(await svc.approve_publication(launch_id=launch_id, artifact_id=artifact_id))
    assert (err.details or {}).get("error_code") == POLICY_FORBIDS
    assert await (await _pub_svc(session_factory)).publications_for_launch(launch_id=launch_id) == []
