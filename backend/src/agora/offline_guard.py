"""Offline guard core (spec §21.1, T0.6) — importable by tests and tooling.

`tests/conftest.py` installs the socket patch via the pytest fixture; this
module holds the policy (designated destinations) and the error type so it
can be imported without pytest.
"""

from __future__ import annotations

import socket
from collections.abc import Callable

# Designated destinations for ordinary tests (spec §21.1): the compose
# PostgreSQL only (ADR-0002 host port). Fake model/search/HTTP are in-process.
_DB_HOSTS = {"127.0.0.1", "::1", "localhost"}
_DB_PORT = 5435


class NetworkDeniedError(RuntimeError):
    """Raised by the offline guard when an ordinary test tries a non-designated TCP destination."""


def is_designated(host: str, port: int) -> bool:
    """Is (host, port) a permitted ordinary-test destination?"""
    return host.lower() in _DB_HOSTS and port == _DB_PORT


def guarding_socket_create_connection(
    real_create_connection: Callable[..., socket.socket],
) -> Callable[..., socket.socket]:
    """Wrap `socket.create_connection` to deny non-designated destinations."""

    def guarded_create_connection(
        address: tuple[str, int],
        timeout: float | None = None,
        *args: object,
        **kwargs: object,
    ) -> socket.socket:
        host = address[0]
        port = int(address[1])
        if not is_designated(host, port):
            raise NetworkDeniedError(
                f"offline guard: ordinary test blocked TCP connection to {host}:{port} "
                "(only the designated database 127.0.0.1:5435 is permitted; "
                "live endpoints require an explicit authorized invocation)"
            )
        return real_create_connection((host, port, *args), timeout=timeout, **kwargs)

    return guarded_create_connection
