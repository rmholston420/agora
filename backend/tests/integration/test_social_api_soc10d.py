"""SOC-10 (10d) integration acceptance: the research publication API.

Run against the dev PostgreSQL on 127.0.0.1:5435 (integration marker). NO
:8090 — publication is operator + deterministic-projection work (the child's
committed synthesis is injected directly; the research protocol that would
produce it is out of scope for the API surface, §23). Acceptance:

  (a) mode gate: with AGORA_SOC_HYBRID_ENABLED=False (the production default
      until SOC-G4) approve + publish are a 422 (mode_not_enabled, raised
      BEFORE any source read) and the reads stay ungated (404 on an unknown
      publication, an empty list for an unknown launch).
  (b) happy path: a REAL launched child run (challenge -> confirm -> launch,
      the 10c recipe) whose committed synthesis is injected -> approve
      (200 ONE pending publication: manifest + SHA-256, state pending, the
      purpose-specific projection never the raw artifact) -> GET publication
      -> publish (200 the server-authored research_result post bound as
      origin_post_id, state published) -> GET publication shows the bound post.
  (c) §7.2 idempotency: a same-key + same-body replay returns the ORIGINAL
      (approve: same publication_id + sha, no second record; publish: same
      post_id, no second research_result post).
  (d) 404s: an unknown publication id is a stable 404; a launch with no
      publications is an empty list (not an error).

The launch member mix is a valid §14.2 research composition (1 investigator +
1 auditor + 1 synthesizer) and each agent carries a current profile version
(the launch bridge re-resolves them) — the 10c seed, reused here.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from agora.core.ids import new_id
from agora.db.models import Post, PostKind, SynthesisArtifact
from agora.db.session import make_engine, make_session_factory
from agora.main import create_app
from integration.test_social_api_soc10c import (
    TOKEN,
    _key,
    _launch_spec,
    _mk_forum,
    _recommended_proposal,
    _settings,
    uid,
)

pytestmark = [pytest.mark.integration]

HOST = "127.0.0.1:8400"


@pytest.fixture(scope="module")
def client():
    app = create_app(_settings(hybrid_enabled=True))
    with TestClient(app, headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


@pytest.fixture(scope="module")
def gate_client():
    """A second app with the hybrid gate OFF (the production default)."""
    app = create_app(_settings(hybrid_enabled=False))
    with TestClient(app, headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


@pytest.fixture(scope="module")
def engine():
    return make_engine(_settings(hybrid_enabled=True))


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


# --- launch seed (10c recipe: challenge -> confirm -> launch) -------------------


def _launch_spec_with_policy(handles: list[str], *, policy: str = "approved_only") -> dict[str, Any]:
    spec = _launch_spec(handles)
    spec["publication_policy"] = policy
    return spec


async def _launched_child(
    client: TestClient, session_factory, tag: str, *, policy: str = "approved_only"
) -> tuple[str, str, str]:
    """Drive a REAL launched child run over the 10c/10d HTTP routes. Returns
    ``(room_id, launch_id, child_run_id)``."""
    room_id, agents, handles = await _mk_forum(client, session_factory, tag)
    pid = await _recommended_proposal(client, session_factory, room_id, agents)
    spec = _launch_spec_with_policy(handles, policy=policy)

    r = client.post(
        f"/api/rooms/{room_id}/research/challenges",
        headers={"Idempotency-Key": _key("ch")},
        json={"proposal_id": pid, "spec": spec},
    )
    assert r.status_code == 201, r.text
    challenge_id = r.json()["challenge_id"]
    r = client.post(
        f"/api/rooms/{room_id}/research/challenges/{challenge_id}/confirm",
        headers={"Idempotency-Key": _key("confirm")},
    )
    assert r.status_code == 200, r.text
    authorization_id = r.json()["authorization_id"]
    r = client.post(
        f"/api/rooms/{room_id}/research/authorizations/{authorization_id}/launch",
        headers={"Idempotency-Key": _key("launch")},
    )
    assert r.status_code == 201, r.text
    launched = r.json()
    return room_id, launched["launch_id"], launched["child_run_id"]


# --- child-synthesis injection (out-of-protocol; the research protocol is not
# --- 10d's surface) --------------------------------------------------------------


def _artifact_payload() -> dict[str, Any]:
    """A committed SynthesisRef-shaped child artifact payload: two supported
    findings, one contested finding, evidence gaps + open questions (no engaged
    objection — the material-objections projection is exercised by SOC-8)."""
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
                "objection_ids": [],
            },
        ],
        "open_questions": ["Was a comparable seasonal baseline ever measured?"],
        "evidence_gaps": ["No independent attendance log for the prior two years."],
        "method_notes": [],
    }


async def _insert_committed_synthesis(session_factory, *, child_run_id: str) -> str:
    """Inject a COMMITTED child synthesis artifact. Returns the artifact_id."""
    artifact_id = new_id()
    payload = _artifact_payload()
    async with session_factory() as s:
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
        # A deterministic resource-uncertainty fact to project.
        await s.execute(
            text("UPDATE runs SET uncertain = jsonb_build_object('llm_calls', 2) WHERE id = :id"),
            {"id": child_run_id},
        )
        await s.commit()
    return artifact_id


# --- (a) mode gate --------------------------------------------------------------


async def test_mode_gate_denies_approve_and_publish_when_hybrid_disabled(
    gate_client: TestClient, client: TestClient, session_factory
) -> None:
    # The launch seed rides the hybrid-ON client (the gate-OFF client cannot
    # challenge). Both apps share the dev DB + token, so the gate-OFF client
    # addresses the same launch — and its mode gate must fire BEFORE any source
    # read (approve + publish are 422, not 404).
    room_id, launch_id, child_run = await _launched_child(
        client, session_factory, "gate", policy="approved_only"
    )
    artifact_id = await _insert_committed_synthesis(session_factory, child_run_id=child_run)

    # approve: a 422 mode_not_enabled (raised before any source read).
    r = gate_client.post(
        f"/api/rooms/{room_id}/research/launches/{launch_id}/publications/approve",
        headers={"Idempotency-Key": _key("approve")},
        json={"artifact_id": artifact_id},
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "mode_not_enabled", r.text

    # publish: same gate (an unknown publication would otherwise be a 404 — the
    # gate must fire first, proving it precedes the source read).
    r = gate_client.post(
        f"/api/rooms/{room_id}/research/publications/{uid()}/publish",
        headers={"Idempotency-Key": _key("publish")},
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "mode_not_enabled", r.text

    # Reads are ungated: unknown publication is a 404 (never a mode denial).
    r = gate_client.get(f"/api/rooms/{room_id}/research/publications/{uid()}")
    assert r.status_code == 404, r.text
    # An unknown launch's publications is an empty list.
    r = gate_client.get(f"/api/rooms/{room_id}/research/launches/{uid()}/publications")
    assert r.status_code == 200, r.text
    assert r.json() == []


# --- (b) happy path: approve -> publish ------------------------------------------


async def test_approve_then_publish_authors_research_result(client: TestClient, session_factory) -> None:
    room_id, launch_id, child_run = await _launched_child(
        client, session_factory, "happy", policy="approved_only"
    )
    artifact_id = await _insert_committed_synthesis(session_factory, child_run_id=child_run)

    # 1. approve (200): ONE pending publication — manifest + SHA-256.
    r = client.post(
        f"/api/rooms/{room_id}/research/launches/{launch_id}/publications/approve",
        headers={"Idempotency-Key": _key("approve")},
        json={"artifact_id": artifact_id},
    )
    assert r.status_code == 200, r.text
    approved = r.json()
    assert approved["publication_id"] and len(approved["manifest_sha256"]) == 64
    assert approved["launch_id"] == launch_id
    publication_id = approved["publication_id"]

    # 2. GET publication (pending, no bound post yet; the projection, not raw).
    r = client.get(f"/api/rooms/{room_id}/research/publications/{publication_id}")
    assert r.status_code == 200, r.text
    pub = r.json()
    assert pub["state"] == "pending"
    assert pub["artifact_id"] == artifact_id
    assert pub["origin_post_id"] is None
    manifest = pub["manifest"]
    assert manifest["question"].startswith("Does the archive funding cut")
    assert len(manifest["supported_findings"]) == 2
    assert len(manifest["contested_or_unresolved"]) == 1
    assert manifest["provenance"]["child_run_id"] == child_run
    assert manifest["provenance"]["artifact_id"] == artifact_id
    assert manifest["resource_uncertainty"] == {"llm_calls": 2}
    assert manifest["body"].startswith("# Research result:")  # the frozen projection

    # 3. GET publications for the launch (exactly one).
    r = client.get(f"/api/rooms/{room_id}/research/launches/{launch_id}/publications")
    assert r.status_code == 200, r.text
    pubs = r.json()
    assert len(pubs) == 1 and pubs[0]["id"] == publication_id

    # 4. publish (200): the server authors the research_result post from the
    #    FROZEN manifest and binds it as origin_post_id.
    r = client.post(
        f"/api/rooms/{room_id}/research/publications/{publication_id}/publish",
        headers={"Idempotency-Key": _key("publish")},
    )
    assert r.status_code == 200, r.text
    published = r.json()
    assert published["publication_id"] == publication_id and published["post_id"]

    # 5. the post is a research_result in the ORIGIN room (author=operator),
    #    body exactly the frozen projection.
    async with session_factory() as s:
        post = (await s.execute(select(Post).where(Post.id == published["post_id"]))).scalar_one()
    assert post.kind is PostKind.research_result
    assert post.room_id == room_id
    assert post.author == "operator"
    assert post.body == manifest["body"]

    # 6. GET publication: state published, origin_post_id bound.
    r = client.get(f"/api/rooms/{room_id}/research/publications/{publication_id}")
    assert r.status_code == 200, r.text
    assert r.json()["state"] == "published"
    assert r.json()["origin_post_id"] == published["post_id"]


# --- (c) §7.2 idempotency ---------------------------------------------------------


async def test_approve_and_publish_replay_are_idempotent(client: TestClient, session_factory) -> None:
    room_id, launch_id, child_run = await _launched_child(
        client, session_factory, "idem", policy="approved_only"
    )
    artifact_id = await _insert_committed_synthesis(session_factory, child_run_id=child_run)

    key = _key("approve-idem")
    first = client.post(
        f"/api/rooms/{room_id}/research/launches/{launch_id}/publications/approve",
        headers={"Idempotency-Key": key},
        json={"artifact_id": artifact_id},
    )
    assert first.status_code == 200, first.text
    second = client.post(
        f"/api/rooms/{room_id}/research/launches/{launch_id}/publications/approve",
        headers={"Idempotency-Key": key},
        json={"artifact_id": artifact_id},
    )
    assert second.status_code == 200, second.text
    assert second.json()["publication_id"] == first.json()["publication_id"]
    assert second.json()["manifest_sha256"] == first.json()["manifest_sha256"]

    # No second record for (launch, artifact).
    pubs = client.get(f"/api/rooms/{room_id}/research/launches/{launch_id}/publications").json()
    assert len(pubs) == 1

    publication_id = first.json()["publication_id"]
    pkey = _key("publish-idem")
    fp = client.post(
        f"/api/rooms/{room_id}/research/publications/{publication_id}/publish",
        headers={"Idempotency-Key": pkey},
    )
    assert fp.status_code == 200, fp.text
    pp = client.post(
        f"/api/rooms/{room_id}/research/publications/{publication_id}/publish",
        headers={"Idempotency-Key": pkey},
    )
    assert pp.status_code == 200, pp.text
    assert pp.json()["post_id"] == fp.json()["post_id"]

    # Exactly ONE research_result post in the origin room (no duplicate).
    async with session_factory() as s:
        n_posts = (
            await s.execute(
                text("SELECT count(*) FROM posts WHERE room_id = :room AND kind = 'research_result'"),
                {"room": room_id},
            )
        ).scalar_one()
    assert n_posts == 1


# --- (d) 404s + empty reads -------------------------------------------------------


async def test_unknown_publication_is_404(client: TestClient) -> None:
    r = client.get(f"/api/rooms/{uid()}/research/publications/{uid()}")
    assert r.status_code == 404, r.text


async def test_launch_without_publications_is_empty_list(client: TestClient, session_factory) -> None:
    room_id, launch_id, _child_run = await _launched_child(
        client, session_factory, "empty", policy="approved_only"
    )
    r = client.get(f"/api/rooms/{room_id}/research/launches/{launch_id}/publications")
    assert r.status_code == 200, r.text
    assert r.json() == []
