"""T5.6 acceptance (spec §13.1, §15.6, §16.2): citations, quote
verification, async evidence injection, and the claim ledger reads.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).

Acceptance exercised:
  - Quote verification modes: exact, normalized (case/whitespace/ellipsis),
    no-match; the offset map points back into the ORIGINAL text (word-run
    model — NFKC ellipsis expansion handled).
  - Controller wiring: propose_claim with an evidence link stores the
    verification (mode + offsets) on the EvidenceLink.
  - Async evidence injection: the worker processor claims a pending job,
    fetches a REAL local fixture server (live transport, hermetic LLM),
    persists the source version + grant, emits operator.evidence_injected,
    and advances the command receipt to completed.
  - Injection terminal outcomes: fake-mode (no fetcher) -> network_disabled;
    lease expiry is reclaimed without stealing a live lease.
  - Ledger reads (§16.2): GET claims, claim detail, passage, source —
    stable 404 on unknown ids, no existence leak.
"""

from __future__ import annotations

import hashlib
import os
import socket
import threading
import uuid
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from agora.core.policy import Role
from agora.db.models import (
    Activation,
    Agent,
    Claim,
    ClaimVersion,
    CommandReceipt,
    Event,
    EvidenceInjectionJob,
    EvidenceLink,
    Passage,
    Room,
    Run,
    RunMember,
    RunState,
    Source,
    SourceAccessGrant,
    SourceVersion,
)
from agora.db.session import make_engine, make_session_factory
from agora.main import create_app
from agora.offline_guard import allow_fixture_destinations
from agora.services.controller import ActionController
from agora.services.evidence_injection import EvidenceInjectionProcessor
from agora.services.mutations import SYSTEM_STATE_ID, MutationService
from agora.services.quote_verifier import verify_quote
from agora.settings import AgoraSettings, load_settings

pytestmark = [pytest.mark.integration]

TOKEN = "op-" + "k3t9m2p7q1w4e8r5t2y6u0i3o5p9a2s4d6g8h0j2"
HOST = "127.0.0.1:8400"
DB_URL = os.environ.get("AGORA_DATABASE_URL", "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora")


def runid() -> str:
    return uuid.uuid4().hex[:10]


def uid() -> str:
    return str(uuid.uuid4())


def _settings() -> AgoraSettings:
    return AgoraSettings(
        _env_file=None,
        AGORA_ENV="dev",
        AGORA_API_HOST="127.0.0.1",
        AGORA_MODEL_FAKE=True,
        AGORA_MODEL_BASE_URL="http://127.0.0.1:9/v1",
        AGORA_OPERATOR_TOKEN=TOKEN,
        AGORA_DATABASE_URL=DB_URL,
        AGORA_ALLOWED_HOSTS="127.0.0.1:8400",
        AGORA_ALLOWED_ORIGINS="http://127.0.0.1:8400",
    )  # type: ignore[arg-type]


@pytest.fixture(scope="module")
def client():
    app = create_app(_settings())
    with TestClient(app, headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


@pytest.fixture(scope="module")
def engine():
    return make_engine(load_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


# --- quote verification (pure) -----------------------------------------------------


def test_quote_exact_match() -> None:
    v = verify_quote("double-walled", "The reactor design uses a double-walled containment vessel.")
    assert v.mode == "exact_match"
    assert v.verified
    assert v.offsets == (26, 39)


def test_quote_normalized_case_and_whitespace() -> None:
    text = "The reactor design uses a double-walled containment vessel."
    # Differing case + extra whitespace, same word runs -> normalized match.
    v = verify_quote("  CONTAINMENT   vessel  ", text)
    assert v.mode == "normalized_match"
    assert v.verified
    # Offsets point into the ORIGINAL passage text.
    assert v.offsets is not None
    start, end = v.offsets
    assert text[start:end] == "containment vessel"


def test_quote_ellipsis_expands_within_word_run() -> None:
    # NFKC expands the ellipsis character to three dots; the word-run model
    # must still map the match back into the original single-char text.
    text = "wait… what happened"
    v = verify_quote("wait... what happened", text)
    assert v.verified
    assert v.offsets is not None
    start, end = v.offsets
    assert text[start:end].startswith("wait")
    assert "what happened" in text[start:end]


def test_quote_no_match() -> None:
    v = verify_quote("triple-plated hull", "The reactor design uses a double-walled containment vessel.")
    assert v.mode == "not_found"
    assert not v.verified
    assert v.offsets is None


def test_quote_none_is_not_a_citation() -> None:
    # A link without a quote carries nothing to verify — not verified, no
    # offsets, never an error.
    v = verify_quote(None, "The reactor design uses a double-walled containment vessel.")
    assert not v.verified


# --- controller wiring: verification lands on the evidence link ---------------------


async def test_propose_claim_stores_verification(session_factory) -> None:
    body = "The reactor design uses a double-walled containment vessel."
    h = hashlib.sha256(body.encode()).hexdigest()
    room_id = uid()
    run_id = uid()
    agent_id = uid()
    activation_id = uid()
    pid = uid()
    async with session_factory() as session:
        await session.execute(
            text(
                "INSERT INTO system_state (id, scheduling_hold, kill_generation, "
                "thermal_hold, config_version, created_at) VALUES "
                "(:id, false, 0, false, 1, now()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": SYSTEM_STATE_ID},
        )
        room = Room(id=room_id, title="t56-verify", mode="research")
        session.add(room)
        await session.flush()
        session.add(
            Agent(id=agent_id, handle=f"t56-{runid()}", display_name="t56", default_role="investigator")
        )
        run = Run(
            id=run_id,
            room_id=room_id,
            state=RunState.active,
            phase="INDEPENDENT",
            phase_generation=1,
            config_snapshot={"mode": "research"},
            budget={"max": 50_000},
            spent={},
            reserved={},
        )
        session.add(run)
        await session.flush()
        session.add(RunMember(id=uid(), run_id=run_id, agent_id=agent_id, frozen_role="investigator"))
        await session.flush()
        session.add(
            Activation(
                id=activation_id,
                run_id=run_id,
                room_id=room_id,
                agent_id=agent_id,
                epoch=room.control_epoch,
                phase_generation=1,
                state="running",
            )
        )
        src = Source(id=uid(), canonical_url=f"https://example.org/verify-{runid()}", domain="example.org")
        session.add(src)
        await session.flush()
        sv_id = uid()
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
        session.add(
            SourceAccessGrant(
                id=uid(),
                source_version_id=sv_id,
                room_id=room_id,
                run_id=run_id,
                scope="run",
                owner_agent_id=agent_id,
                granted_by="operator",
            )
        )
        await session.commit()

    c = ActionController(
        room_id=room_id,
        run_id=run_id,
        activation_id=activation_id,
        agent_id=agent_id,
        role=Role.investigator,
        phase="INDEPENDENT",
        decision_number=1,
        mutation_service=MutationService(session_factory),
        session_factory=session_factory,
    )
    batch = {
        "schema_version": 1,
        "summary": "t56 verify",
        "actions": [
            {
                "type": "propose_claim",
                "statement": "The double-wall design reduces failure risk.",
                "confidence": "medium",
                "evidence": [{"passage_id": pid, "relation": "supports", "quote": "double-walled"}],
            }
        ],
    }
    ex = await c.execute_batch(batch)
    assert ex.verdict.structural, ex.verdict
    assert ex.outcomes[0].state == "accepted", ex.outcomes

    async with session_factory() as session:
        link = (
            (
                await session.execute(
                    select(EvidenceLink)
                    .join(Claim, Claim.id == EvidenceLink.claim_id)
                    .where(Claim.room_id == room_id)
                )
            )
            .scalars()
            .first()
        )
        assert link is not None
        ver = link.verification
        assert ver["verified"] is True
        assert ver["mode"] in ("exact_match", "normalized_match")
        assert ver["offsets"] == [26, 39]


# --- async evidence injection: the worker processor ---------------------------------


def _html(marker: str) -> str:
    body = "<p>The reactor design uses a double-walled containment vessel.</p>"
    return f"<html><head><title>T5.6 {marker}</title></head><body>{body}</body></html>"


async def _purge_foreign_inflight(session_factory, room_id: str) -> None:
    """The processor claims pending jobs across the WHOLE (shared dev) DB;
    drop in-flight jobs from other rooms so run_pass() sees exactly ours."""
    from sqlalchemy import delete as _delete

    async with session_factory() as session:
        await session.execute(
            _delete(EvidenceInjectionJob).where(
                EvidenceInjectionJob.room_id != room_id,
                EvidenceInjectionJob.state.in_(["pending", "processing"]),
            )
        )
        await session.commit()


def _serve(html: str) -> tuple[str, int]:
    """A dual-stack local server serving one HTML document. Returns (url, port)."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            data = html.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, fmt: str, *args: Any) -> None:  # type: ignore[override]
            pass

    class DualStack(HTTPServer):
        # `localhost` resolves to ::1 first on this host; bind v6 any so both
        # the ::1 and 127.0.0.1 records are reachable.
        address_family = socket.AF_INET6

        def server_bind(self) -> None:  # noqa: D102
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
            super().server_bind()

    httpd = DualStack(("::", 0), Handler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    # Fresh URL per run: evidence dedups on the requested canonical URL.
    return f"http://localhost:{port}/injected-{uuid.uuid4().hex}", port


async def test_injection_end_to_end_live_fetch(session_factory) -> None:
    from agora.tools.transport import HardenedFetcher

    settings = _settings()
    url, port = _serve(_html("LIVE"))
    live = settings.model_copy(update={"AGORA_FETCH_ALLOW_LOCAL_FIXTURES": True, "AGORA_MODEL_FAKE": False})
    fetcher = HardenedFetcher.from_settings(live)

    room_id = uid()
    job_ref = uid()
    key = f"t56inj-{runid()}"
    async with session_factory() as session:
        session.add(Room(id=room_id, title="t56-inject", mode="research", status="running"))
        await session.commit()
    async with session_factory() as session:
        session.add(
            EvidenceInjectionJob(
                id=job_ref,
                room_id=room_id,
                run_id=None,
                idempotency_key=key,
                url=url,
                state="pending",
            )
        )
        session.add(
            CommandReceipt(
                id=uid(),
                authenticated_scope="t56",
                idempotency_key=key,
                request_hash="0" * 64,
                command_kind="room.inject-evidence",
                state="accepted",
                original_response={"job_ref": job_ref},
                job_ref=job_ref,
            )
        )
        await session.commit()

    proc = EvidenceInjectionProcessor(session_factory, fetcher=fetcher)
    await _purge_foreign_inflight(session_factory, room_id)
    # The offline guard checks the RESOLVED host; authorize both loopback
    # forms for this port.
    with allow_fixture_destinations(port, host="127.0.0.1"), allow_fixture_destinations(port, host="::1"):
        rep = await proc.run_pass()
    assert rep.processed == 1, rep
    assert rep.completed == 1, rep

    async with session_factory() as session:
        job = (
            await session.execute(select(EvidenceInjectionJob).where(EvidenceInjectionJob.id == job_ref))
        ).scalar_one()
        assert job.state == "completed"
        assert job.outcome == "ok"
        assert job.source_version_id is not None
        assert job.grant_id is not None
        assert job.passage_count >= 1
        receipt = (
            await session.execute(select(CommandReceipt).where(CommandReceipt.idempotency_key == key))
        ).scalar_one()
        assert receipt.state == "completed"
        # The completion event carries the version + grant (§7.5).
        ev = (
            await session.execute(
                select(Event).where(
                    Event.room_id == room_id, Event.event_type == "operator.evidence_injected"
                )
            )
        ).scalar_one()
        assert ev.payload["source_version_id"] == job.source_version_id
        assert ev.payload["grant_id"] == job.grant_id


async def test_injection_fake_mode_network_disabled(session_factory) -> None:
    room_id = uid()
    job_ref = uid()
    key = f"t56fake-{runid()}"
    async with session_factory() as session:
        session.add(Room(id=room_id, title="t56-fake", mode="research", status="running"))
        await session.commit()
    async with session_factory() as session:
        session.add(
            EvidenceInjectionJob(
                id=job_ref,
                room_id=room_id,
                run_id=None,
                idempotency_key=key,
                url="https://example.org/x",
                state="pending",
            )
        )
        await session.commit()
    proc = EvidenceInjectionProcessor(session_factory, fetcher=None)
    await _purge_foreign_inflight(session_factory, room_id)
    rep = await proc.run_pass()
    assert rep.processed == 1 and rep.failed == 1, rep
    async with session_factory() as session:
        job = (
            await session.execute(select(EvidenceInjectionJob).where(EvidenceInjectionJob.id == job_ref))
        ).scalar_one()
        assert job.state == "failed"
        assert job.outcome == "network_disabled"


async def test_injection_lease_reclaim_respects_live_lease(session_factory) -> None:
    room_id = uid()
    stale = uid()
    live = uid()
    now = datetime.now(UTC)
    async with session_factory() as session:
        session.add(Room(id=room_id, title="t56-lease", mode="research", status="running"))
        await session.commit()
    async with session_factory() as session:
        session.add(
            EvidenceInjectionJob(
                id=stale,
                room_id=room_id,
                idempotency_key=f"t56stale-{runid()}",
                url="https://example.org/stale",
                state="processing",
                lease_expires_at=now - timedelta(seconds=1),
            )
        )
        session.add(
            EvidenceInjectionJob(
                id=live,
                room_id=room_id,
                idempotency_key=f"t56live-{runid()}",
                url="https://example.org/live",
                state="processing",
                lease_expires_at=now + timedelta(seconds=300),
            )
        )
        await session.commit()
    proc = EvidenceInjectionProcessor(session_factory, fetcher=None)
    reclaimed = await proc.reclaim_expired()
    assert reclaimed == 1, reclaimed
    async with session_factory() as session:
        stale_job = (
            await session.execute(select(EvidenceInjectionJob).where(EvidenceInjectionJob.id == stale))
        ).scalar_one()
        live_job = (
            await session.execute(select(EvidenceInjectionJob).where(EvidenceInjectionJob.id == live))
        ).scalar_one()
        assert stale_job.state == "pending"
        assert stale_job.lease_expires_at is None
        # The live lease was NOT stolen.
        assert live_job.state == "processing"
        assert live_job.lease_expires_at is not None


# --- ledger reads (§16.2) ------------------------------------------------------------


def _running_room(client: TestClient) -> str:
    pv = _profile(client)
    agents = _agents(client, pv)
    r = client.post(
        "/api/rooms",
        headers={"Idempotency-Key": f"t56r-{runid()}"},
        json={
            "title": f"t56-ledger-{runid()}",
            "topic": "t56",
            "mode": "research",
            "members": [
                {"agent_id": a["id"], "role": role}
                for a, role in zip(agents, ("investigator", "auditor", "synthesizer"), strict=True)
            ],
        },
    )
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


def _profile(client: TestClient) -> str:
    r = client.post(
        "/api/model-profiles",
        headers={"Idempotency-Key": f"t56p-{runid()}"},
        json={
            "name": f"prof-{runid()}",
            "endpoint": "http://127.0.0.1:8090/v1",
            "model_id": "qwen3.8-27b-code",
            "temperature": 0.4,
            "top_p": 1.0,
            "input_limit": 131072,
            "output_limit": 8192,
            "output_mode": "chat",
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["current_version_id"]


def _agents(client: TestClient, pv: str) -> list[dict]:
    out = []
    for role in ("investigator", "auditor", "synthesizer"):
        r = client.post(
            "/api/agents",
            headers={"Idempotency-Key": f"t56a-{runid()}"},
            json={
                "handle": f"ag-{runid()}",
                "display_name": "T5.6 Agent",
                "default_role": role,
                "profile_version_id": pv,
                "instructions": "You are a research agent.",
                "tool_permissions": {"read": True, "search": True},
            },
        )
        assert r.status_code == 201, r.text
        out.append(r.json())
    return out


def test_ledger_unknown_room_404(client: TestClient) -> None:
    r = client.get(f"/api/rooms/{uuid.uuid4().hex}/claims")
    assert r.status_code == 404, r.text
    assert r.json()["code"] == "not_found"


def test_ledger_claims_empty_then_detail_404(client: TestClient) -> None:
    room = _running_room(client)
    r = client.get(f"/api/rooms/{room}/claims")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["room_id"] == room
    assert body["items"] == []
    assert body["has_more"] is False
    # Unknown claim / passage / source -> stable 404 (no existence leak).
    assert client.get(f"/api/claims/{uuid.uuid4().hex}").status_code == 404
    assert client.get(f"/api/passages/{uuid.uuid4().hex}").status_code == 404
    assert client.get(f"/api/sources/{uuid.uuid4().hex}").status_code == 404


async def _seed_ledger(session_factory, room: str) -> tuple[str, str, str, str, str]:
    """Seed a run + source + version + passage + grant + claim. Returns
    (src_id, sv_id, pid, cid, run_id)."""
    h = hashlib.sha256(b"t56-ledger").hexdigest()
    body = "The reactor design uses a double-walled containment vessel."
    slug = runid()
    src_id, sv_id, pid, cid = uid(), uid(), uid(), uid()
    run_id = uid()
    async with session_factory() as session:
        session.add(
            Run(
                id=run_id,
                room_id=room,
                state=RunState.active,
                phase="INDEPENDENT",
                config_snapshot={},
                budget={"max_tokens": 50_000},
                spent={},
                reserved={},
            )
        )
        await session.flush()
        session.add(
            Source(
                id=src_id,
                canonical_url=f"https://example.org/ledger-{slug}",
                domain="example.org",
                display_title="T5.6 Ledger Doc",
            )
        )
        session.add(
            SourceVersion(
                id=sv_id,
                source_id=src_id,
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
        # Room-scoped (team-shared) grant so the passage is readable through
        # the principal path; NULL owner_agent_id = shared.
        session.add(
            SourceAccessGrant(
                id=uid(),
                source_version_id=sv_id,
                room_id=room,
                run_id=run_id,
                scope="room",
                owner_agent_id=None,
                granted_by="operator",
            )
        )
        session.add(Claim(id=cid, room_id=room, run_id=run_id, author="agent-x", current_version="v1"))
        session.add(
            ClaimVersion(
                id=uid(),
                claim_id=cid,
                version="v1",
                statement="The double-wall design reduces failure risk.",
                confidence="medium",
                computed_status="proposed",
            )
        )
        await session.commit()
    return src_id, sv_id, pid, cid, run_id


async def test_ledger_routes_return_ledger_for_seeded_claim(client: TestClient, session_factory) -> None:
    room = _running_room(client)
    body = "The reactor design uses a double-walled containment vessel."
    src_id, sv_id, pid, cid, _run_id = await _seed_ledger(session_factory, room)

    # claims list shows the seeded claim.
    r = client.get(f"/api/rooms/{room}/claims")
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert any(i["id"] == cid for i in items), items
    # claim detail carries versions + empty evidence/objections.
    r = client.get(f"/api/claims/{cid}")
    assert r.status_code == 200, r.text
    detail = r.json()
    assert detail["id"] == cid
    assert detail["current_version"] == "v1"
    assert detail["versions"][0]["statement"].startswith("The double-wall design")
    assert detail["evidence"] == []
    # source carries its version; the passage provenance matches it.
    r = client.get(f"/api/sources/{src_id}")
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["canonical_url"].startswith("https://example.org/ledger-")
    assert s["versions"][0]["id"] == sv_id
    r = client.get(f"/api/passages/{pid}")
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["text"] == body
    assert p["prev_id"] is None and p["next_id"] is None
    assert p["provenance"]["url"] == s["canonical_url"]
