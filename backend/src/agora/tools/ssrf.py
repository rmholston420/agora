"""T5.1 / §12.3 — hardened-transport policy (pure: no I/O).

Everything that decides *whether* a destination may be reached lives here so
the decision is testable without a network:

* `parse_public_url` — §12.3(1)/(2): only `http`/`https`, ports 80/443 by
  default, no embedded credentials, no ambiguous hosts, no malformed URLs or
  unsupported encodings.
* `validate_address` — §12.3(3)/(4): every resolved IPv4/IPv6 address (including
  IPv4-mapped IPv6 forms) must be public. Private, loopback, link-local, CGNAT,
  multicast, unspecified, reserved, and metadata destinations are denied, plus
  any explicitly denied CIDR.
* `resolve_and_validate` — §12.3(5)/(6): resolve once, validate EVERY returned
  address, and return the exact address to connect to. The fetcher connects to
  this pinned address (never re-resolving), so DNS rebinding cannot swap the
  validated address out for a private one (T-SSRF-3).

Errors carry a redacted location (§12.3(16)): `scheme://host:port` only — never
the path, query, fragment, or any credentials (those are rejected at parse
time, but the path/query may still be sensitive).
"""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal
from urllib.parse import urlsplit

#: §12.3(1): only http/https; these ports by default.
ALLOWED_SCHEMES = ("http", "https")
DEFAULT_PORTS = {"http": 80, "https": 443}

#: Explicit deny-list CIDRs (operator-configured via
#: `AGORA_FETCH_DENY_NETWORKS`). The built-in classes below are always denied.
_CGNAT = ipaddress.ip_network("100.64.0.0/10")
_METADATA = ipaddress.ip_network("169.254.169.254/32")

_AnyAddress = ipaddress.IPv4Address | ipaddress.IPv6Address
_AnyNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network
#: A (host, port) destination pair — the §12.2 fixed-service pin.
_DestPair = tuple[str, int]
#: A resolver returns addrinfo-shaped rows: (family, socket_type, proto,
#: canonname, sockaddr). `socket.getaddrinfo` yields exactly this; tests
#: supply the same shape (sockaddr is `(address, port)` for IPv4 and
#: `(address, port, flowinfo, scopeid)` for IPv6 — only the first element is
#: read).
Resolver = Callable[[str, int], list[tuple[int, int, int, str, tuple[Any, ...]]]]


class TransportDenyCode:
    """Stable machine-readable deny codes (§7 error taxonomy)."""

    MALFORMED_URL = "malformed_url"
    UNSUPPORTED_SCHEME = "unsupported_scheme"
    EMBEDDED_CREDENTIALS = "embedded_credentials"
    AMBIGUOUS_HOST = "ambiguous_host"
    NON_DEFAULT_PORT = "non_default_port"
    PRIVATE_ADDRESS = "private_address"
    DENIED_ADDRESS = "denied_address"
    UNSUPPORTED_ADDRESS = "unsupported_address"
    NO_RESOLVED_ADDRESSES = "no_resolved_addresses"
    RESOLVE_FAILED = "resolve_failed"
    LOCAL_NOT_ALLOWED = "local_not_allowed"
    TOO_MANY_REDIRECTS = "too_many_redirects"


class TransportDenyError(RuntimeError):
    """A §12.3 policy denial. `code` is one of `TransportDenyCode`; the message
    is redacted (no path/query/credentials)."""

    def __init__(self, code: str, location: str, detail: str = "") -> None:
        self.code = code
        self.location = location
        msg = f"{code}: {location}"
        if detail:
            msg += f" ({detail})"
        super().__init__(msg)


@dataclass(frozen=True)
class ParsedUrl:
    """A validated public URL. `port` is always the effective port."""

    scheme: Literal["http", "https"]
    host: str
    port: int
    raw: str


def _redacted(scheme: str, host: str, port: int) -> str:
    return f"{scheme}://{host}:{port}"


def _parse_literal(host: str) -> _AnyAddress | None:
    """Return the address if `host` is a numeric IP literal, else None (a name)."""
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        return None


def parse_public_url(
    url: str,
    *,
    allow_local: bool = False,
    pinned_destination: _DestPair | None = None,
) -> ParsedUrl:
    """§12.3(1)/(2): parse and reject before any network contact.

    `allow_local` is the TEST-FIXTURE exemption (§12.3 note): loopback hosts
    are admitted only under test configuration; production startup rejects it.

    `pinned_destination` is the §12.2 `fixed_search_service` pin: an
    operator-configured (host, port) pair whose exact destination is admitted
    outside the public 80/443 policy (e.g. loopback SearXNG). Matching is an
    EXACT host+port equality on the parsed result — a different path on the
    same host is still allowed here (the fixed service constrains its route
    itself), but a different port is not.
    """
    if not isinstance(url, str) or not url:
        raise TransportDenyError(TransportDenyCode.MALFORMED_URL, "unknown", "empty url")
    try:
        parts = urlsplit(url)
    except ValueError as e:  # urllib rejects some malformed inputs
        raise TransportDenyError(TransportDenyCode.MALFORMED_URL, "unknown", str(e)) from e

    scheme_raw = (parts.scheme or "").lower()
    if scheme_raw == "http":
        scheme: Literal["http", "https"] = "http"
    elif scheme_raw == "https":
        scheme = "https"
    else:
        raise TransportDenyError(
            TransportDenyCode.UNSUPPORTED_SCHEME, scheme_raw or "unknown", "only http/https"
        )

    # §12.3(2): reject embedded credentials outright (user or password set).
    if parts.username is not None or parts.password is not None:
        raise TransportDenyError(TransportDenyCode.EMBEDDED_CREDENTIALS, f"{scheme}://<redacted>")

    host = parts.hostname
    if not host:
        raise TransportDenyError(TransportDenyCode.AMBIGUOUS_HOST, f"{scheme}://", "missing host")
    # Ambiguous hosts: a port is explicit only via `port`; a bare label that
    # looks like a literal IP must be a VALID one (reject IPv6 with zone, IPv4
    # with junk, hex/octal tricks).
    if host.startswith("["):  # urlsplit kept brackets → malformed IPv6 host
        raise TransportDenyError(TransportDenyCode.AMBIGUOUS_HOST, f"{scheme}://{host}")
    host = host.lower()
    if host.endswith("."):
        host = host.rstrip(".")  # trailing-dot FQDN is canonical, not ambiguous
    if not host or any(c in host for c in " \t\n\r/\\@:"):
        raise TransportDenyError(TransportDenyCode.AMBIGUOUS_HOST, f"{scheme}://{host}")
    if len(host) > 253:
        raise TransportDenyError(TransportDenyCode.AMBIGUOUS_HOST, f"{scheme}://{host}", "too long")
    literal = _parse_literal(host)
    if literal is not None and literal.version == 6 and "%" in host:
        raise TransportDenyError(TransportDenyCode.AMBIGUOUS_HOST, f"{scheme}://{host}", "zone id")

    port = parts.port  # None unless explicitly present
    if port is None:
        port = DEFAULT_PORTS[scheme]
    if not (1 <= port <= 65535):
        raise TransportDenyError(TransportDenyCode.MALFORMED_URL, f"{scheme}://{host}", "bad port")
    if port != DEFAULT_PORTS[scheme]:
        # §12.3(1): ports 80/443 *by default*. Two narrow exemptions:
        # (a) the test-fixture exemption admits a non-default port for
        # LOOPBACK hosts only (fixtures cannot bind privileged ports);
        # (b) the §12.2 fixed-service pin admits its exact (host, port).
        loopback_literal = _parse_literal(host)
        fixture_ok = (
            allow_local
            and host == "localhost"
            and not (loopback_literal is not None and loopback_literal.is_loopback)
        )
        pinned_ok = pinned_destination is not None and (host, port) == pinned_destination
        if not (fixture_ok or pinned_ok):
            raise TransportDenyError(
                TransportDenyCode.NON_DEFAULT_PORT,
                _redacted(scheme, host, port),
                f"expected {DEFAULT_PORTS[scheme]}",
            )
    return ParsedUrl(scheme=scheme, host=host, port=port, raw=url)


def validate_address(ip: _AnyAddress) -> None:
    """§12.3(3)/(4): deny every non-public address, including mapped forms."""
    if ip.version == 6 and ip.ipv4_mapped is not None:
        # Validate the embedded address: ::ffff:10.0.0.1 is private via 10/8.
        validate_address(ip.ipv4_mapped)
        return
    reasons = [
        name
        for name, flag in (
            ("loopback", ip.is_loopback),
            ("link_local", ip.is_link_local),
            ("multicast", ip.is_multicast),
            ("unspecified", ip.is_unspecified),
            ("reserved", ip.is_reserved),
            ("private", ip.is_private),
        )
        if flag
    ]
    if reasons:
        raise TransportDenyError(TransportDenyCode.PRIVATE_ADDRESS, f"addr:{ip}", ",".join(reasons))
    if ip.version == 4 and (ip in _CGNAT or ip in _METADATA):
        raise TransportDenyError(TransportDenyCode.DENIED_ADDRESS, f"addr:{ip}", "cgnat/metadata")
    if ip.version == 6 and ip in ipaddress.ip_network("::ffff:0:0/96"):
        # Unspecified mapped form — the mapped branch above catches any with an
        # embedded address; this catches the bare one.
        raise TransportDenyError(TransportDenyCode.PRIVATE_ADDRESS, f"addr:{ip}", "mapped")


def validate_resolved(
    host: str,
    port: int,
    address: _AnyAddress,
    *,
    allow_local: bool = False,
    deny_networks: tuple[_AnyNetwork, ...] = (),
    pinned: _DestPair | None = None,
) -> None:
    """§12.3(4) + the test-fixture exemption + the §12.2 fixed-service pin.

    `allow_local` (test configuration only) admits loopback so fixtures can
    run local servers. `pinned` is the operator-pinned fixed-service
    destination: EXACT (host, port) equality admits it at the resolve stage
    even when the address is loopback (the internal SearXNG); the pin is the
    decision and is loopback-scoped — it never admits a non-loopback address
    and never covers another host/port. Both exemptions are narrow: explicit
    `deny_networks` dominate, and everything else is still address-validated.
    """
    for net in deny_networks:
        if address in net:
            raise TransportDenyError(
                TransportDenyCode.DENIED_ADDRESS, f"{host}:{address}", "explicit deny list"
            )
    if allow_local and address.is_loopback:
        # §12.3 note: fixture exemption is loopback ONLY — private/metadata
        # space is still denied, and explicit `deny_networks` dominate (checked
        # above).
        return
    if pinned is not None and (host, port) == pinned and address.is_loopback:
        # §12.2: the fixed service's destination is operator-pinned (derived
        # from settings, never model-supplied) and loopback by SEC-4. The PIN
        # is the decision; an explicit deny still dominates (checked above).
        return
    try:
        validate_address(address)
    except TransportDenyError as e:
        e.location = f"{host}:{address}"
        raise


def resolve_and_validate(
    host: str,
    port: int,
    *,
    allow_local: bool = False,
    deny_networks: tuple[_AnyNetwork, ...] = (),
    pinned: _DestPair | None = None,
    resolver: Resolver | None = None,
) -> _AnyAddress:
    """§12.3(3)/(5)/(6): resolve ONCE, validate EVERY returned address, and
    return the one to connect to.

    `resolver` is injectable (tests bind a fake, including rebinding scenarios);
    production uses `socket.getaddrinfo`. Because the caller connects to the
    returned address and never resolves again, a later rebinding to a private
    address cannot change the validated connection address (T-SSRF-3).
    `pinned` (the §12.2 fixed-service destination) is admitted per address.
    """
    if resolver is None:
        resolver = _system_resolver
    try:
        records = resolver(host, port)
    except OSError as e:
        raise TransportDenyError(TransportDenyCode.RESOLVE_FAILED, f"http://{host}:{port}", str(e)) from e
    addresses: list[_AnyAddress] = []
    for record in records:
        sockaddr = record[4]
        try:
            addresses.append(ipaddress.ip_address(sockaddr[0].split("%")[0]))
        except ValueError as e:
            raise TransportDenyError(
                TransportDenyCode.UNSUPPORTED_ADDRESS, f"http://{host}:{port}", "unparseable address"
            ) from e
    if not addresses:
        raise TransportDenyError(TransportDenyCode.NO_RESOLVED_ADDRESSES, f"http://{host}:{port}")
    # §12.3(3): validate EVERY resolved address — a single record that is
    # public does not launder a second record that is not.
    for addr in addresses:
        validate_resolved(
            host, port, addr, allow_local=allow_local, deny_networks=deny_networks, pinned=pinned
        )
    return addresses[0]


def _system_resolver(host: str, port: int) -> list[tuple[int, int, int, str, tuple[Any, ...]]]:
    out: list[tuple[int, int, int, str, tuple[Any, ...]]] = []
    for family, sock_type, proto, canonname, sockaddr in socket.getaddrinfo(
        host, port, type=socket.SOCK_STREAM
    ):
        out.append((family, sock_type, proto, canonname, tuple(sockaddr)))
    return out


__all__ = [
    "ALLOWED_SCHEMES",
    "DEFAULT_PORTS",
    "ParsedUrl",
    "TransportDenyCode",
    "TransportDenyError",
    "parse_public_url",
    "resolve_and_validate",
    "validate_address",
    "validate_resolved",
]
