"""T5.1 / §12.3 — hardened fetch client against REAL local fixture servers.

Acceptance coverage (spec T5.1 + §12.3):
* T-SSRF-2: redirect to a denied (private) destination is refused — every
  hop is revalidated.
* T-SSRF-3: DNS rebinding cannot change the validated connection address —
  the client dials the validated IP; a resolver that flips to a private
  address on the revalidation is denied before any connect.
* T-SSRF-4: proxy environment cannot bypass policy (no proxy is ever read).
* T-SSRF-5: decompression cannot bypass the byte cap (gzip bomb fixture).
* TLS-host: SNI/certificate verification is the ORIGINAL host even though
  the dial target is the pinned IP (fixture CA + fixture cert); a wrong host
  on the same IP fails verification.
* Content-type allowlist (§12.3(12)/(13)): text/html + text/plain pass;
  application/pdf → unsupported_content_type (not silently indexed).
* Byte caps (§12.3(10)), total deadline (§12.3(11)), User-Agent (§12.3(15)),
  redacted errors (§12.3(16)).
"""

from __future__ import annotations

import contextlib
import datetime as _dt
import gzip
import ipaddress
import os
import socket
import ssl
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from agora.offline_guard import allow_fixture_destinations
from agora.tools.transport import FetchOutcome, HardenedFetcher

BODY = b"<html><body><h1>Agora fixture</h1></body></html>"


class _Handler(BaseHTTPRequestHandler):
    server_version = "fixture/1.0"

    def log_message(self, *args: Any) -> None:  # silence
        pass

    def _send(
        self,
        body: bytes,
        content_type: str,
        *,
        encoding: str = "",
    ) -> None:
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        if encoding:
            self.send_header("Content-Encoding", encoding)
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:  # noqa: N802 — http.server naming
        # ADR-0058 keyed-API POST path: echo back the method, the
        # Content-Length, the Authorization header, and the request body so a
        # test can assert the body round-tripped and the credential was sent.
        import json as _json

        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length) if length else b""
        if self.path == "/plain-post":
            # A non-JSON POST response — the §12.3(12) per-use content-type
            # gate must still apply to the POST path, not just GET.
            self._send(b"not a json api response", "text/plain")
            return
        echo = _json.dumps(
            {
                "method": "POST",
                "auth": self.headers.get("Authorization", ""),
                "body": body.decode("utf-8", "replace"),
            }
        ).encode("utf-8")
        self._send(echo, "application/json")

    def _send_chunked(self, chunks: list[bytes], content_type: str, *, encoding: str = "") -> None:
        # No Content-Length: Transfer-Encoding: chunked (CDN default).
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Transfer-Encoding", "chunked")
        if encoding:
            self.send_header("Content-Encoding", encoding)
        self.end_headers()
        for chunk in chunks:
            self.wfile.write(f"{len(chunk):x}\r\n".encode() + chunk + b"\r\n")
        self.wfile.write(b"0\r\n\r\n")

    def do_GET(self) -> None:  # noqa: N802 — http.server naming
        if self.path == "/chunked":
            self._send_chunked([BODY[:20], BODY[20:]], "text/html; charset=utf-8")
        elif self.path == "/chunked-gzip":
            # The run-j failure mode: chunked framing + gzip content-encoding.
            self._send_chunked([gzip.compress(BODY, 9)], "text/html", encoding="gzip")
        elif self.path == "/chunked-ext":
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            self.wfile.write(b"a;foo=bar\r\n" + BODY[:10] + b"\r\n")
            self.wfile.write(f"{len(BODY) - 10:x}\r\n".encode() + BODY[10:] + b"\r\n")
            self.wfile.write(b"0\r\nX-Trailer: ignored\r\n\r\n")
        elif self.path == "/chunked-bad":
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            self.wfile.write(b"ZZ\r\nnope\r\n")
        elif self.path == "/page":
            self._send(BODY, "text/html; charset=utf-8")
        elif self.path == "/plain":
            self._send(b"plain text evidence", "text/plain")
        elif self.path == "/pdf":
            self._send(b"%PDF-1.4 fixture", "application/pdf")
        elif self.path == "/redirect-to-page":
            self.send_response(302)
            self.send_header("Location", "/page")
            self.send_header("Content-Length", "0")
            self.end_headers()
        elif self.path.startswith("/chain-"):
            # /chain-a -> /chain-b -> /chain-c -> /page: three redirect hops.
            nxt = {"a": "b", "b": "c", "c": "page"}[self.path[7:]]
            self.send_response(302)
            self.send_header("Location", "/page" if nxt == "page" else f"/chain-{nxt}")
            self.send_header("Content-Length", "0")
            self.end_headers()
        elif self.path == "/big":
            self._send(b"x" * 6000, "text/plain")  # above the test cap (5000)
        elif self.path == "/gzip-bomb":
            # ~5 KB compressed → 2 MiB after decompression (cap 5000).
            payload = b"y" * (2 * 1024 * 1024)
            self._send(gzip.compress(payload, 9), "text/plain", encoding="gzip")
        elif self.path == "/gzip-ok":
            self._send(gzip.compress(BODY, 9), "text/html", encoding="gzip")
        elif self.path == "/slow":
            time.sleep(3.0)  # exceeds the test total deadline
            self._send(b"late", "text/plain")
        elif self.path == "/echo-accept":
            self._send(self.headers.get("Accept", "").encode("utf-8"), "text/plain")
        elif self.path == "/echo-ua":
            self._send(self.headers.get("User-Agent", "").encode("utf-8"), "text/plain")
        elif self.path.startswith("/echo-query"):
            # Regression: the request target must carry the QUERY, not just
            # the path (the fixed SearXNG route depends on query params).
            from urllib.parse import parse_qs, urlsplit

            got = parse_qs(urlsplit(self.path).query)
            q = (got.get("q") or [""])[0]
            fmt = (got.get("format") or [""])[0]
            self._send(f"q={q};format={fmt}".encode(), "text/plain")
        else:
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()


class _FixtureServer:
    def __init__(self, *, tls: tuple[str, str] | None = None) -> None:
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.port = self.httpd.server_address[1]
        if tls is not None:
            # load_cert_chain wants file paths — stage the fixture PEMs.
            self._tls_files = []
            for pem in tls:
                fpath = os.path.join(
                    os.environ.get("TMPDIR", "/tmp"),
                    f"agora-t51-{os.getpid()}-{len(self._tls_files)}.pem",
                )
                with open(fpath, "w") as f:
                    f.write(pem)
                self._tls_files.append(fpath)
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(self._tls_files[0], self._tls_files[1])  # (cert, key)
            self.httpd.socket = ctx.wrap_socket(self.httpd.socket, server_side=True)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)
        for name in getattr(self, "_tls_files", []):
            with contextlib.suppress(OSError):
                os.unlink(name)


@pytest.fixture(scope="module")
def fixture() -> Iterator[_FixtureServer]:
    srv = _FixtureServer()
    # §12.3 note: explicit test-fixture permission for this destination only,
    # held open for the whole module and dropped afterwards.
    with allow_fixture_destinations(srv.port):
        yield srv
    srv.stop()


def _fetcher(**kw: Any) -> HardenedFetcher:
    base: dict[str, Any] = dict(
        max_bytes=5000,
        max_compressed_bytes=5000,
        connect_timeout_s=2.0,
        total_deadline_s=2.0,
        allow_local=True,
    )
    base.update(kw)
    return HardenedFetcher(**base)  # type: ignore[arg-type]


def _resolve(host: str, port: int):
    assert host == "localhost"
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))]


def test_ok_fetch_body_headers_and_peer(fixture: _FixtureServer) -> None:
    res = _fetcher().fetch(f"http://localhost:{fixture.port}/page", resolver=_resolve)
    assert res.ok
    assert res.status == 200
    assert res.body == BODY
    assert res.content_type == "text/html"
    assert res.hops == 0
    # T-SSRF-3 shape: the connection peer IS the validated (pinned) address.
    assert res.connected_to == ("127.0.0.1", fixture.port)
    # §12.3(15): the only User-Agent this client sends.
    res = _fetcher().fetch(f"http://localhost:{fixture.port}/echo-ua", resolver=_resolve)
    assert res.ok and res.body == b"AgoraResearchBot/1.0 (+local)"


def test_request_target_carrys_query_not_just_path(fixture: _FixtureServer) -> None:
    # Regression (T5.3): the request target must be path + query. A bare path
    # would silently drop the query string — which is the ENTIRE meaning of
    # the fixed SearXNG search route (§12.2).
    res = _fetcher().fetch(
        f"http://localhost:{fixture.port}/echo-query?q=hello+world&format=json",
        resolver=_resolve,
    )
    assert res.ok
    assert res.body.decode("utf-8") == "q=hello world;format=json"


def test_redirect_followed_and_revalidated(fixture: _FixtureServer) -> None:
    res = _fetcher().fetch(f"http://localhost:{fixture.port}/redirect-to-page", resolver=_resolve)
    assert res.ok
    assert res.hops == 1
    assert res.final_url == f"http://localhost:{fixture.port}/page"
    assert res.body == BODY


def test_too_many_redirects_denied(fixture: _FixtureServer) -> None:
    res = _fetcher(max_redirects=2).fetch(f"http://localhost:{fixture.port}/chain-a", resolver=_resolve)
    assert res.outcome is FetchOutcome.DENIED
    assert "too_many_redirects" in res.detail


def test_t_ssrf2_redirect_to_denied_destination_refused(fixture: _FixtureServer) -> None:
    # Baseline: the same-origin redirect is admitted.
    res = _fetcher().fetch(f"http://localhost:{fixture.port}/redirect-to-page", resolver=_resolve)
    assert res.ok
    # Explicit deny dominates the fixture loopback exemption: the REDIRECT
    # TARGET is revalidated and refused. §12.3(7) manual revalidation.
    res = _fetcher(deny_networks=(ipaddress.ip_network("127.0.0.0/8"),)).fetch(
        f"http://localhost:{fixture.port}/redirect-to-page", resolver=_resolve
    )
    assert res.outcome is FetchOutcome.DENIED
    assert "denied_address" in res.detail
    # §12.3(16): no raw address in the redacted detail.
    assert "127.0.0.1" not in res.detail


def test_t_ssrf3_rebinding_cannot_move_connection_address(fixture: _FixtureServer) -> None:
    # Hop 1 resolves to the validated loopback; on the redirect's
    # revalidation the resolver "rebinds" to a private address. That second
    # resolution is denied BEFORE any connect, so the connection target can
    # only ever be the validated address of the hop that connected.
    calls = {"n": 0}

    def _rebinding(host: str, port: int):
        calls["n"] += 1
        if calls["n"] == 1:
            return _resolve(host, port)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.9.8.7", port))]

    res = _fetcher().fetch(f"http://localhost:{fixture.port}/redirect-to-page", resolver=_rebinding)
    assert res.outcome is FetchOutcome.DENIED
    assert res.code == "private_address"
    assert calls["n"] >= 2
    assert res.connected_to in {("127.0.0.1", fixture.port), None}


def test_chunked_body_deframed(fixture: _FixtureServer) -> None:
    # Transfer-Encoding: chunked (CDN default) must be de-framed, not read
    # raw until close.
    res = _fetcher().fetch(f"http://localhost:{fixture.port}/chunked", resolver=_resolve)
    assert res.ok
    assert res.body == BODY


def test_chunked_gzip_body_deframed_then_decoded(fixture: _FixtureServer) -> None:
    # Regression (smoke j, 2026-12-21): chunked framing + gzip content-encoding
    # fed chunk-size lines to the gzip decoder -> transfer_error. De-frame first.
    res = _fetcher().fetch(f"http://localhost:{fixture.port}/chunked-gzip", resolver=_resolve)
    assert res.ok
    assert res.body == BODY


def test_chunked_extension_and_trailer(fixture: _FixtureServer) -> None:
    res = _fetcher().fetch(f"http://localhost:{fixture.port}/chunked-ext", resolver=_resolve)
    assert res.ok
    assert res.body == BODY


def test_chunked_malformed_size_is_transfer_error(fixture: _FixtureServer) -> None:
    res = _fetcher().fetch(f"http://localhost:{fixture.port}/chunked-bad", resolver=_resolve)
    assert res.outcome is FetchOutcome.TRANSFER_ERROR


def test_t_ssrf4_proxy_env_cannot_bypass(fixture: _FixtureServer) -> None:
    # §12.3(8): the client never consults proxy configuration. Every proxy
    # variable points at an unreachable host; the fetch still succeeds.
    env = {
        "http_proxy": "http://10.255.255.1:9",
        "https_proxy": "http://10.255.255.1:9",
        "HTTP_PROXY": "http://10.255.255.1:9",
        "HTTPS_PROXY": "http://10.255.255.1:9",
        "ALL_PROXY": "socks5://10.255.255.1:9",
        "no_proxy": "",
        "NO_PROXY": "",
    }
    old = {k: os.environ.get(k) for k in env}
    os.environ.update(env)
    try:
        res = _fetcher().fetch(f"http://localhost:{fixture.port}/page", resolver=_resolve)
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    assert res.ok
    assert res.body == BODY


def test_t_ssrf5_decompression_cannot_bypass_cap(fixture: _FixtureServer) -> None:
    res = _fetcher().fetch(f"http://localhost:{fixture.port}/gzip-bomb", resolver=_resolve)
    assert res.outcome is FetchOutcome.PAYLOAD_TOO_LARGE
    assert res.body == b""  # no oversized payload is ever handed over


def test_gzip_body_ok_under_cap(fixture: _FixtureServer) -> None:
    res = _fetcher().fetch(f"http://localhost:{fixture.port}/gzip-ok", resolver=_resolve)
    assert res.ok
    assert res.body == BODY


def test_plain_body_cap(fixture: _FixtureServer) -> None:
    res = _fetcher().fetch(f"http://localhost:{fixture.port}/big", resolver=_resolve)
    assert res.outcome is FetchOutcome.PAYLOAD_TOO_LARGE


def test_total_deadline(fixture: _FixtureServer) -> None:
    started = time.monotonic()
    res = _fetcher(connect_timeout_s=1.0, total_deadline_s=1.0).fetch(
        f"http://localhost:{fixture.port}/slow", resolver=_resolve
    )
    elapsed = time.monotonic() - started
    assert res.outcome is FetchOutcome.TIMEOUT
    assert elapsed < 2.5  # the deadline bounded the call, not the handler's sleep


def test_unsupported_content_type_pdf(fixture: _FixtureServer) -> None:
    # §12.3(13): PDF is a typed outcome, never silently indexed as text.
    res = _fetcher().fetch(f"http://localhost:{fixture.port}/pdf", resolver=_resolve)
    assert res.outcome is FetchOutcome.UNSUPPORTED_CONTENT_TYPE
    assert res.content_type == "application/pdf"
    assert res.body == b""


def test_pdf_admitted_when_operator_opt_in(fixture: _FixtureServer) -> None:
    # ADR-0038 (P9.3): with the PDF-admitting content-type set (the
    # operator's AGORA_FETCH_ALLOW_PDF=true policy) the SAME transport
    # admits application/pdf and RETAINS the body for the extraction
    # handoff — the admission set is the only thing that changes.
    from agora.tools.transport import web_extract_content_types

    res = _fetcher(content_types=web_extract_content_types(allow_pdf=True)).fetch(
        f"http://localhost:{fixture.port}/pdf", resolver=_resolve
    )
    assert res.ok
    assert res.content_type == "application/pdf"
    assert res.body == b"%PDF-1.4 fixture"
    assert res.status == 200


def test_web_extract_content_types_default_is_baseline() -> None:
    # The default (flag off) is the §12.3(13) baseline set, unchanged —
    # the existing test_unsupported_content_type_pdf pin depends on it.
    from agora.tools.transport import ALLOWED_CONTENT_TYPES, web_extract_content_types

    assert web_extract_content_types() is ALLOWED_CONTENT_TYPES
    assert "application/pdf" not in web_extract_content_types()
    assert "application/pdf" in web_extract_content_types(allow_pdf=True)
    # the text types are always present
    assert {"text/html", "application/xhtml+xml", "text/plain"} <= web_extract_content_types(allow_pdf=True)


def test_plain_text_allowed(fixture: _FixtureServer) -> None:
    res = _fetcher().fetch(f"http://localhost:{fixture.port}/plain", resolver=_resolve)
    assert res.ok
    assert res.content_type == "text/plain"


def test_404_is_http_error(fixture: _FixtureServer) -> None:
    res = _fetcher().fetch(f"http://localhost:{fixture.port}/nope", resolver=_resolve)
    assert res.outcome is FetchOutcome.HTTP_ERROR
    assert res.status == 404


def test_url_credentials_denied_before_any_connect(fixture: _FixtureServer) -> None:
    # T5.1 "URL-credential cases": credentials in the URL are rejected at
    # parse time — no socket is ever opened.
    hits = {"n": 0}

    def _counting(host: str, port: int):
        hits["n"] += 1
        return _resolve(host, port)

    for url in (
        f"https://user:pass@localhost:{fixture.port}/page",
        f"http://user@localhost:{fixture.port}/page",
        f"http://:pass@localhost:{fixture.port}/page",
    ):
        res = _fetcher().fetch(url, resolver=_counting)
        assert res.outcome is FetchOutcome.DENIED
        assert res.code == "embedded_credentials"
        # §12.3(16): credential material never appears in the error text.
        assert "user" not in res.detail and "pass" not in res.detail
    assert hits["n"] == 0  # never reached the resolver → never connected


def _make_tls_fixture(common_name: str) -> tuple[str, str, str]:
    """Fixture CA + server cert for `common_name` (test-only material)."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    now = _dt.datetime.now(_dt.UTC)
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"agora-test-ca-{common_name}")])
    ca = (
        x509.CertificateBuilder()
        .subject_name(ca_name)
        .issuer_name(ca_name)
        .public_key(ca_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - _dt.timedelta(minutes=5))
        .not_valid_after(now + _dt.timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(ca_key, hashes.SHA256())
    )
    srv_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    cert = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)]))
        .issuer_name(ca_name)
        .public_key(srv_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - _dt.timedelta(minutes=5))
        .not_valid_after(now + _dt.timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(common_name)]), critical=False)
        .sign(ca_key, hashes.SHA256())
    )
    ca_pem = ca.public_bytes(serialization.Encoding.PEM).decode()
    cert_pem = cert.public_bytes(serialization.Encoding.PEM).decode()
    key_pem = srv_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption(),
    ).decode()
    return ca_pem, cert_pem, key_pem


def _tls_context(ca_pem: str) -> ssl.SSLContext:
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.load_verify_locations(cadata=ca_pem)
    return ctx


def test_tls_host_verification_matches_original_host() -> None:
    # TLS-host acceptance: dial the pinned IP (127.0.0.1) while verifying the
    # ORIGINAL host (`localhost`) via SNI + certificate identity.
    ca_pem, cert_pem, key_pem = _make_tls_fixture("localhost")
    ctx = _tls_context(ca_pem)
    srv = _FixtureServer(tls=(cert_pem, key_pem))
    try:
        with allow_fixture_destinations(srv.port):
            res = _fetcher().fetch(f"https://localhost:{srv.port}/page", resolver=_resolve, ssl_context=ctx)
        assert res.ok
        assert res.body == BODY
        assert res.connected_to == ("127.0.0.1", srv.port)  # pinned IP
    finally:
        srv.stop()


def test_tls_identity_mismatch_fails_verification() -> None:
    # TLS identity: the client fetches `https://localhost:<port>` (the
    # fixture-exempt host), so parse policy passes and the pinned-IP dial +
    # SNI=host proceed — but the certificate names a DIFFERENT host, so
    # verification must fail. Proof that the check is against the HOST
    # identity, not the address: a rebinding that moves the name to another
    # cert's owner cannot launder the connection.
    ca_pem, cert_pem, key_pem = _make_tls_fixture("other.example")
    ctx = _tls_context(ca_pem)
    srv = _FixtureServer(tls=(cert_pem, key_pem))
    try:
        with allow_fixture_destinations(srv.port):
            res = _fetcher().fetch(f"https://localhost:{srv.port}/page", resolver=_resolve, ssl_context=ctx)
        assert res.outcome is FetchOutcome.TLS_ERROR
        assert res.body == b""
        # §12.3(16): the failure detail is machine-redacted (no hostnames of
        # either party, no cert contents).
        assert "localhost" not in res.detail and "other.example" not in res.detail
    finally:
        srv.stop()


def test_non_fixture_host_nondefault_port_denied_at_parse() -> None:
    # §12.3(1): a non-loopback host may only use 443 — the fixture exemption
    # is localhost-only. `wrong.example:<ephemeral port>` is refused before
    # any DNS, socket, or TLS work (and the resolver is never consulted).
    hits = {"n": 0}

    def _counting(host: str, port: int):
        hits["n"] += 1
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))]

    res = _fetcher().fetch("https://wrong.example:9443/page", resolver=_counting)
    assert res.outcome is FetchOutcome.DENIED
    assert res.code == "non_default_port"
    assert hits["n"] == 0


# ------------------------------------------------- §12.2 fixed-service pin


def test_pinned_destination_fetches_loopback_service(fixture: _FixtureServer) -> None:
    # §12.2: the operator-pinned (host, port) may fetch a loopback service
    # on a non-default port WITHOUT the broad loopback fixture exemption —
    # the pin alone is the decision.
    res = _fetcher(allow_local=False, pinned_destination=("localhost", fixture.port)).fetch(
        f"http://localhost:{fixture.port}/page", resolver=_resolve
    )
    assert res.ok
    assert res.body == BODY
    assert res.connected_to == ("127.0.0.1", fixture.port)


def test_pin_is_exactly_one_destination(fixture: _FixtureServer) -> None:
    # A different port on the same host is NOT the pinned destination — the
    # permission does not generalize (no private-network exemption).
    # allow_local=False so only the pin (not the fixture exemption) applies.
    res = _fetcher(allow_local=False, pinned_destination=("localhost", fixture.port)).fetch(
        f"http://localhost:{fixture.port + 1}/page", resolver=_resolve
    )
    assert res.outcome is FetchOutcome.DENIED
    assert res.code == "non_default_port"
    # A different host is not the pinned destination either: the pin is
    # EXACT (host, port), so it admits nothing else at resolve time. Default
    # port 80 passes parse; the resolver's private address is then denied.
    other_res = _fetcher(allow_local=False, pinned_destination=("localhost", fixture.port)).fetch(
        f"http://other-host-{fixture.port}.example/",
        resolver=lambda h, p: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.9.8.7", p))],
    )
    assert other_res.outcome is FetchOutcome.DENIED
    assert other_res.code == "private_address"


def test_explicit_deny_dominates_pinned_destination(fixture: _FixtureServer) -> None:
    res = _fetcher(
        allow_local=False,
        pinned_destination=("localhost", fixture.port),
        deny_networks=(ipaddress.ip_network("127.0.0.0/8"),),
    ).fetch(f"http://localhost:{fixture.port}/page", resolver=_resolve)
    assert res.outcome is FetchOutcome.DENIED
    assert res.code == "denied_address"


# ------------------------------------------- ADR-0058 keyed-API POST path


def test_post_json_body_and_auth_round_trip(fixture: _FixtureServer) -> None:
    # ADR-0058: a keyed API (Tavily) needs POST + JSON body + credential
    # header under the SAME §12.3 policy. The body must arrive intact and the
    # Authorization header must be sent.
    res = _fetcher(content_types=frozenset({"application/json"})).post_json(
        f"http://localhost:{fixture.port}/search",
        payload={"query": "hello world", "max_results": 3},
        headers={"Authorization": "Bearer secret-key"},
        resolver=_resolve,
    )
    assert res.ok
    assert res.status == 200
    import json as _json

    echo = _json.loads(res.body)
    assert echo["method"] == "POST"
    assert echo["auth"] == "Bearer secret-key"
    sent = _json.loads(echo["body"])
    assert sent == {"query": "hello world", "max_results": 3}


def test_post_json_denied_destination_never_connects(fixture: _FixtureServer) -> None:
    # §12.3(3)/(4): an explicit deny dominates the POST path too — the
    # request never reaches the server.
    res = _fetcher(
        deny_networks=(ipaddress.ip_network("127.0.0.0/8"),),
        content_types=frozenset({"application/json"}),
    ).post_json(
        f"http://localhost:{fixture.port}/search",
        payload={"query": "x"},
        resolver=_resolve,
    )
    assert res.outcome is FetchOutcome.DENIED
    assert res.code == "denied_address"


def test_post_json_nonjson_response_rejected(fixture: _FixtureServer) -> None:
    # §12.3(12) per-use: a JSON-scoped keyed API must reject a non-JSON
    # response content type — the gate applies to the POST path too.
    res = _fetcher(content_types=frozenset({"application/json"})).post_json(
        f"http://localhost:{fixture.port}/plain-post",
        payload={"query": "x"},
        resolver=_resolve,
    )
    assert res.outcome is FetchOutcome.UNSUPPORTED_CONTENT_TYPE


def test_fetch_json_advertises_json_accept(fixture: _FixtureServer) -> None:
    # ADR-0088: fetch() offers HTML first, so content-negotiating JSON
    # services (OpenSERP) answer text/plain and the §12.3 content-type
    # gate rejects the body. fetch_json() must advertise application/json
    # so the service negotiates JSON; fetch() keeps the HTML-first Accept.
    types = frozenset({"application/json", "text/plain"})
    res = _fetcher(content_types=types).fetch_json(
        f"http://localhost:{fixture.port}/echo-accept", resolver=_resolve
    )
    assert res.ok
    assert res.body == b"application/json"
    res2 = _fetcher(content_types=types).fetch(
        f"http://localhost:{fixture.port}/echo-accept", resolver=_resolve
    )
    assert res2.ok
    assert res2.body.startswith(b"text/html")
