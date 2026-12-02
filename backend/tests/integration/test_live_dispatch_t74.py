"""T7.4 acceptance (spec §21.5, P7 live-dispatch wiring).

The live gateway's zero-arg capability tripwire was a hardcoded ``lambda: False``
(pre-P7 placeholder). P7 wires it to the deployment-level capability check
(``_endpoint_capability_demonstrated``): open only when a profile version
targeting the live endpoint has a USABLE capability report. The precise
per-profile-version gate (``workflow._profile_capability_ok``) is unchanged and
still runs on every activation.

* ``_make_gateway`` (live mode) honors the injected tripwire: True -> dispatch
  path reachable; False -> capability-blocked raise (no dispatch).
* ``_make_gateway`` (fake mode) ignores the tripwire and returns the fake gateway.
* ``_endpoint_capability_demonstrated``: existence of ANY usable report on the
  endpoint -> True; none usable -> False; a newer failing probe on a sibling
  version does NOT close the deployment; endpoint-scoped (a usable report on a
  DIFFERENT endpoint does not open this endpoint's tripwire).

Integration (real Postgres on 127.0.0.1:5435). No network: the gateway's
dispatch path is proven via the stub/closed-loopback URL as in test_gateway.
"""

from __future__ import annotations

import os
import uuid

import pytest
from sqlalchemy import delete, select

from agora.core.errors import DomainError, ErrorCode
from agora.db.models import CapabilityReport, ModelProfile, ModelProfileVersion
from agora.db.session import make_engine, make_session_factory
from agora.llm.gateway import ModelRequest
from agora.runtime.worker import _endpoint_capability_demonstrated, _make_gateway
from agora.settings import AgoraSettings, load_settings

pytestmark = [pytest.mark.integration]

DB_URL = os.environ.get("AGORA_DATABASE_URL", "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora")
TOKEN = "op-2x8k4m9p2q7w5e3r1t6y4u8o3i9a5s2d7g1h6j4k8m3"


def _settings(endpoint: str = "http://127.0.0.1:8090/v1", *, fake: bool = False) -> AgoraSettings:
    return AgoraSettings(  # type: ignore[arg-type]
        _env_file=None,
        AGORA_ENV="dev",
        AGORA_API_HOST="127.0.0.1",
        AGORA_MODEL_FAKE=fake,
        AGORA_MODEL_BASE_URL=endpoint,
        AGORA_OPERATOR_TOKEN=TOKEN,
        AGORA_DATABASE_URL=DB_URL,
        AGORA_ALLOWED_HOSTS="127.0.0.1:8400",
        AGORA_ALLOWED_ORIGINS="http://127.0.0.1:8400",
    )


@pytest.fixture()
async def sf():
    engine = make_engine(load_settings())
    factory = make_session_factory(engine)
    yield factory
    await engine.dispose()


def _req(key: str) -> ModelRequest:
    return ModelRequest(
        logical_key=key,
        profile_model="qwen3.8-27b-code",
        messages=[{"role": "user", "content": "hi"}],
    )


def _seed_version_id() -> str:
    return str(uuid.uuid4())


async def _seed(factory, *, version_id: str, endpoint: str, usable: bool) -> None:
    pid = str(uuid.uuid4())
    async with factory() as session:
        session.add(ModelProfile(id=pid, name=f"t74-{pid[:8]}"))
        await session.flush()
        session.add(
            ModelProfileVersion(
                id=version_id,
                profile_id=pid,
                version="1",
                endpoint=endpoint,
                model_id="qwen3.8-27b-code",
                input_limit=150000,
                output_limit=8000,
                output_mode="chat",
                fingerprint="fp-test",
            )
        )
        await session.flush()
        session.add(
            CapabilityReport(
                id=str(uuid.uuid4()),
                profile_version_id=version_id,
                server_fingerprint="srv-test",
                runtime_fingerprint="rt-test",
                suite_version="t7.4-test",
                test_results={"structural": "20/20"},
                selected_mode="prompted",
                usable=usable,
            )
        )
        await session.commit()


async def _cleanup(factory, *, version_id: str) -> None:
    async with factory() as session:
        await session.execute(
            delete(CapabilityReport).where(CapabilityReport.profile_version_id == version_id)
        )
        prof = (
            await session.execute(
                select(ModelProfileVersion.profile_id).where(ModelProfileVersion.id == version_id)
            )
        ).scalar_one_or_none()
        await session.execute(delete(ModelProfileVersion).where(ModelProfileVersion.id == version_id))
        if prof is not None:
            await session.execute(delete(ModelProfile).where(ModelProfile.id == prof))
        await session.commit()


# --- _make_gateway tripwire wiring -------------------------------------------


async def test_make_gateway_live_tripwire_blocks_by_default():
    gw = _make_gateway(_settings(), live_capability_ok=False)
    with pytest.raises(DomainError) as ei:
        await gw.complete(_req("k"))
    assert ei.value.code == ErrorCode.model_error
    assert "capability-blocked" in ei.value.message


async def test_make_gateway_live_tripwire_open_reaches_dispatch():
    # Open tripwire: the gate does NOT block, so the dispatch path is reached.
    # Closed loopback port 1 -> http_error outcome, NOT a capability raise.
    gw = _make_gateway(_settings(endpoint="http://127.0.0.1:1/v1"), live_capability_ok=True)
    result = await gw.complete(_req("k"))
    assert result.outcome.value == "http_error"


async def test_make_gateway_fake_mode_ignores_tripwire():
    # Fake mode always returns the fake gateway regardless of the tripwire.
    gw = _make_gateway(_settings(fake=True), live_capability_ok=False)
    result = await gw.complete(_req("k"))
    assert gw.name != "live"
    # The fake gateway answers (never raises capability-blocked).
    assert result.outcome.value in ("ok", "http_error")


# --- _endpoint_capability_demonstrated ---------------------------------------


async def test_endpoint_capability_true_when_usable_report(sf):
    vid = _seed_version_id()
    ep = "http://127.0.0.1:8090/v1"
    try:
        await _seed(sf, version_id=vid, endpoint=ep, usable=True)
        assert await _endpoint_capability_demonstrated(sf, _settings(endpoint=ep)) is True
    finally:
        await _cleanup(sf, version_id=vid)


async def test_endpoint_capability_false_when_unusable_only(sf):
    # Unique endpoint: only an unusable report exists there -> False.
    vid = _seed_version_id()
    ep = f"http://127.0.0.1:{10000 + int(uuid.uuid4().int % 5000)}/v1"
    try:
        await _seed(sf, version_id=vid, endpoint=ep, usable=False)
        assert await _endpoint_capability_demonstrated(sf, _settings(endpoint=ep)) is False
    finally:
        await _cleanup(sf, version_id=vid)


async def test_endpoint_capability_false_when_no_report(sf):
    # A fresh unique endpoint with no seeded version/report -> False.
    endpoint = f"http://127.0.0.1:{10000 + int(uuid.uuid4().int % 5000)}/v1"
    assert await _endpoint_capability_demonstrated(sf, _settings(endpoint=endpoint)) is False


async def test_endpoint_capability_newer_failed_probe_does_not_close(sf):
    # Regression (T7.4 boot incident): a sibling version probed LATER with a
    # failing report must not close the deployment tripwire while another
    # version on the same endpoint demonstrated capability.
    ep = f"http://127.0.0.1:{10000 + int(uuid.uuid4().int % 5000)}/v1"
    usable_vid = _seed_version_id()
    failed_vid = _seed_version_id()
    try:
        await _seed(sf, version_id=usable_vid, endpoint=ep, usable=True)
        # The later, failing sibling probe.
        await _seed(sf, version_id=failed_vid, endpoint=ep, usable=False)
        assert await _endpoint_capability_demonstrated(sf, _settings(endpoint=ep)) is True
    finally:
        await _cleanup(sf, version_id=usable_vid)
        await _cleanup(sf, version_id=failed_vid)


async def test_endpoint_capability_is_endpoint_scoped(sf):
    # A usable report on endpoint A must NOT open endpoint B's tripwire.
    vid = _seed_version_id()
    ep = "http://127.0.0.1:8090/v1"
    try:
        await _seed(sf, version_id=vid, endpoint=ep, usable=True)
        other = f"http://127.0.0.1:{10000 + int(uuid.uuid4().int % 5000)}/v1"
        assert await _endpoint_capability_demonstrated(sf, _settings(endpoint=other)) is False
        assert await _endpoint_capability_demonstrated(sf, _settings(endpoint=ep)) is True
    finally:
        await _cleanup(sf, version_id=vid)
