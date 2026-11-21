"""T5.1 / §12.3 — hardened-transport policy (pure, no I/O).

Covers T-SSRF-1 (address classes, including mapped forms), URL-credential and
malformed-URL rejections, the DNS-pinning contract (validate every resolved
address; connect target = the validated address), the loopback fixture
exemption, and explicit deny-list dominance.
"""

from __future__ import annotations

import ipaddress
import socket

import pytest

from agora.tools.ssrf import (
    TransportDenyCode,
    TransportDenyError,
    parse_public_url,
    resolve_and_validate,
)


def _addr(s: str):
    return ipaddress.ip_address(s)


def _resolver(*addresses: str):
    """Build a fake resolver returning one record per address."""

    def _resolve(host: str, port: int):
        out = []
        for a in addresses:
            if ":" in a:  # IPv6 sockaddr carries flowinfo/scopeid
                out.append((socket.AF_INET6, socket.SOCK_STREAM, 6, "", (a, port, 0, 0)))
            else:
                out.append((socket.AF_INET, socket.SOCK_STREAM, 6, "", (a, port)))
        return out

    return _resolve


# ---------------------------------------------------------------- T-SSRF-1


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",  # loopback
        "10.0.0.5",  # private (10/8)
        "172.16.0.1",  # private (172.16/12)
        "192.168.1.10",  # private (192.168/16)
        "100.64.0.1",  # CGNAT
        "169.254.169.254",  # link-local + cloud metadata
        "224.0.0.1",  # multicast
        "0.0.0.0",  # unspecified
        "::1",  # v6 loopback
        "fe80::1",  # v6 link-local
        "ff02::1",  # v6 multicast
        "::",  # v6 unspecified
        # IPv4-mapped IPv6 forms — the embedded address must still be denied
        "::ffff:127.0.0.1",
        "::ffff:10.0.0.1",
        "::ffff:192.168.0.9",
        "::ffff:100.64.1.1",
    ],
)
def test_private_and_special_addresses_denied(address: str) -> None:
    with pytest.raises(TransportDenyError) as e:
        resolve_and_validate("host.example", 80, resolver=_resolver(address))
    assert e.value.code in (
        TransportDenyCode.PRIVATE_ADDRESS,
        TransportDenyCode.DENIED_ADDRESS,
    )


@pytest.mark.parametrize(
    "address",
    [
        "93.184.216.34",  # public IPv4
        "2001:4860:4860::8888",  # public IPv6
    ],
)
def test_public_addresses_allowed(address: str) -> None:
    got = resolve_and_validate("host.example", 80, resolver=_resolver(address))
    assert got == _addr(address)


def test_mixed_records_one_bad_denies_all() -> None:
    # §12.3(3): a single public record does NOT launder a private second one.
    with pytest.raises(TransportDenyError) as e:
        resolve_and_validate("host.example", 80, resolver=_resolver("1.2.3.4", "::ffff:10.0.0.1"))
    assert e.value.code == TransportDenyCode.PRIVATE_ADDRESS


def test_resolve_failure_is_typed() -> None:
    def _nx(host: str, port: int):
        raise OSError("Name or service not known")

    with pytest.raises(TransportDenyError) as e:
        resolve_and_validate("nope.invalid", 80, resolver=_nx)
    assert e.value.code == TransportDenyCode.RESOLVE_FAILED
    # Redaction: the message carries the host, never a secret.
    assert "nope.invalid" in str(e.value)


def test_no_resolved_addresses_denied() -> None:
    with pytest.raises(TransportDenyError) as e:
        resolve_and_validate("empty.example", 80, resolver=lambda h, p: [])
    assert e.value.code == TransportDenyCode.NO_RESOLVED_ADDRESSES


def test_explicit_deny_networks_dominated() -> None:
    deny = (ipaddress.ip_network("93.184.0.0/16"),)
    with pytest.raises(TransportDenyError) as e:
        resolve_and_validate("host.example", 80, deny_networks=deny, resolver=_resolver("93.184.216.34"))
    assert e.value.code == TransportDenyCode.DENIED_ADDRESS


# ------------------------------------------------- the fixture exemption


def test_fixture_admits_loopback_only() -> None:
    got = resolve_and_validate("localhost", 8400, allow_local=True, resolver=_resolver("127.0.0.1"))
    assert got == _addr("127.0.0.1")


def test_fixture_does_not_admit_private_space() -> None:
    for address in ("10.0.0.5", "169.254.169.254"):
        with pytest.raises(TransportDenyError):
            resolve_and_validate("fixture.example", 80, allow_local=True, resolver=_resolver(address))


def test_explicit_deny_dominates_fixture_loopback() -> None:
    deny = (ipaddress.ip_network("127.0.0.0/8"),)
    with pytest.raises(TransportDenyError) as e:
        resolve_and_validate(
            "localhost",
            8400,
            allow_local=True,
            deny_networks=deny,
            resolver=_resolver("127.0.0.1"),
        )
    assert e.value.code == TransportDenyCode.DENIED_ADDRESS


# ------------------------------------------------------- URL parsing (§12.3 1-2)


def test_scheme_and_port_policy() -> None:
    for url, code in [
        ("ftp://example.com/", TransportDenyCode.UNSUPPORTED_SCHEME),
        ("file:///etc/passwd", TransportDenyCode.UNSUPPORTED_SCHEME),
        ("gopher://example.com/", TransportDenyCode.UNSUPPORTED_SCHEME),
        ("http://example.com:8080/", TransportDenyCode.NON_DEFAULT_PORT),
        ("https://example.com:8443/", TransportDenyCode.NON_DEFAULT_PORT),
    ]:
        with pytest.raises(TransportDenyError) as e:
            parse_public_url(url)
        assert e.value.code == code, url


def test_embedded_credentials_rejected() -> None:
    for url in (
        "https://user:pass@example.com/",
        "http://user@example.com/",
        "http://:pass@example.com/",
    ):
        with pytest.raises(TransportDenyError) as e:
            parse_public_url(url)
        assert e.value.code == TransportDenyCode.EMBEDDED_CREDENTIALS
        # §12.3(16): redacted — never the credential material
        assert "user" not in str(e.value) or "pass" not in str(e.value)


def test_malformed_urls_rejected() -> None:
    for url in (
        "http://exa mple.com/",
        "http://[::1]:8080/",  # unbracketable host from urlsplit
        "http://[fe80::1%eth0]/",  # zone id
        "http://",
    ):
        with pytest.raises(TransportDenyError):
            parse_public_url(url)


def test_valid_public_urls_parse() -> None:
    p = parse_public_url("http://example.com/path?x=1")
    assert (p.scheme, p.host, p.port) == ("http", "example.com", 80)
    p = parse_public_url("https://EXAMPLE.com.")
    assert (p.scheme, p.host, p.port) == ("https", "example.com", 443)


def test_fixture_admits_nondefault_port_for_localhost_only() -> None:
    p = parse_public_url("http://localhost:8400/x", allow_local=True)
    assert (p.host, p.port) == ("localhost", 8400)
    for url in ("http://127.0.0.1:8400/x", "http://10.0.0.1:8400/x"):
        with pytest.raises(TransportDenyError) as e:
            parse_public_url(url, allow_local=True)
        assert e.value.code == TransportDenyCode.NON_DEFAULT_PORT


def test_error_text_is_redacted() -> None:
    # §12.3(16): denial text carries host + code, never path/query/credentials.
    e: TransportDenyError
    with pytest.raises(TransportDenyError) as ctx:
        parse_public_url("https://user:pass@example.com/secret/path?token=abc123#frag")
    e = ctx.value
    assert "secret" not in str(e) and "token" not in str(e) and "abc123" not in str(e)
    # and a resolve-stage denial likewise omits anything but host + address
    with pytest.raises(TransportDenyError) as ctx2:
        resolve_and_validate("example.com", 80, resolver=_resolver("::ffff:10.0.0.1"))
    assert "secret" not in str(ctx2.value)


# ------------------------------------------- §12.2 fixed-service pin


def test_pin_admits_exact_destination_at_parse() -> None:
    # §12.2: the operator-pinned (host, port) may use a non-default port.
    parsed = parse_public_url("http://127.0.0.1:8889/search?q=a", pinned_destination=("127.0.0.1", 8889))
    assert (parsed.host, parsed.port) == ("127.0.0.1", 8889)


def test_pin_is_exact_host_and_port() -> None:
    # A different port on the pinned host is NOT the pinned destination.
    with pytest.raises(TransportDenyError) as ctx:
        parse_public_url("http://127.0.0.1:9999/search", pinned_destination=("127.0.0.1", 8889))
    assert ctx.value.code == TransportDenyCode.NON_DEFAULT_PORT
    # And the pin never covers another host.
    with pytest.raises(TransportDenyError) as ctx2:
        parse_public_url("http://10.0.0.5:8889/search", pinned_destination=("127.0.0.1", 8889))
    assert ctx2.value.code == TransportDenyCode.NON_DEFAULT_PORT


def test_pin_requires_loopback_at_resolve() -> None:
    # The pin admits the destination's ADDRESS only when loopback — a pin
    # that (mis)resolves to a private address is still denied (§12.2: the
    # search-service permission is not a general private-network exemption).
    with pytest.raises(TransportDenyError) as ctx:
        resolve_and_validate(
            "127.0.0.1",
            8889,
            pinned=("127.0.0.1", 8889),
            resolver=_resolver("10.9.8.7"),
        )
    assert ctx.value.code == TransportDenyCode.PRIVATE_ADDRESS
    # Loopback resolution is admitted.
    got = resolve_and_validate("127.0.0.1", 8889, pinned=("127.0.0.1", 8889), resolver=_resolver("127.0.0.1"))
    assert got == _addr("127.0.0.1")


def test_explicit_deny_dominates_pin() -> None:
    with pytest.raises(TransportDenyError) as ctx:
        resolve_and_validate(
            "127.0.0.1",
            8889,
            pinned=("127.0.0.1", 8889),
            deny_networks=(ipaddress.ip_network("127.0.0.0/8"),),
            resolver=_resolver("127.0.0.1"),
        )
    assert ctx.value.code == TransportDenyCode.DENIED_ADDRESS
