"""T-AUTH-1 (spec §16.1, §16.2): cookie commands require valid Origin/CSRF;
logout invalidates the session server-side. Plus bearer auth, session
lifetime, host-header validation, and placeholder-token rejection."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from agora.main import create_app
from agora.settings import AgoraSettings, UnsafeSettingsError

HOST = "127.0.0.1:8400"
DEV_ORIGIN = "http://127.0.0.1:8400"


def _settings(**overrides: object) -> AgoraSettings:
    base: dict[str, object] = {
        "AGORA_MODEL_FAKE": True,
        "AGORA_MODEL_BASE_URL": "http://127.0.0.1:9/v1",
        "AGORA_OPERATOR_TOKEN": "op-" + "k3t9m2p7q1w4e8r5t2y6u0i3o5p9a2s4",
    }
    base.update(overrides)
    return AgoraSettings(_env_file=None, **base)  # type: ignore[arg-type]


def _client(settings: AgoraSettings | None = None) -> TestClient:
    if settings is None:
        settings = _settings()
    return TestClient(create_app(settings), headers={"Host": HOST})


@pytest.fixture()
def client() -> TestClient:
    return _client()


def _bearer(client: TestClient) -> dict[str, str]:
    return {"Authorization": f"Bearer {client.app.state.auth.operator_token}"}


def test_bearer_grants_access(client: TestClient) -> None:
    assert client.get("/api/health", headers=_bearer(client)).status_code == 200


def test_no_credentials_gets_401(client: TestClient) -> None:
    assert client.get("/api/health").status_code == 401


def test_wrong_bearer_gets_401(client: TestClient) -> None:
    r = client.get("/api/health", headers={"Authorization": "***"})
    assert r.status_code == 401


def test_session_create_with_bearer_sets_httponly_strict_cookie(client: TestClient) -> None:
    r = client.post("/api/session", headers=_bearer(client))
    assert r.status_code == 200
    cookie = r.cookies.get("agora_session")
    assert cookie is not None
    set_cookie = r.headers["set-cookie"]
    assert "httponly" in set_cookie.lower()
    assert "samesite=strict" in set_cookie.lower()
    assert "secure" not in set_cookie.lower()  # loopback HTTP dev exception


def test_cookie_session_authenticates(client: TestClient) -> None:
    client.post("/api/session", headers=_bearer(client))
    # TestClient keeps cookies across requests (cookie jar).
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/session").json() == {"session": True, "authenticated": True}


def test_logout_invalidates_session_server_side(client: TestClient) -> None:
    # T-AUTH-1 core: after logout the same cookie value must no longer
    # authenticate — server-side invalidation, not client-side deletion.
    r = client.post("/api/session", headers=_bearer(client))
    cookie_value = r.cookies.get("agora_session")
    assert cookie_value is not None
    assert client.get("/api/health", headers={"Cookie": f"agora_session={cookie_value}"}).status_code == 200
    r = client.delete("/api/session", headers={"Origin": DEV_ORIGIN})
    assert r.status_code == 200
    assert r.json()["invalidated"] is True
    # The same cookie value is now dead server-side.
    assert client.get("/api/health", headers={"Cookie": f"agora_session={cookie_value}"}).status_code == 401


def test_logout_second_time_reports_not_invalidated(client: TestClient) -> None:
    # Idempotent logout: second DELETE reports invalidated=False (no live
    # session to kill) but still succeeds (state-changing, Origin required).
    client.post("/api/session", headers=_bearer(client))
    first = client.delete("/api/session", headers={"Origin": DEV_ORIGIN})
    assert first.json()["invalidated"] is True
    second = client.delete("/api/session", headers={"Origin": DEV_ORIGIN, **_bearer(client)})
    assert second.status_code == 200
    assert second.json()["invalidated"] is False


def test_cookie_logout_without_origin_is_rejected(client: TestClient) -> None:
    # T-AUTH-1: state-changing cookie-auth request without valid Origin → 403.
    client.post("/api/session", headers=_bearer(client))
    r = client.delete("/api/session")
    assert r.status_code == 403
    assert r.json()["code"] == "csrf_rejected"
    # Session still alive (the rejected request did nothing).
    assert client.get("/api/health").status_code == 200


def test_cookie_logout_with_evil_origin_is_rejected(client: TestClient) -> None:
    client.post("/api/session", headers=_bearer(client))
    r = client.delete("/api/session", headers={"Origin": "http://evil.example"})
    assert r.status_code == 403
    assert client.get("/api/health").status_code == 200


def test_bearer_logout_exempt_from_origin() -> None:
    # Bearer-auth state change carries no cookie → CSRF does not apply.
    # Fresh client: no cookie jar, only the bearer header.
    c = _client()
    tok = c.app.state.auth.operator_token
    r = c.delete("/api/session", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200


def test_unapproved_host_header_rejected(client: TestClient) -> None:
    r = TestClient(client.app).get("/api/health/live", headers={"Host": "evil.example"})
    assert r.status_code == 400
    assert r.json()["code"] == "invalid_host"


def test_dev_frontend_host_header_accepted_in_dev(client: TestClient) -> None:
    # T4.2: Vite proxies /api to the backend (changeOrigin=false), so the
    # browser's request Host is the frontend origin :8401, not the API's.
    # In dev that origin must be approved or the whole UI 400s on every call.
    for host in ("127.0.0.1:8401", "localhost:8401"):
        r = TestClient(client.app).get("/api/health/live", headers={"Host": host})
        assert r.status_code == 200, f"dev frontend host {host} must be approved"


def test_frontend_host_header_rejected_in_prod() -> None:
    # The dev-frontend allowance is dev-only: a prod build must not widen the
    # approved Host set to :8401.
    app = create_app(_settings(AGORA_ENV="prod"))
    r = TestClient(app).get("/api/health/live", headers={"Host": "127.0.0.1:8401"})
    assert r.status_code == 400
    assert r.json()["code"] == "invalid_host"


def test_session_limited_to_configured_lifetime() -> None:
    from agora.auth import AuthService

    svc = AuthService(operator_token="t" * 32, lifetime_s=1)
    token, _expires = svc.create_session()
    assert svc.session_valid(token)
    import time

    time.sleep(1.1)
    assert not svc.session_valid(token)


def test_placeholder_tokens_rejected() -> None:
    for bad in ["changeme", "placeholder-token-1234567890abcdef", "agora", "aaaa" * 8]:
        with pytest.raises(UnsafeSettingsError):
            _settings(AGORA_OPERATOR_TOKEN=bad).validate_safety()


def test_dev_autologin_mints_session_with_origin_only(client: TestClient) -> None:
    # No bearer, dev env: session creation succeeds with a valid Origin.
    r = client.post("/api/session", headers={"Origin": DEV_ORIGIN})
    assert r.status_code == 200
    assert r.cookies.get("agora_session") is not None


def test_dev_autologin_without_origin_rejected(client: TestClient) -> None:
    r = client.post("/api/session")
    assert r.status_code == 403
    assert r.json()["code"] == "csrf_rejected"


def test_nondev_requires_configured_token() -> None:
    with pytest.raises(UnsafeSettingsError):
        _settings(AGORA_ENV="prod", AGORA_OPERATOR_TOKEN="").validate_safety()
