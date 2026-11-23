"""P9.6 / ADR-0041 — external-agent adapters: pure dispatch-target logic.

Unit tests (no DB, no HTTP). ``dispatch_target`` is the PURE resolver that
decides which physical endpoint an activation's model calls go to, and
``endpoint_in_trust_domain`` is the SEC-4 trust check applied at profile
create/PATCH and re-applied at dispatch.
"""

from __future__ import annotations

import pytest

from agora.llm.gateway import LiveGateway
from agora.runtime.workflow import dispatch_target
from agora.settings import AgoraSettings, endpoint_in_trust_domain

DEFAULT = "http://127.0.0.1:8090/v1"


def _settings(*, base: str = DEFAULT, trusted: str = "") -> AgoraSettings:
    return AgoraSettings(  # type: ignore[call-arg]
        _env_file=None,
        AGORA_OPERATOR_TOKEN="test-token",
        AGORA_MODEL_FAKE=False,
        AGORA_MODEL_BASE_URL=base,
        AGORA_MODEL_API_KEY="EMPTY",
        AGORA_TRUSTED_LOCAL_HOSTS=trusted,
        AGORA_ALLOWED_HOSTS="127.0.0.1:8400",
        AGORA_ALLOWED_ORIGINS="http://127.0.0.1:8400",
    )


# --- endpoint_in_trust_domain -------------------------------------------------


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://127.0.0.1:8090/v1",  # loopback
        "http://localhost:9000/v1",  # loopback name
        "http://[::1]:8090/v1",  # loopback IPv6
        "https://127.0.0.1:8443/v1",  # loopback https
    ],
)
def test_trust_domain_admits_loopback(endpoint: str) -> None:
    assert endpoint_in_trust_domain(_settings(), endpoint) is True


def test_trust_domain_admits_operator_trusted_host() -> None:
    s = _settings(trusted="my-runtime,other")
    assert endpoint_in_trust_domain(s, "http://my-runtime:9000/v1") is True
    assert endpoint_in_trust_domain(s, "http://other:1234") is True


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://api.openai.com/v1",  # public host = cloud fallback (§10.6)
        "http://10.0.0.5:9000/v1",  # private LAN, not loopback/trusted
        "http://192.168.0.1/v1",  # private LAN
        "ftp://127.0.0.1:8090/v1",  # wrong scheme
        "127.0.0.1:8090/v1",  # no scheme
        "",  # empty
    ],
)
def test_trust_domain_rejects_outside_domain(endpoint: str) -> None:
    assert endpoint_in_trust_domain(_settings(trusted="unrelated"), endpoint) is False


# --- dispatch_target (PURE resolver) -----------------------------------------


def test_default_endpoint_keeps_shared_gateway() -> None:
    gw, endpoint, untrusted = dispatch_target(DEFAULT, _settings())
    assert gw is None  # caller keeps its boot-time gateway
    assert endpoint == DEFAULT.rstrip("/")
    assert untrusted is False


def test_default_endpoint_matches_with_trailing_slash() -> None:
    gw, endpoint, untrusted = dispatch_target(DEFAULT + "/", _settings())
    assert gw is None
    assert endpoint == DEFAULT.rstrip("/")
    assert untrusted is False


def test_external_trust_domain_endpoint_gets_fresh_gateway() -> None:
    s = _settings()
    gw, endpoint, untrusted = dispatch_target("http://127.0.0.1:9000/v1", s)
    assert isinstance(gw, LiveGateway)
    assert gw.name == "live"
    assert endpoint == "http://127.0.0.1:9000/v1"
    assert untrusted is False


def test_external_operator_trusted_host_gets_fresh_gateway() -> None:
    s = _settings(trusted="my-runtime")
    gw, endpoint, untrusted = dispatch_target("http://my-runtime:9000/v1", s)
    assert isinstance(gw, LiveGateway)
    assert endpoint == "http://my-runtime:9000/v1"
    assert untrusted is False


def test_untrusted_endpoint_refused_before_gateway() -> None:
    s = _settings(trusted="unrelated")
    gw, endpoint, untrusted = dispatch_target("https://api.openai.com/v1", s)
    assert gw is None
    assert untrusted is True
    # The recorded endpoint stays the default (nothing external is dispatched).
    assert endpoint == DEFAULT.rstrip("/")


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://10.0.0.5:9000/v1",
        "http://192.168.0.1/v1",
        "ftp://127.0.0.1:8090/v1",
    ],
)
def test_untrusted_private_and_bad_scheme_refused(endpoint: str) -> None:
    _, _, untrusted = dispatch_target(endpoint, _settings())
    assert untrusted is True
