"""Agora runtime settings (spec §20.1, §2.5, SEC-1/SEC-4).

Loading settings is also the *safety gate*: unsafe configurations are rejected
at construction time, so the process never starts with a bad configuration
(spec T0.3 acceptance: "unsafe settings rejected").
"""

from __future__ import annotations

import ipaddress
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

LOOPBACK_NAMES = {"127.0.0.1", "localhost", "::1"}


class UnsafeSettingsError(RuntimeError):
    """Raised when the environment contains a configuration that violates a
    security invariant (SEC-1 loopback-only, SEC-4 distinct destination policies)."""


def _is_loopback(host: str) -> bool:
    if host in LOOPBACK_NAMES:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class AgoraSettings(BaseSettings):
    """Agora settings. All published services must be loopback-only (SEC-1)."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- environment & API (SEC-1) ---
    AGORA_ENV: str = Field(default="dev", pattern="^(dev|prod)$")
    AGORA_API_HOST: str = "127.0.0.1"
    AGORA_API_PORT: int = Field(default=8400, ge=1, le=65535)

    # --- database (SEC-1) ---
    AGORA_DATABASE_URL: str = "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora"
    DBOS_SYSTEM_DATABASE_URL: str = "postgresql://agora:agora@127.0.0.1:5435/agora_dbos"

    # --- model gateway (fake by default; live requires explicit opt-in) ---
    AGORA_MODEL_FAKE: bool = True
    AGORA_MODEL_BASE_URL: str = "http://127.0.0.1:8090/v1"
    AGORA_MODEL_API_KEY: str = "EMPTY"
    AGORA_GLOBAL_ACTIVATION_SLOTS: int = Field(default=4, ge=1)
    AGORA_ROOM_MAX_CONCURRENT: int = Field(default=2, ge=1)
    AGORA_GLOBAL_INFERENCE_SLOTS: int = Field(default=1, ge=1)
    AGORA_GLOBAL_TOOL_SLOTS: int = Field(default=2, ge=1)
    AGORA_AGENT_COOLDOWN_S: int = Field(default=5, ge=0)
    AGORA_MAX_DECISIONS: int = Field(default=4, ge=1)
    AGORA_MODEL_TIMEOUT_S: int = Field(default=180, ge=1)

    # --- search & fetch (SEC-4: distinct destination policies) ---
    AGORA_SEARCH_PROVIDER: str = Field(default="fake", pattern="^(fake|searxng)$")
    AGORA_SEARXNG_URL: str = "http://127.0.0.1:8889"
    AGORA_FETCH_MAX_BYTES: int = Field(default=5242880, ge=1)
    AGORA_FETCH_MAX_REDIRECTS: int = Field(default=5, ge=0)

    # --- OTel (Phoenix, loopback) ---
    AGORA_OTLP_ENDPOINT: str = "http://127.0.0.1:4317"
    AGORA_OTEL_ENABLED: bool = True

    # --- operator session token (dev convenience) ---
    AGORA_OPERATOR_TOKEN: str = Field(default="", min_length=0)

    @property
    def is_dev(self) -> bool:
        return self.AGORA_ENV == "dev"

    @property
    def model_is_fake(self) -> bool:
        return self.AGORA_MODEL_FAKE

    def validate_safety(self) -> None:
        """Enforce loopback-only publication (SEC-1) and live-model opt-in.

        Raises UnsafeSettingsError on any violation. Called by the app factory
        before the server binds, and directly from tests.
        """
        problems: list[str] = []
        if not _is_loopback(self.AGORA_API_HOST):
            problems.append(f"SEC-1: AGORA_API_HOST must be loopback (got {self.AGORA_API_HOST!r})")
        for name in ("AGORA_DATABASE_URL", "DBOS_SYSTEM_DATABASE_URL"):
            host = _url_host(getattr(self, name))
            if not _is_loopback(host):
                problems.append(f"SEC-1: {name} host must be loopback (got {host!r})")
        if self.AGORA_SEARCH_PROVIDER == "searxng":
            host = _url_host(self.AGORA_SEARXNG_URL)
            if not _is_loopback(host):
                problems.append(f"SEC-4: SearXNG must be an internal loopback service (got {host!r})")
        if not self.AGORA_MODEL_FAKE:
            host = _url_host(self.AGORA_MODEL_BASE_URL)
            if not _is_loopback(host):
                problems.append(f"SEC-4: live model endpoint must be loopback (got {host!r})")
        if problems:
            raise UnsafeSettingsError("; ".join(problems))


def _url_host(url: str) -> str:
    parsed = urlparse(url)
    return parsed.hostname or ""


def load_settings(env: str | None = None) -> AgoraSettings:
    """Load and safety-validate settings. `env` is an explicit override (tests)."""
    data = {}
    if env is not None:
        data["AGORA_ENV"] = env
    try:
        s = AgoraSettings(**data) if data else AgoraSettings()  # type: ignore[arg-type]
    except ValidationError as e:
        raise UnsafeSettingsError(f"settings schema violation: {e}") from e
    s.validate_safety()
    return s


class HealthStatus(BaseModel):
    model_config = ConfigDict(frozen=True)

    status: str = "ok"
    env: str
    model_fake: bool
    search_provider: str
    database: str = "unknown"
