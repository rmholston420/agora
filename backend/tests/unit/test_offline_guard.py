"""T0.6 acceptance (spec §21.1): offline guard + live preflight.

- Ordinary tests: attempts to call real port 8090 or the public web FAIL.
- The designated database destination (127.0.0.1:5435) is permitted.
- Explicit live invocation cannot proceed without operator authorization.
"""

from __future__ import annotations

import socket

import pytest

from agora.live_preflight import LiveNotAuthorized, live_authorized, require_live
from agora.offline_guard import NetworkDeniedError, is_designated


def test_ordinary_test_cannot_reach_model_port_8090() -> None:
    # Even though AGORA_MODEL_BASE_URL points at :8090, ordinary tests are denied.
    with pytest.raises(NetworkDeniedError):
        socket.create_connection(("127.0.0.1", 8090), timeout=2)


def test_ordinary_test_cannot_reach_public_web() -> None:
    with pytest.raises(NetworkDeniedError):
        socket.create_connection(("93.184.216.34", 80), timeout=2)


def test_ordinary_test_can_reach_designated_database_port() -> None:
    # The guard must allow the designated DB destination. Connection may fail
    # (no server listening in unit runs) but must NOT be blocked by the guard.
    if not is_designated("127.0.0.1", 5435):
        raise AssertionError("guard config regression: DB destination no longer designated")
    try:
        socket.create_connection(("127.0.0.1", 5435), timeout=2)
    except NetworkDeniedError as e:
        raise AssertionError("offline guard blocked the designated database destination") from e
    except OSError:
        pass  # refused/unreachable is fine — the guard let it through


def test_is_designated_rejects_other_hosts_and_ports() -> None:
    assert not is_designated("127.0.0.1", 8090)
    assert not is_designated("example.com", 5435)
    assert not is_designated("10.0.0.5", 5435)
    assert is_designated("127.0.0.1", 5435)


def test_require_live_requires_operator_acknowledgment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AGORA_LIVE", raising=False)
    with pytest.raises(LiveNotAuthorized, match="AGORA_LIVE=1"):
        require_live("model")


def test_require_live_requires_token_match(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGORA_LIVE", "1")
    monkeypatch.setenv("AGORA_OPERATOR_TOKEN", "op-secret-token")
    monkeypatch.setenv("AGORA_LIVE_AUTH", "wrong")
    with pytest.raises(LiveNotAuthorized, match="AGORA_LIVE_AUTH"):
        require_live("model")
    assert not live_authorized("model")


def test_require_live_passes_with_full_authorization(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGORA_LIVE", "1")
    monkeypatch.setenv("AGORA_OPERATOR_TOKEN", "op-secret-token")
    monkeypatch.setenv("AGORA_LIVE_AUTH", "op-secret-token")
    require_live("model")
    require_live("net")
    assert live_authorized("model")
