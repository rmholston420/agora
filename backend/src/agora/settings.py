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
    #: Worker main loop: seconds between scheduler + outbox dispatch passes.
    #: Small (dev) so control commands (pause/step) are honored quickly; the
    #: scheduler + dispatcher are idempotent, so a short tick is cheap.
    AGORA_WORKER_TICK_S: float = Field(default=0.5, gt=0)
    #: Dev fake gateway: per-call delay (seconds) stretching each activation
    #: so the operator can pause mid-run (T4.5 e2e). 0 = instant (default).
    AGORA_FAKE_DELAY_S: float = Field(default=0.0, ge=0)
    #: §9.5 runtime reconciliation grace window (seconds). A `running`
    #: activation whose workflow is terminal-ERROR but owned by the LIVE
    #: worker is left alone for this long (DBOS recovery may still be acting);
    #: after the window it is finalized as failed. A dead executor's terminal
    #: workflow is finalized immediately (it can never recover).
    AGORA_ACTIVATION_RECONCILE_GRACE_S: float = Field(default=120.0, ge=0)
    #: Outbox dispatcher: terminal-failure attempts before the §11.4
    #: exhaustion protocol (spec §11.4: "after ten failed attempts").
    AGORA_OUTBOX_MAX_ATTEMPTS: int = Field(default=10, ge=1)
    #: Outbox dispatcher: lease TTL for a claimed row (seconds). The §11.4
    #: recovery path reclaims a crashed dispatcher's expired lease; T3.8's
    #: crash harness shortens it so a real SIGKILL between enqueue and
    #: acknowledge expires fast without waiting a minute.
    AGORA_OUTBOX_LEASE_S: int = Field(default=60, ge=1)
    #: Outbox dispatcher: rows claimed per dispatch pass.
    AGORA_DISPATCH_BATCH: int = Field(default=20, ge=1)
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
    #: Dev loopback auto-login (user policy): in dev with no configured token,
    #: the browser may create a session without pasting a bearer — the
    #: generated token stays the canonical credential for API clients.
    #: Non-loopback / prod deployments must set AGORA_OPERATOR_TOKEN.
    AGORA_DEV_AUTOLOGIN: bool = True

    # --- browser session lifetime & host/origin allowlists (§16.1, T2.1) ---
    AGORA_SESSION_LIFETIME_S: int = Field(default=3600, ge=1, le=86400)
    #: Extra approved Host header values (comma-separated), e.g. test hosts.
    #: The API origin and ``localhost:<port>`` are always approved.
    AGORA_ALLOWED_HOSTS: str = ""
    #: Extra approved Origin netlocs (comma-separated, no scheme).
    AGORA_ALLOWED_ORIGINS: str = ""

    @property
    def is_dev(self) -> bool:
        return self.AGORA_ENV == "dev"

    @property
    def model_is_fake(self) -> bool:
        return self.AGORA_MODEL_FAKE

    def extra_host_entries(self) -> list[str]:
        return _split_csv(self.AGORA_ALLOWED_HOSTS)

    def extra_origin_entries(self) -> list[str]:
        return _split_csv(self.AGORA_ALLOWED_ORIGINS)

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
        self._token_policy_ok(problems)
        if problems:
            raise UnsafeSettingsError("; ".join(problems))

    def _token_policy_ok(self, problems: list[str]) -> bool:
        """§16.1 token policy: reject placeholder tokens; prod requires a
        real >= 32-byte operator token (dev loopback auto-login is exempt)."""
        from agora.auth import is_placeholder_token

        token = self.AGORA_OPERATOR_TOKEN
        if token and is_placeholder_token(token):
            problems.append("SEC-1: placeholder/example operator token rejected (§16.1)")
            return False
        if not token and self.AGORA_ENV != "dev":
            problems.append("SEC-1: non-dev deployment requires AGORA_OPERATOR_TOKEN (>= 32 bytes)")
            return False
        if not token and self.AGORA_DEV_AUTOLOGIN and not _is_loopback(self.AGORA_API_HOST):
            problems.append("SEC-1: dev autologin requires a loopback host")
            return False
        return True


def _url_host(url: str) -> str:
    parsed = urlparse(url)
    return parsed.hostname or ""


def _split_csv(value: str) -> list[str]:
    """Split a comma-separated settings list; trims blanks, preserves order."""
    return [part.strip() for part in value.split(",") if part.strip()]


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
