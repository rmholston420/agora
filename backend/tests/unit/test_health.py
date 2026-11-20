"""Fake-mode health must not require a model endpoint (T0.3 acceptance)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from agora.main import create_app
from agora.settings import AgoraSettings


def _fake_settings() -> AgoraSettings:
    return AgoraSettings(_env_file=None, AGORA_MODEL_FAKE=True, AGORA_MODEL_BASE_URL="http://127.0.0.1:9/v1")  # type: ignore[arg-type]


@pytest.fixture()
def client() -> TestClient:
    # Deliberately point the model at an unused port: health must NOT touch it.
    return TestClient(create_app(_fake_settings()))


def test_health_ok_in_fake_mode_without_model_endpoint(client: TestClient) -> None:
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["model_fake"] is True
    assert body["env"] == "dev"


def test_version_endpoint(client: TestClient) -> None:
    r = client.get("/api/version")
    assert r.status_code == 200
    assert r.json()["name"] == "agora"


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
