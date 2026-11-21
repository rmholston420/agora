"""Operator authentication and browser sessions (spec §16.1, T2.1).

Single-operator model: one random token (>= 32 bytes) is THE credential.
Two transports are supported:

- bearer:  ``Authorization: Bearer <token>`` — API clients and tests.
- cookie:  ``agora_session=<session-jti>`` HttpOnly SameSite=Strict cookie
  — normal browser requests and SSE. The cookie value is a random session
  token; only its SHA-256 is stored. The operator token itself is never put
  in a URL or browser storage.

Browser protection (T-AUTH-1):
- state-changing cookie-authenticated requests require a valid Origin from
  the approved set (Vite dev proxy / same-origin production);
- host-header validation rejects unapproved hostnames (400);
- logout invalidates the session server-side (bounded lifetime as a floor);
- loopback HTTP development is the explicit exception to Secure cookies —
  ``Secure`` is set only under HTTPS deployments.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse

from fastapi import Request
from starlette.responses import JSONResponse

if TYPE_CHECKING:
    from agora.settings import AgoraSettings
from starlette.status import (
    HTTP_400_BAD_REQUEST,
    HTTP_401_UNAUTHORIZED,
    HTTP_403_FORBIDDEN,
)

STATE_CHANGING = frozenset({"POST", "PUT", "PATCH", "DELETE"})

SESSION_COOKIE = "agora_session"

#: Tokens that must never be accepted as the operator credential (§16.1:
#: "Reject placeholder/example tokens").
_PLACEHOLDER_TOKENS = frozenset(
    {
        "empty",
        "changeme",
        "change-me",
        "your-token",
        "your_token",
        "your-token-here",
        "token",
        "secret",
        "password",
        "placeholder",
        "example",
        "agora",
        "dev",
        "none",
        "null",
    }
)

_PLACEHOLDER_MARKERS = ("placeholder", "example", "changeme", "change-me", "replace-me", "xxxx")


def is_placeholder_token(token: str) -> bool:
    t = token.strip().lower()
    if t in _PLACEHOLDER_TOKENS:
        return True
    if any(marker in t for marker in _PLACEHOLDER_MARKERS):
        return True
    # Repetitive / all-same-char "secrets" (e.g. "aaaa…") are placeholders too.
    return len(t) >= 16 and len(set(t)) <= 2


def generate_token() -> str:
    """A fresh 32-byte (256-bit) random token as 64 hex chars."""
    return secrets.token_hex(32)


@dataclass(frozen=True)
class SessionRecord:
    token_hash: str
    created_at: float
    expires_at: float


class AuthService:
    """In-memory operator session store + token policy.

    One instance per process (the API is single-process, loopback-only,
    SEC-1). Session records survive only for the process lifetime AND the
    configured lifetime (whichever is shorter) — bounded as required by
    §16.1. Invalidation is O(1) (pop). The stored value is a hash, so a
    process memory dump does not yield live session tokens.
    """

    def __init__(self, *, operator_token: str, lifetime_s: int) -> None:
        self._token = operator_token.encode("utf-8")
        self._lifetime_s = int(lifetime_s)
        self._sessions: dict[str, SessionRecord] = {}

    # --- token ----------------------------------------------------------------

    @property
    def operator_token(self) -> str:
        return self._token.decode("utf-8")

    @property
    def lifetime_s(self) -> int:
        return self._lifetime_s

    def verify_token(self, candidate: str | None) -> bool:
        """Constant-time comparison; empty/None never matches."""
        if not candidate:
            return False
        return hmac.compare_digest(candidate.encode("utf-8"), self._token)

    # --- sessions ---------------------------------------------------------------

    def create_session(self) -> tuple[str, float]:
        """Return (session_token, expires_at)."""
        now = time.time()
        token = secrets.token_urlsafe(32)
        record = SessionRecord(token_hash=_sha256(token), created_at=now, expires_at=now + self._lifetime_s)
        self._sessions[record.token_hash] = record
        return token, record.expires_at

    def session_valid(self, session_token: str | None) -> bool:
        if not session_token:
            return False
        record = self._sessions.get(_sha256(session_token))
        if record is None:
            return False
        if record.expires_at <= time.time():
            self._sessions.pop(record.token_hash, None)
            return False
        return True

    def invalidate(self, session_token: str | None) -> bool:
        """Logout: server-side invalidation. True if a live session existed."""
        if not session_token:
            return False
        key = _sha256(session_token)
        record = self._sessions.get(key)
        if record is None or record.expires_at <= time.time():
            return False
        self._sessions.pop(key, None)
        return True

    def active_count(self) -> int:
        now = time.time()
        # Opportunistic sweep keeps the dict bounded.
        expired = [k for k, r in self._sessions.items() if r.expires_at <= now]
        for k in expired:
            self._sessions.pop(k, None)
        return len(self._sessions)

    # --- origins -----------------------------------------------------------------

    @staticmethod
    def origin_allowed(origin: str | None, allowed: frozenset[str]) -> bool:
        """§16.1: validate Origin for state-changing cookie-auth requests."""
        if not origin:
            return False
        try:
            netloc = urlparse(origin).netloc.lower()
        except ValueError:
            return False
        if not netloc:
            return False
        return netloc in allowed

    def session_cookie_kwargs(self, *, secure: bool) -> dict[str, str | bool | int]:
        return {
            "samesite": "strict",
            "httponly": True,
            "secure": secure,
            "max_age": self._lifetime_s,
            "path": "/",
        }


def _sha256(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# --- FastAPI dependencies --------------------------------------------------------


def extract_credentials(request: Request) -> tuple[str | None, str | None]:
    """Return (bearer_token, cookie_session_token) from the request."""
    auth = request.headers.get("authorization", "")
    bearer: str | None = None
    if auth.lower().startswith("bearer "):
        bearer = auth[7:].strip() or None
    cookie = request.cookies.get(SESSION_COOKIE)
    return bearer, cookie


def is_secure_request(request: Request) -> bool:
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"


def unauthorized_response() -> JSONResponse:
    return JSONResponse(
        status_code=HTTP_401_UNAUTHORIZED,
        content={"code": "unauthorized", "message": "insufficient authorization for this operation"},
    )


def host_allowed(request: Request, allowed_hosts: frozenset[str]) -> bool:
    """§16.1: Host-header validation must prevent unapproved hostnames."""
    host = request.headers.get("host", "").lower()
    if not host:
        return False
    return host in allowed_hosts


def make_host_middleware(allowed_hosts: frozenset[str]) -> Callable[[Request, Any], Any]:
    """Middleware factory: 400 for unapproved Host headers (all paths)."""

    async def host_validation_middleware(request: Request, call_next: Any) -> Any:
        if not host_allowed(request, allowed_hosts):
            return JSONResponse(
                status_code=HTTP_400_BAD_REQUEST,
                content={"code": "invalid_host", "message": "unapproved host header"},
            )
        return await call_next(request)

    return host_validation_middleware


def check_csrf(request: Request, service: AuthService, allowed_origins: frozenset[str]) -> bool:
    """T-AUTH-1: a state-changing request authenticated BY COOKIE must carry
    a valid Origin. Bearer-only requests are exempt (no cookie to protect)."""
    if request.method not in STATE_CHANGING:
        return True
    _bearer, cookie = extract_credentials(request)
    if cookie is None:
        # No cookie presented: bearer (or unauthenticated -> 401 later) is fine.
        return True
    return service.origin_allowed(request.headers.get("origin"), allowed_origins)


def csrf_rejection_response() -> JSONResponse:
    return JSONResponse(
        status_code=HTTP_403_FORBIDDEN,
        content={"code": "csrf_rejected", "message": "origin validation failed for state-changing request"},
    )


def request_auth_ok(request: Request, service: AuthService) -> bool:
    """Bearer token OR live session cookie (never URL/localStorage tokens)."""
    bearer, cookie = extract_credentials(request)
    if service.verify_token(bearer):
        return True
    return service.session_valid(cookie)


def request_session_token(request: Request) -> str | None:
    return request.cookies.get(SESSION_COOKIE)


def allowed_hosts_from(settings: AgoraSettings) -> frozenset[str]:
    """Approved Host header values: the API origin plus the dev frontend
    (Vite proxies /api, so the browser's Host is the frontend port)."""
    api = f"{settings.AGORA_API_HOST}:{settings.AGORA_API_PORT}"
    hosts = {api.lower(), f"localhost:{settings.AGORA_API_PORT}"}
    if settings.AGORA_ENV == "dev":
        # Vite dev server default (T0.4) proxies /api to this backend; the
        # request Host header is the frontend origin, not the API's.
        hosts.add("127.0.0.1:8401")
        hosts.add("localhost:8401")
    for extra in settings.extra_host_entries():
        hosts.add(extra.lower())
    return frozenset(hosts)


def allowed_origins_from(settings: AgoraSettings) -> frozenset[str]:
    """Approved Origin values (no scheme): API origin + dev frontend origin
    (+ explicit AGORA_ALLOWED_ORIGINS). Same-origin production = just the API
    origin."""
    origins = {f"{settings.AGORA_API_HOST}:{settings.AGORA_API_PORT}".lower()}
    if settings.AGORA_ENV == "dev":
        # Vite dev server default (T0.4) proxies /api to this backend.
        origins.add("127.0.0.1:8401")
        origins.add("localhost:8401")
    for extra in settings.extra_origin_entries():
        origins.add(extra.lower())
    return frozenset(origins)
