"""Settings safety gate (T0.3 acceptance: unsafe settings rejected; SEC-1/SEC-4)."""

from __future__ import annotations

from agora.settings import AgoraSettings, UnsafeSettingsError, load_settings


def _settings(**kw: object) -> AgoraSettings:
    return AgoraSettings(_env_file=None, **kw)  # type: ignore[arg-type]


def test_defaults_are_loopback_and_safe() -> None:
    s = _settings()
    s.validate_safety()  # must not raise


def test_non_loopback_api_host_rejected() -> None:
    s = _settings(AGORA_API_HOST="0.0.0.0")
    try:
        s.validate_safety()
    except UnsafeSettingsError as e:
        assert "SEC-1" in str(e)
    else:
        raise AssertionError("expected UnsafeSettingsError for 0.0.0.0 API host")


def test_non_loopback_database_url_rejected() -> None:
    s = _settings(AGORA_DATABASE_URL="postgresql+asyncpg://agora:agora@db.internal:5432/agora")
    try:
        s.validate_safety()
    except UnsafeSettingsError as e:
        assert "SEC-1" in str(e)
    else:
        raise AssertionError("expected UnsafeSettingsError for non-loopback DB host")


def test_non_loopback_live_model_rejected() -> None:
    s = _settings(AGORA_MODEL_FAKE=False, AGORA_MODEL_BASE_URL="http://api.external:9000/v1")
    try:
        s.validate_safety()
    except UnsafeSettingsError as e:
        assert "SEC-4" in str(e)
    else:
        raise AssertionError("expected UnsafeSettingsError for external model endpoint")


def test_live_model_loopback_is_allowed() -> None:
    s = _settings(AGORA_MODEL_FAKE=False, AGORA_MODEL_BASE_URL="http://127.0.0.1:8090/v1")
    s.validate_safety()  # local inference on loopback is the designed live path


def test_non_loopback_searxng_rejected() -> None:
    s = _settings(AGORA_SEARCH_PROVIDER="searxng", AGORA_SEARXNG_URL="http://searxng.external:8080")
    try:
        s.validate_safety()
    except UnsafeSettingsError as e:
        assert "SEC-4" in str(e)
    else:
        raise AssertionError("expected UnsafeSettingsError for external SearXNG")


def test_load_settings_refuses_unsafe_env() -> None:
    import os

    old = os.environ.get("AGORA_API_HOST")
    os.environ["AGORA_API_HOST"] = "0.0.0.0"
    try:
        try:
            load_settings()
        except UnsafeSettingsError:
            pass
        else:
            raise AssertionError("load_settings must reject unsafe env")
    finally:
        if old is None:
            os.environ.pop("AGORA_API_HOST", None)
        else:
            os.environ["AGORA_API_HOST"] = old


def test_invalid_provider_value_rejected() -> None:
    try:
        _settings(AGORA_SEARCH_PROVIDER="bogus")
    except Exception:
        pass
    else:
        raise AssertionError("expected validation error for bogus search provider")
