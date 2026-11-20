"""Offline guard pytest wiring (spec §21.1, T0.6).

Ordinary tests (unit/integration/api) run with network DENIED: any TCP
connection to a destination other than the designated database is blocked,
even when environment variables point at real services (e.g. :8090).
Explicit live invocations (`-m live_model` / `-m live_net`) are excluded from
ordinary runs by addopts AND gated here: they skip unless the operator has
authorized via AGORA_LIVE=1 + AGORA_LIVE_AUTH (see agora.live_preflight).
Policy lives in `agora.offline_guard` so it is importable without pytest.
"""

from __future__ import annotations

import socket

import pytest

from agora.live_preflight import LiveNotAuthorized, require_live
from agora.offline_guard import guarding_socket_create_connection


@pytest.fixture(autouse=True)
def offline_guard(request, monkeypatch):
    markers = {m.name for m in request.node.iter_markers()}
    if markers & {"live_model", "live_net"}:
        # Explicit live invocation path: proceed only with operator authorization.
        try:
            require_live("model" if "live_model" in markers else "net")
        except LiveNotAuthorized as e:
            pytest.skip(f"live invocation not authorized: {e}")
        yield
        return

    monkeypatch.setattr(
        socket,
        "create_connection",
        guarding_socket_create_connection(socket.create_connection),
        raising=False,
    )
    yield
