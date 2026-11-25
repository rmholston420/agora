"""Settings safety gate (T0.3 acceptance: unsafe settings rejected; SEC-1/SEC-4)."""

from __future__ import annotations

import os

import pytest

from agora.settings import AgoraSettings, UnsafeSettingsError, load_settings


@pytest.fixture(autouse=True)
def _clean_agora_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """These tests assert *defaults* — scrub any leaked AGORA_* from the
    ambient shell env (e.g. a sourced .env.local) so the settings layer sees
    a clean environment. Without this, a leaked AGORA_FETCH_ALLOW_LOCAL_FIXTURES
    or AGORA_MODEL_FAKE flips the defaults and the assertions fail even though
    the code is correct."""
    for key in [k for k in os.environ if k.startswith("AGORA_")]:
        monkeypatch.delenv(key, raising=False)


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


# ------------------------------------------------------------- T5.1 knobs


def test_fetch_fixture_exemption_allowed_in_dev() -> None:
    s = _settings(AGORA_FETCH_ALLOW_LOCAL_FIXTURES=True, AGORA_ENV="dev")
    s.validate_safety()  # dev: the §12.3 test-fixture exemption is legitimate


def test_fetch_fixture_exemption_rejected_in_prod() -> None:
    s = _settings(AGORA_FETCH_ALLOW_LOCAL_FIXTURES=True, AGORA_ENV="prod")
    try:
        s.validate_safety()
    except UnsafeSettingsError as e:
        assert "SEC-4" in str(e)
    else:
        raise AssertionError("production startup must reject fixture exemptions")


def test_fetch_compressed_cap_must_exceed_decoded_cap() -> None:
    s = _settings(AGORA_FETCH_MAX_BYTES=5000, AGORA_FETCH_MAX_COMPRESSED_BYTES=4000)
    try:
        s.validate_safety()
    except UnsafeSettingsError as e:
        assert "SEC-4" in str(e)
    else:
        raise AssertionError("compressed cap < decoded cap must be rejected")


def test_fetch_defaults_are_safe() -> None:
    s = _settings()
    s.validate_safety()
    assert s.AGORA_FETCH_CONNECT_TIMEOUT_S == 10.0
    assert s.AGORA_FETCH_TOTAL_DEADLINE_S == 30.0
    assert s.AGORA_FETCH_USER_AGENT == "AgoraResearchBot/1.0 (+local)"
    assert s.AGORA_FETCH_MAX_REDIRECTS == 5
    assert s.AGORA_FETCH_MAX_BYTES == 5242880
    assert s.AGORA_FETCH_ALLOW_LOCAL_FIXTURES is False


# ------------------------------------------- §12.2 fixed-service pin


def test_search_pin_from_sixxng_url():
    s = _settings(AGORA_SEARCH_PROVIDER="searxng", AGORA_SEARXNG_URL="http://127.0.0.1:8889")
    assert s.search_service_pin() == ("127.0.0.1", 8889)


def test_search_pin_https_default_port():
    s = _settings(AGORA_SEARCH_PROVIDER="searxng", AGORA_SEARXNG_URL="https://127.0.0.1")
    assert s.search_service_pin() == ("127.0.0.1", 443)


def test_search_pin_none_for_fake_provider():
    s = _settings(AGORA_SEARCH_PROVIDER="fake")
    assert s.search_service_pin() is None


def test_from_settings_wires_pin_and_caps():
    from agora.tools.transport import HardenedFetcher

    s = _settings(
        AGORA_SEARCH_PROVIDER="searxng",
        AGORA_SEARXNG_URL="http://127.0.0.1:8889",
        AGORA_FETCH_DENY_NETWORKS="10.0.0.0/8, 192.168.0.0/16",
    )
    f = HardenedFetcher.from_settings(s)
    assert f._pinned_destination == ("127.0.0.1", 8889)
    assert f._allow_local is False
    assert len(f._deny_networks) == 2
    assert f._user_agent == "AgoraResearchBot/1.0 (+local)"
    assert f._connect_timeout_s == 10.0
    assert f._total_deadline_s == 30.0


# ----------------- T8.2 / ADR-0035: operator trust domain (container deploy) ---


def test_untrusted_nonloopback_db_host_fails_closed() -> None:
    s = _settings(AGORA_DATABASE_URL="postgresql+asyncpg://agora:agora@postgres:5432/agora")
    try:
        s.validate_safety()
    except UnsafeSettingsError as e:
        assert "SEC-1" in str(e)
    else:
        raise AssertionError("expected UnsafeSettingsError for untrusted container service host")


def test_trusted_db_host_admitted() -> None:
    s = _settings(
        AGORA_DATABASE_URL="postgresql+asyncpg://agora:agora@postgres:5432/agora",
        DBOS_SYSTEM_DATABASE_URL="postgresql://agora:***@postgres:5432/agora_dbos",
        AGORA_TRUSTED_LOCAL_HOSTS="postgres",
    )
    s.validate_safety()  # must not raise
    assert s.trusted_local_hosts() == frozenset({"postgres"})


def test_untrusted_live_model_host_fails_closed() -> None:
    s = _settings(AGORA_MODEL_FAKE=False, AGORA_MODEL_BASE_URL="http://host.docker.internal:8090/v1")
    try:
        s.validate_safety()
    except UnsafeSettingsError as e:
        assert "SEC-4" in str(e)
    else:
        raise AssertionError("expected UnsafeSettingsError for unvalidated host bridge")


def test_validated_host_bridge_admitted_for_live_model() -> None:
    # §2.3: container-to-host inference routing must be the explicit validated
    # host route — admitted only through the operator's trust domain.
    s = _settings(
        AGORA_MODEL_FAKE=False,
        AGORA_MODEL_BASE_URL="http://host.docker.internal:8090/v1",
        AGORA_TRUSTED_LOCAL_HOSTS="host.docker.internal",
    )
    s.validate_safety()


def test_untrusted_sixxng_host_fails_closed() -> None:
    s = _settings(AGORA_SEARCH_PROVIDER="searxng", AGORA_SEARXNG_URL="http://searxng:8080")
    try:
        s.validate_safety()
    except UnsafeSettingsError as e:
        assert "SEC-4" in str(e)
    else:
        raise AssertionError("expected UnsafeSettingsError for untrusted SearXNG service")


def test_trusted_sixxng_host_admitted() -> None:
    s = _settings(
        AGORA_SEARCH_PROVIDER="searxng",
        AGORA_SEARXNG_URL="http://searxng:8080",
        AGORA_TRUSTED_LOCAL_HOSTS="searxng",
    )
    s.validate_safety()


def test_api_publication_stays_loopback_only_despite_trust_domain() -> None:
    s = _settings(AGORA_API_HOST="10.0.0.1", AGORA_TRUSTED_LOCAL_HOSTS="10.0.0.1,postgres")
    try:
        s.validate_safety()
    except UnsafeSettingsError as e:
        assert "AGORA_API_HOST must be loopback" in str(e)
    else:
        raise AssertionError("API publication must never leave loopback via the trust domain")


def test_trust_domain_is_trimmed_lowercased_and_loopback_needs_no_entry() -> None:
    s = _settings(
        AGORA_TRUSTED_LOCAL_HOSTS="  Postgres , host.docker.internal ",
        AGORA_DATABASE_URL="postgresql+asyncpg://agora:agora@POSTGRES:5432/agora",
    )
    s.validate_safety()
    assert s.trusted_local_hosts() == frozenset({"postgres", "host.docker.internal"})


def test_trust_domain_default_is_empty() -> None:
    assert _settings().trusted_local_hosts() == frozenset()
