"""Agora FastAPI application factory (spec §5, §16.1/§16.2; T0.3, T2.1).

Auth model (T2.1): single-operator, one random token (>= 32 bytes) is the
canonical credential. Bearer for API clients; HttpOnly SameSite=Strict
session cookie for browser + SSE. Host-header validation rejects unapproved
hostnames; Origin/CSRF is required on state-changing cookie-authenticated
requests; logout invalidates server-side (§16.1, T-AUTH-1).

Unauthenticated (minimal): ``/api/health/live``, ``/api/version``, docs.
Everything else under ``/api`` requires authentication — detailed health,
telemetry, history, and configuration are protected (§16.1).

Fake-mode health must not require a model endpoint (§16.2, T0.3): readiness
only checks process config + best-effort database reachability.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from agora import __version__
from agora.api.activations import router as activations_router
from agora.api.agents import router as agents_router
from agora.api.claims import router as claims_router
from agora.api.commands import router as commands_router
from agora.api.model_profiles import capability_reports_router, model_lineages_router
from agora.api.model_profiles import router as model_profiles_router
from agora.api.operator import router as operator_router
from agora.api.rooms import router as rooms_router
from agora.api.social import router as social_router
from agora.api.telemetry import router as telemetry_router
from agora.auth import (
    AuthService,
    allowed_hosts_from,
    allowed_origins_from,
    check_csrf,
    extract_credentials,
    generate_token,
    is_secure_request,
    make_host_middleware,
    request_auth_ok,
    request_session_token,
    unauthorized_response,
)
from agora.db.session import make_engine, make_session_factory
from agora.services.dynamics_policy import DynamicsPolicyService
from agora.services.forum_sessions import ForumSessionService
from agora.services.moderation import ModerationService
from agora.services.mutations import MutationService
from agora.services.proposals_ballots import ProposalBallotService
from agora.services.research_authorizations import ResearchAuthorizationService
from agora.services.research_launch import ResearchLaunchService
from agora.services.research_publication import ResearchPublicationService
from agora.services.roles import RoleService
from agora.services.stances import StanceService
from agora.services.standing import StandingService
from agora.services.streaming import RoomBroadcaster
from agora.settings import AgoraSettings, HealthStatus, UnsafeSettingsError, load_settings

logger = logging.getLogger("agora.api")

_app_lifecycle: dict[str, float] = {"started": 0.0}

#: Paths that may be unauthenticated (§16.1: minimal liveness/version/docs only).
#: Everything else is protected — detailed health, telemetry, history, config.
_UNAUTH_PATHS = frozenset({"/api/health/live", "/api/version", "/api/docs", "/api/openapi.json"})


def _csrf_rejection() -> JSONResponse:
    from agora.auth import csrf_rejection_response

    return csrf_rejection_response()


def _needs_auth(path: str, method: str) -> bool:
    if path in _UNAUTH_PATHS:
        return False
    if path.startswith("/api/docs") or path.startswith("/api/openapi"):
        return False
    # Packaged SPA (§20.3): non-API paths are static UI (index.html, /assets,
    # client-side routes) — public, exactly like the Vite dev server serves them
    # in development. All /api/* paths (including the SSE stream) still require
    # an authenticated session.
    if not path.startswith("/api/"):
        return False
    # POST /api/session is the session-creation endpoint: it authenticates at
    # the route level (bearer, or dev loopback auto-login) because no session
    # exists yet. GET/DELETE on /api/session require an authenticated session.
    return not (path == "/api/session" and method == "POST")


def create_app(settings: AgoraSettings | None = None) -> FastAPI:
    if settings is None:
        settings = load_settings()
    # Safety gate: refuse to serve with an unsafe configuration (SEC-1/SEC-4,
    # and §16.1 token policy: placeholder tokens rejected, prod requires a
    # real >= 32-byte token).
    settings.validate_safety()

    # Zero-friction dev loopback auto-login (user policy): dev with no
    # configured token gets one generated at startup — the token stays the
    # canonical credential (bearer works for API clients), and dev auto-login
    # removes the need to paste it for the browser. Prod always requires an
    # explicit token (validate_safety).
    operator_token = settings.AGORA_OPERATOR_TOKEN or generate_token()
    if not settings.AGORA_OPERATOR_TOKEN:
        logger.warning(
            "AGORA_OPERATOR_TOKEN not set — dev auto-login enabled; generated "
            "bearer token for this process: %s (dev only; set AGORA_OPERATOR_TOKEN "
            "for real deployments)",
            operator_token,
        )
    auth = AuthService(operator_token=operator_token, lifetime_s=settings.AGORA_SESSION_LIFETIME_S)
    allowed_hosts = allowed_hosts_from(settings)
    allowed_origins = allowed_origins_from(settings)
    dev_autologin = settings.is_dev and settings.AGORA_DEV_AUTOLOGIN

    app = FastAPI(
        title="Agora",
        version=__version__,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )
    app.state.settings = settings
    app.state.auth = auth
    app.state.allowed_hosts = allowed_hosts
    app.state.allowed_origins = allowed_origins
    app.state.dev_autologin = dev_autologin

    # DB engine + session factory + mutation service (§7.1: the ONLY write path).
    engine = make_engine(settings)
    session_factory = make_session_factory(engine)
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.mutation_service = MutationService(session_factory)
    # ADR-0061 (SOC-3): bounded FORUM session lifecycle service — the
    # demand-driven session creator/closer (0 model calls at close). Wired
    # for any endpoint that opens/closes sessions directly; the §3.3 command
    # controls use its static close path via forum_controls.
    app.state.forum_sessions = ForumSessionService(session_factory, settings)
    app.state.proposals_ballots = ProposalBallotService(session_factory, settings)
    app.state.roles = RoleService(mutation_service=app.state.mutation_service, settings=settings)
    app.state.stances = StanceService(session_factory=session_factory, settings=settings)
    app.state.dynamics_policy = DynamicsPolicyService(session_factory, settings)
    app.state.moderation = ModerationService(session_factory=session_factory, settings=settings)
    # SDX S5 (ADR-SDX-011): operator standing reads + ratings + the
    # intervention A/B eval report (spec §9.2/§9.3/§13).
    app.state.standing = StandingService(session_factory=session_factory, settings=settings)
    app.state.research_authorizations = ResearchAuthorizationService(session_factory, settings)
    app.state.research_launch = ResearchLaunchService(session_factory, settings)
    app.state.research_publication = ResearchPublicationService(session_factory, settings)
    broadcaster = RoomBroadcaster(session_factory, settings)
    app.state.broadcaster = broadcaster

    # ADR-0075 (G1): cross-process DBOS client for post-commit workflow
    # cancellation. The API process owns no live DBOS context (only the worker
    # launches one), so cancellation is issued through DBOSClient, which "talks
    # only to the system database … without registering or running any workflow
    # code itself". lazy=True: no connection at startup; an unreachable system
    # DB degrades the pass to app-state finalization only (the durable fence +
    # reconcile_dead are the guarantee — cancel is a best-effort speed-up).
    from agora.runtime.control_cancellation import CancellationService

    dbos_client = None
    try:
        from dbos import DBOSClient

        dbos_client = DBOSClient(
            system_database_url=settings.DBOS_SYSTEM_DATABASE_URL,
            application_name="agora",
            lazy=True,
        )
    except Exception:  # noqa: BLE001 — cancel degrades to app-state-only
        dbos_client = None
    app.state.dbos_client = dbos_client
    app.state.cancellation = CancellationService(
        session_factory=session_factory,
        dbos_client=dbos_client,
    )

    # Domain errors -> stable machine error bodies (§8.4, §16.2).
    from agora.api import common as _api_common
    from agora.core.errors import DomainError

    async def _domain_error_handler(_req: Request, exc: DomainError) -> JSONResponse:
        return _api_common.domain_error_response(exc)

    app.add_exception_handler(DomainError, _domain_error_handler)  # type: ignore[arg-type]

    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def _lifespan(_app: FastAPI) -> Any:
        _app_lifecycle["started"] = time.time()
        await broadcaster.start()
        # SDX S1 (T1.3): idempotently seed the v1 role catalog + duty
        # instruction versions so operator role endpoints never 404 on an
        # empty catalog. Runs regardless of the feature flag (tables may
        # exist unused, spec §10.3); a failure here is non-fatal (the
        # catalog is re-seeded lazily on first operator use).
        try:
            async with session_factory() as session:
                await _app.state.roles.ensure_catalog(session)
                await session.commit()
        except Exception:  # noqa: BLE001 — non-fatal boot seed
            pass
        try:
            yield
        finally:
            await broadcaster.stop()

    app.router.lifespan_context = _lifespan

    # --- global guards: host validation, then auth, then CSRF -------------------
    app.middleware("http")(make_host_middleware(allowed_hosts))

    @app.middleware("http")
    async def _auth_and_csrf_guard(request: Request, call_next: Any) -> Any:
        from agora.auth import csrf_rejection_response

        path = request.url.path
        if _needs_auth(path, request.method):
            if not request_auth_ok(request, auth):
                return unauthorized_response()
            if not check_csrf(request, auth, allowed_origins):
                return csrf_rejection_response()
        return await call_next(request)

    # --- routes -------------------------------------------------------------------

    @app.get("/api/health/live")
    async def health_live() -> dict[str, str]:
        """Minimal process liveness — unauthenticated (§16.1/§16.2)."""
        return {"status": "ok", "uptime_s": f"{time.time() - _app_lifecycle['started']:.0f}"}

    @app.get("/api/version")
    async def version() -> dict[str, str]:
        """Minimal version info — unauthenticated."""
        return {"name": "agora", "version": __version__}

    @app.get("/api/health", response_model=HealthStatus)
    async def health() -> HealthStatus:
        """Authenticated readiness + dependency state (§16.2). Never calls the
        model endpoint in fake mode (T0.3); the auth guard runs above."""
        return HealthStatus(
            status="ok",
            env=settings.AGORA_ENV,
            model_fake=settings.model_is_fake,
            search_provider=settings.AGORA_SEARCH_PROVIDER,
            database=_probe_database(settings),
        )

    @app.post("/api/session")
    async def create_session(request: Request) -> JSONResponse:
        """Create a browser session (§16.2). Auth: bearer (any env), or dev
        loopback auto-login (no bearer, dev only — user policy). Session
        authentication is exempt from Idempotency-Key (§16.2)."""
        response = JSONResponse(content={"session": True})
        bearer, _cookie = extract_credentials(request)
        bearer_ok = auth.verify_token(bearer)
        if not bearer_ok and not dev_autologin:
            return unauthorized_response()
        if not bearer_ok and not auth.origin_allowed(request.headers.get("origin"), allowed_origins):
            # Dev auto-login path (browser, no bearer): require a valid Origin
            # (CSRF) — the session cookie would otherwise be minted by a
            # cross-site page. Bearer (API client) is exempt: no cookie involved.
            return _csrf_rejection()
        token, expires_at = auth.create_session()
        response.headers["X-Session-Expires-At"] = f"{expires_at:.0f}"
        response.set_cookie(
            "agora_session",
            token,
            samesite="strict",
            httponly=True,
            secure=is_secure_request(request),
            max_age=auth.lifetime_s,
            path="/",
        )
        return response

    @app.get("/api/session")
    async def inspect_session(request: Request) -> dict[str, bool]:
        """Inspect the browser session (auth guard above; cookie or bearer)."""
        valid = auth.session_valid(request_session_token(request))
        return {"session": valid, "authenticated": True}

    # T2.2 routers (config/rooms/runs; all under the auth+CSRF middleware).
    app.include_router(model_profiles_router)
    app.include_router(capability_reports_router)
    app.include_router(model_lineages_router)
    app.include_router(agents_router)
    app.include_router(rooms_router)
    app.include_router(commands_router)
    app.include_router(activations_router)
    app.include_router(claims_router)
    app.include_router(social_router)
    app.include_router(telemetry_router)
    app.include_router(operator_router)

    @app.delete("/api/session")
    async def logout(request: Request) -> JSONResponse:
        """T-AUTH-1: logout invalidates the session server-side. The CSRF
        guard above requires a valid Origin for this cookie-auth state change."""
        cookie = request_session_token(request)
        invalidated = auth.invalidate(cookie)
        response = JSONResponse(content={"session": False, "invalidated": invalidated})
        if invalidated:
            response.delete_cookie("agora_session", path="/")
        return response

    # --- packaged frontend (§20.3: serve the production SPA from the API) -------
    # Only active when AGORA_FRONTEND_DIR points at a built frontend (index.html).
    # Development (empty setting) is unchanged — the Vite dev server serves the UI.
    # These routes are registered LAST so every /api route above wins; and only
    # non-API paths reach them, so no authenticated endpoint is shadowed.
    _frontend_dir = Path(settings.AGORA_FRONTEND_DIR) if settings.AGORA_FRONTEND_DIR else None
    if _frontend_dir is not None and (_frontend_dir / "index.html").is_file():
        from starlette.responses import FileResponse as _FileResponse  # noqa: PLC0415
        from starlette.staticfiles import StaticFiles  # noqa: PLC0415

        _index = _frontend_dir / "index.html"
        _assets = _frontend_dir / "assets"
        if _assets.is_dir():
            app.mount("/assets", StaticFiles(directory=_assets), name="spa-assets")

        @app.get("/", include_in_schema=False)
        async def _spa_index() -> _FileResponse:
            return _FileResponse(_index)

        @app.get("/{spa_path:path}", include_in_schema=False)
        async def _spa_fallback(spa_path: str) -> _FileResponse:
            # Client-side-routing fallback (§20.3): any non-API, non-asset GET
            # returns index.html; the SPA router resolves the rest. A real file
            # that exists (e.g. favicon, robots) is served verbatim.
            candidate = (_frontend_dir / spa_path).resolve()
            if candidate.is_file() and _frontend_dir.resolve() in candidate.parents:
                return _FileResponse(candidate)
            return _FileResponse(_index)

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
        loop = asyncio.new_event_loop()
        try:
            conn = loop.run_until_complete(
                asyncpg.connect(
                    host=_host_of(url),
                    port=_port_of(url),
                    user=_userinfo(url),
                    database=_db_of(url),
                    timeout=2,
                )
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
