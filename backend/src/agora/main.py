"""Agora FastAPI application factory (spec §5, T0.3 acceptance).

Fake-mode health must not require a model endpoint: /health only checks
process config and (best-effort) database reachability. Live-mode model
readiness is a separate, explicit probe (T7.x), never part of /health.
"""

from __future__ import annotations

import time

from fastapi import FastAPI

from agora import __version__
from agora.settings import AgoraSettings, HealthStatus, UnsafeSettingsError, load_settings

_app_lifecycle: dict[str, float] = {"started": 0.0}


def create_app(settings: AgoraSettings | None = None) -> FastAPI:
    if settings is None:
        settings = load_settings()
    # Safety gate: refuse to serve with an unsafe configuration (SEC-1/SEC-4).
    settings.validate_safety()

    app = FastAPI(title="Agora", version=__version__, docs_url="/api/docs", openapi_url="/api/openapi.json")
    app.state.settings = settings
    _app_lifecycle["started"] = time.time()

    @app.get("/health", response_model=HealthStatus)
    async def health() -> HealthStatus:
        """Liveness + configuration state. Never calls the model endpoint."""
        return HealthStatus(
            status="ok",
            env=settings.AGORA_ENV,
            model_fake=settings.model_is_fake,
            search_provider=settings.AGORA_SEARCH_PROVIDER,
            database=_probe_database(settings),
        )

    @app.get("/api/version")
    async def version() -> dict[str, str]:
        return {"name": "agora", "version": __version__}

    return app


def _probe_database(settings: AgoraSettings) -> str:
    """Best-effort synchronous probe (asyncpg, no SQLAlchemy session needed).

    Health must not *require* the database either — a down DB reports
    'unreachable' but the endpoint stays 200 (liveness is about the process).
    """
    import asyncio

    try:
        import asyncpg

        url = settings.AGORA_DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
        host = _host_of(url)
        port = _port_of(url)
        user = _userinfo(url)
        loop = asyncio.new_event_loop()
        try:
            conn = loop.run_until_complete(
                asyncpg.connect(host=host, port=port, user=user, database=_db_of(url), timeout=2)
            )
            loop.run_until_complete(conn.close())
        finally:
            loop.close()
        return "reachable"
    except Exception:
        return "unreachable"


def _host_of(url: str) -> str:
    from urllib.parse import urlparse

    return urlparse(url).hostname or "127.0.0.1"


def _port_of(url: str) -> int:
    from urllib.parse import urlparse

    return urlparse(url).port or 5435


def _userinfo(url: str) -> str:
    from urllib.parse import urlparse

    return urlparse(url).username or "agora"


def _db_of(url: str) -> str:
    from urllib.parse import urlparse

    return (urlparse(url).path or "/agora").lstrip("/") or "agora"


def build_app() -> FastAPI:
    """Convenience entrypoint: load settings (safety gate) and build the app.

    `uvicorn agora.main:build_app --factory` — raises UnsafeSettingsError
    (refuses to start) on an unsafe configuration.
    """
    return create_app(load_settings())


# Module-level app for `uvicorn agora.main:app` (builds once at import;
# the safety gate runs at import time and refuses to serve unsafe configs).
app: FastAPI | None
try:
    app = build_app()
except UnsafeSettingsError:  # pragma: no cover - operator sees the traceback
    app = None
