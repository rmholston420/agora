"""SOC-11 11d acceptance (spec §21.5 family extension): the FORUM capability
family is a first-class, FAIL-CLOSED member of the §21.5 gate.

Live (TestClient + dev Postgres on 127.0.0.1:5435, integration marker):
  - The dispatch gate is FAMILY-SCOPED: a research report does NOT unblock a
    forum dispatch and vice versa (the two grammars are distinct wire
    schemas; cross-authorization is the fidelity defect class §21.5 exists
    to prevent).
  - A profile version with a usable RESEARCH report but NO forum report is
    fail-closed for family="forum" (the activation would stop
    ``capability_blocked`` before any inference).
  - A usable forum report unblocks the forum gate AND the forum report's
    SELECTED mode is what a forum dispatch reads (family-scoped mode read).
  - The report's family is persisted and surfaced on read (both the profile
    ``latest_capability_report`` and the direct report read).
  - POST ``/capability-test?family=forum`` returns 202 with the family in
    the body and stores ``family`` on the job row; the research default keeps
    the historical bodyless receipt hash (round-of-record byte-identical);
    an unknown family is a stable 422.
"""

from __future__ import annotations

import os
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from agora.api import common
from agora.db.models import CapabilityReport, CapabilityTestJob, ModelProfile, ModelProfileVersion
from agora.db.session import make_engine, make_session_factory
from agora.main import create_app
from agora.runtime import workflow as wf
from agora.settings import AgoraSettings, load_settings

pytestmark = [pytest.mark.integration]

TOKEN = "op-2x8k4m9p2q7w5e3r1t6y4u8o3i9a5s2d7g1h6j4k8m3"
HOST = "127.0.0.1:8400"
DB_URL = os.environ.get("AGORA_DATABASE_URL", "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora")


def runid() -> str:
    return uuid.uuid4().hex[:10]


def uid() -> str:
    return str(uuid.uuid4())


def _settings(**over: Any) -> AgoraSettings:
    base: dict[str, Any] = dict(
        _env_file=None,
        AGORA_ENV="dev",
        AGORA_API_HOST="127.0.0.1",
        AGORA_MODEL_FAKE=True,
        AGORA_MODEL_BASE_URL="http://127.0.0.1:9/v1",
        AGORA_OPERATOR_TOKEN=TOKEN,
        AGORA_DATABASE_URL=DB_URL,
        AGORA_ALLOWED_HOSTS="127.0.0.1:8400",
        AGORA_ALLOWED_ORIGINS="http://127.0.0.1:8400",
    )
    base.update(over)
    return AgoraSettings(**base)  # type: ignore[arg-type]


@pytest.fixture(scope="module")
def client():
    app = create_app(_settings())
    with TestClient(app, headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


@pytest.fixture(scope="module")
def engine():
    return make_engine(load_settings())


@pytest.fixture(scope="module", autouse=True)
def live_gate_settings():
    """The §21.5 gate under test is the LIVE gate: fake mode admits
    everything by definition, so the workflow config the gate functions read
    must be live-mode (the t71 gate test uses the same pattern)."""
    old = wf._config.get("settings")
    wf._config["settings"] = _settings(AGORA_MODEL_FAKE=False, AGORA_MODEL_BASE_URL="http://127.0.0.1:9/v1")
    yield
    if old is None:
        wf._config.pop("settings", None)
    else:
        wf._config["settings"] = old


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


async def _seed_profile(session_factory, name: str) -> tuple[str, str]:
    pid, vid = uid(), uid()
    async with session_factory() as session:
        prof = ModelProfile(id=pid, name=name)
        session.add(prof)
        await session.flush()
        session.add(
            ModelProfileVersion(
                id=vid,
                profile_id=pid,
                version="1",
                endpoint="http://127.0.0.1:9/v1",
                model_id="fake-model",
                temperature=0.4,
                top_p=1.0,
                input_limit=32000,
                output_limit=2048,
                output_mode="chat",
                fingerprint=f"familyfp{runid()}",
            )
        )
        await session.flush()
        prof.current_version = vid
        await session.commit()
    return pid, vid


async def _seed_report(
    session_factory,
    *,
    profile_version_id: str,
    family: str,
    usable: bool,
    selected_mode: str | None,
) -> str:
    rid = uid()
    async with session_factory() as session:
        session.add(
            CapabilityReport(
                id=rid,
                profile_version_id=profile_version_id,
                server_fingerprint="s",
                runtime_fingerprint="r",
                suite_version="t7.1/1",
                test_results={"usable": usable, "family": family},
                selected_mode=selected_mode,
                usable=usable,
                family=family,
            )
        )
        await session.commit()
    return rid


async def _gate(session_factory, profile_version_id: str, family: str) -> bool:
    async with session_factory() as session:
        return await wf._profile_capability_ok(session, profile_version_id, family=family)


async def _mode(session_factory, profile_version_id: str, family: str) -> str | None:
    async with session_factory() as session:
        return await wf._profile_selected_mode(session, profile_version_id, family=family)


# --- family-scoped gate (fail-closed) ----------------------------------------


async def test_forum_gate_fail_closed_without_forum_report(session_factory) -> None:
    """A profile version with a usable RESEARCH report but no forum report is
    OPEN for research and CLOSED for forum — the forum dispatch would stop
    ``capability_blocked`` before any inference."""

    async def _run() -> None:
        _pid, vid = await _seed_profile(session_factory, f"capfam-{runid()}")
        # Research usable report (the historical shape; family defaults to
        # research) + a forum row that is NOT yet present.
        await _seed_report(
            session_factory,
            profile_version_id=vid,
            family="research",
            usable=True,
            selected_mode="prompted",
        )
        assert await _gate(session_factory, vid, "research") is True
        assert await _gate(session_factory, vid, "forum") is False, (
            "a research report must NOT authorize a forum dispatch"
        )
        # The mode read is scoped the same way: no forum report -> None.
        assert await _mode(session_factory, vid, "forum") is None
        assert await _mode(session_factory, vid, "research") == "prompted"

    await _run()


async def test_forum_report_unblocks_forum_gate_only(session_factory) -> None:
    """A usable forum report opens the forum gate and its SELECTED mode is
    what a forum dispatch reads — the research gate/mode are untouched."""

    async def _run() -> None:
        _pid, vid = await _seed_profile(session_factory, f"capfam2-{runid()}")
        await _seed_report(
            session_factory,
            profile_version_id=vid,
            family="research",
            usable=True,
            selected_mode="json_object",
        )
        # Before the forum report: forum closed.
        assert await _gate(session_factory, vid, "forum") is False
        await _seed_report(
            session_factory,
            profile_version_id=vid,
            family="forum",
            usable=True,
            selected_mode="prompted",
        )
        # After: forum open; each family reads ITS OWN selected mode.
        assert await _gate(session_factory, vid, "forum") is True
        assert await _gate(session_factory, vid, "research") is True
        assert await _mode(session_factory, vid, "forum") == "prompted"
        assert await _mode(session_factory, vid, "research") == "json_object"

    await _run()


async def test_unusable_forum_report_still_blocks(session_factory) -> None:
    """An UNUSABLE forum report is no different from none — the forum gate
    stays closed (the research report is irrelevant)."""

    async def _run() -> None:
        _pid, vid = await _seed_profile(session_factory, f"capfam3-{runid()}")
        await _seed_report(
            session_factory,
            profile_version_id=vid,
            family="research",
            usable=True,
            selected_mode="prompted",
        )
        await _seed_report(
            session_factory,
            profile_version_id=vid,
            family="forum",
            usable=False,
            selected_mode=None,
        )
        assert await _gate(session_factory, vid, "forum") is False
        assert await _gate(session_factory, vid, "research") is True

    await _run()


# --- family persisted + surfaced on read ---------------------------------------


async def test_report_family_persisted_and_surfaced(session_factory, client: TestClient) -> None:
    """The family column round-trips through the DB and appears on both read
    surfaces (the direct report read and the profile's latest report)."""

    report_id = ""
    pid = ""

    async def _run() -> None:
        nonlocal report_id, pid
        pid, vid = await _seed_profile(session_factory, f"capfam4-{runid()}")
        report_id = await _seed_report(
            session_factory,
            profile_version_id=vid,
            family="forum",
            usable=True,
            selected_mode="prompted",
        )
        async with session_factory() as session:
            row = (
                await session.execute(select(CapabilityReport).where(CapabilityReport.id == report_id))
            ).scalar_one()
            assert row.family == "forum"

    await _run()
    r = client.get(f"/api/capability-reports/{report_id}")
    assert r.status_code == 200, r.text
    assert r.json()["family"] == "forum"
    r = client.get(f"/api/model-profiles/{pid}")
    assert r.status_code == 200, r.text
    assert r.json()["latest_capability_report"]["family"] == "forum"


# --- route: ?family=forum job row + research default + unknown family ----------


async def test_capability_test_forum_family_on_job_row(client: TestClient, session_factory) -> None:
    """POST ?family=forum returns 202 with the family in the body and stores
    it on the durable job row (the processor later runs the forum suite)."""

    pid = _profile_id(client)
    key = f"t11d-fam-{runid()}"
    r = client.post(
        f"/api/model-profiles/{pid}/capability-test?family=forum",
        headers={"Idempotency-Key": key},
    )
    assert r.status_code == 202, r.text
    body = r.json()
    assert body["family"] == "forum"
    job_id = body["job_ref"]

    async def _check() -> str:
        async with session_factory() as session:
            job = (
                await session.execute(select(CapabilityTestJob).where(CapabilityTestJob.id == job_id))
            ).scalar_one()
            return job.family

    assert await _check() == "forum"
    # Replay: byte-identical 202 body (the family is part of the request
    # identity for the non-default family).
    second = client.post(
        f"/api/model-profiles/{pid}/capability-test?family=forum",
        headers={"Idempotency-Key": key},
    )
    assert second.status_code == 202
    assert second.json() == body
    # Tidy the shared dev DB: drop the pending job so a worker pass never
    # claims it.
    await _delete_job(session_factory, job_id)


async def test_capability_test_research_default_keeps_bodyless_hash(
    client: TestClient, session_factory
) -> None:
    """The research default (no ?family param) keeps the historical bodyless
    receipt hash — every existing research receipt/replay is byte-identical
    (round of record)."""

    pid = _profile_id(client)
    key = f"t11d-def-{runid()}"
    r = client.post(f"/api/model-profiles/{pid}/capability-test", headers={"Idempotency-Key": key})
    assert r.status_code == 202, r.text
    body = r.json()
    assert body["family"] == "research"
    job_id = body["job_ref"]

    async def _check() -> tuple[str, str]:
        async with session_factory() as session:
            job = (
                await session.execute(select(CapabilityTestJob).where(CapabilityTestJob.id == job_id))
            ).scalar_one()
            return job.family, common.canonical_json_hash({})

    fam, bodyless_hash = await _check()
    assert fam == "research"
    assert await _receipt_hash(session_factory, key) == bodyless_hash
    await _delete_job(session_factory, job_id)


def test_capability_test_unknown_family_422(client: TestClient) -> None:
    pid = _profile_id(client)
    r = client.post(
        f"/api/model-profiles/{pid}/capability-test?family=bogus",
        headers={"Idempotency-Key": f"t11d-unk-{runid()}"},
    )
    assert r.status_code == 422, r.text


def _profile_id(client: TestClient) -> str:
    r = client.post(
        "/api/model-profiles",
        headers={"Idempotency-Key": f"t11d-p-{runid()}"},
        json={
            "name": f"capfam-{runid()}",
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
    return r.json()["id"]


async def _delete_job(session_factory, job_id: str) -> None:
    async with session_factory() as session:
        await session.execute(delete(CapabilityTestJob).where(CapabilityTestJob.id == job_id))
        await session.commit()


async def _receipt_hash(session_factory, key: str) -> str:
    from agora.db.models import CommandReceipt

    async with session_factory() as session:
        receipt = (
            await session.execute(select(CommandReceipt).where(CommandReceipt.idempotency_key == key))
        ).scalar_one()
        return receipt.request_hash
