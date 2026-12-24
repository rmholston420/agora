"""Fake-mode health must not require a model endpoint (T0.3 acceptance),
plus T2.1 auth route surface (minimal endpoints unauthenticated, detailed
health protected)."""

from __future__ import annotations

from contextlib import asynccontextmanager

import pytest
from fastapi.testclient import TestClient

from agora.main import _probe_database, create_app
from agora.settings import AgoraSettings


class _StubConn:
    async def execute(self, _stmt):  # noqa: ANN001, ANN202
        return None


class _StubEngine:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail

    def connect(self):  # noqa: ANN201
        @asynccontextmanager
        async def _ctx():
            if self.fail:
                raise RuntimeError("connection refused")
            yield _StubConn()

        return _ctx()


async def test_probe_database_reachable() -> None:
    assert await _probe_database(_StubEngine()) == "reachable"  # type: ignore[arg-type]


async def test_probe_database_unreachable_on_failure() -> None:
    assert await _probe_database(_StubEngine(fail=True)) == "unreachable"  # type: ignore[arg-type]


def test_health_reports_database_state(client: TestClient) -> None:
    token = client.app.state.auth.operator_token
    r = client.get("/api/health", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["database"] in {"reachable", "unreachable"}


def _fake_settings() -> AgoraSettings:
    return AgoraSettings(_env_file=None, AGORA_MODEL_FAKE=True, AGORA_MODEL_BASE_URL="http://127.0.0.1:9/v1")  # type: ignore[arg-type]


@pytest.fixture()
def client() -> TestClient:
    # Deliberately point the model at an unused port: health must NOT touch it.
    # Host header: TestClient defaults to "testserver"; the app validates the
    # Host header (§16.1), so tests speak as the approved dev API origin.
    return TestClient(create_app(_fake_settings()), headers={"Host": "127.0.0.1:8400"})


def test_health_live_unauthenticated(client: TestClient) -> None:
    r = client.get("/api/health/live")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_version_endpoint_unauthenticated(client: TestClient) -> None:
    r = client.get("/api/version")
    assert r.status_code == 200
    assert r.json()["name"] == "agora"


def test_detailed_health_requires_auth(client: TestClient) -> None:
    assert client.get("/api/health").status_code == 401


def test_health_ok_in_fake_mode_without_model_endpoint(client: TestClient) -> None:
    token = client.app.state.auth.operator_token
    r = client.get("/api/health", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["model_fake"] is True
    assert body["env"] == "dev"


def test_unsafe_settings_refuse_to_build() -> None:
    import os

    from agora.settings import UnsafeSettingsError, load_settings

    old = os.environ.get("AGORA_API_HOST")
    os.environ["AGORA_API_HOST"] = "0.0.0.0"
    try:
        with pytest.raises(UnsafeSettingsError):
            create_app(load_settings())
    finally:
        if old is None:
            os.environ.pop("AGORA_API_HOST", None)
        else:
            os.environ["AGORA_API_HOST"] = old


# ------------------- T8.2 / §20.3: packaged SPA served from the API ----------


def _spa_settings(tmp_path) -> AgoraSettings:
    index = tmp_path / "index.html"
    index.write_text("<!doctype html><title>Agora</title><div id=root></div>")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app.js").write_text("console.log('agora')")
    return AgoraSettings(_env_file=None, AGORA_FRONTEND_DIR=str(tmp_path))  # type: ignore[arg-type]


def test_spa_index_served_publicly(tmp_path) -> None:
    c = TestClient(create_app(_spa_settings(tmp_path)), headers={"Host": "127.0.0.1:8400"})
    r = c.get("/")
    assert r.status_code == 200
    assert "Agora" in r.text


def test_spa_client_route_falls_back_to_index(tmp_path) -> None:
    c = TestClient(create_app(_spa_settings(tmp_path)), headers={"Host": "127.0.0.1:8400"})
    r = c.get("/rooms/deadbeef")
    assert r.status_code == 200
    assert "Agora" in r.text


def test_spa_asset_served_verbatim(tmp_path) -> None:
    c = TestClient(create_app(_spa_settings(tmp_path)), headers={"Host": "127.0.0.1:8400"})
    r = c.get("/assets/app.js")
    assert r.status_code == 200
    assert "console.log" in r.text


def test_spa_does_not_shadow_api_auth(tmp_path) -> None:
    # An authenticated /api path must still 401 anonymously — the catch-all
    # serves only non-API paths, so no endpoint is shadowed.
    c = TestClient(create_app(_spa_settings(tmp_path)), headers={"Host": "127.0.0.1:8400"})
    assert c.get("/api/health").status_code == 401
    assert c.get("/api/health/live").status_code == 200


def test_no_frontend_dir_means_no_spa_mount(tmp_path) -> None:
    c = TestClient(create_app(_fake_settings()), headers={"Host": "127.0.0.1:8400"})
    r = c.get("/")
    # No SPA configured: the root is not a UI route (404), development uses Vite.
    assert r.status_code == 404
