"""T5.1 / §12.3 — hardened HTTP fetch client.

Raw-socket client (no `httpx`/`requests`): proxy configuration is therefore
structurally impossible to inherit (§12.3(8)), no cookie jar exists to leak
credentials across destinations (§12.3(9)), and DNS resolution happens exactly
once per hop, against which the connection is made directly (§12.3(5)/(6),
T-SSRF-3).

Flow per hop: `parse_public_url` -> `resolve_and_validate` (DNS pinning) ->
connect to the validated IP -> optional TLS with SNI/Host = original host ->
bounded read -> typed result. Redirects (301/302/303/307/308) are followed
MANUALLY with full revalidation, at most `max_redirects` hops (§12.3(7),
T-SSRF-2).

All error text is redacted: host + machine code only, never path/query/headers
(§12.3(16)).
"""

from __future__ import annotations

import ipaddress
import json
import socket
import ssl
import time
import zlib
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Protocol
from urllib.parse import urlsplit

from .ssrf import (
    ParsedUrl,
    Resolver,
    TransportDenyCode,
    TransportDenyError,
    parse_public_url,
    resolve_and_validate,
)

if TYPE_CHECKING:
    from agora.settings import AgoraSettings

ALLOWED_CONTENT_TYPES: frozenset[str] = frozenset(
    {
        "text/html",
        "application/xhtml+xml",
        "text/plain",
    }
)

#: ADR-0038 (P9.3): the content type admitted when the operator opts the
#: web-extraction fetcher into PDF extraction.
PDF_CONTENT_TYPE = "application/pdf"

#: ADR-0082: the canonical content types for the EPUB / DOCX document
#: extraction path (the P9.3 PDF's sibling).
EPUB_CONTENT_TYPE = "application/epub+zip"
DOCX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
DOCUMENT_CONTENT_TYPES: frozenset[str] = frozenset({EPUB_CONTENT_TYPE, DOCX_CONTENT_TYPE})

#: ADR-0082: the binary "catch-all" content types admitted ONLY when a
#: document gate is on. Servers routinely misdeclare EPUB/DOCX (and even
#: PDF) as one of these, so the transport admits them and the evidence seam
#: then classifies the RETAINED body by magic bytes (`doc_extract.
#: classify_document`) as the dispatch authority: a body that is actually
#: an EPUB/DOCX/PDF is indexed, and any OTHER binary is a typed
#: `unsupported` refusal (§12.3(13) "not silently indexed as text") — the
#: admission here never relaxes that guarantee.
BINARY_CATCHALL_CONTENT_TYPES: frozenset[str] = frozenset({"application/octet-stream", "application/zip"})


def web_extract_content_types(*, allow_pdf: bool = False, allow_documents: bool = False) -> frozenset[str]:
    """The §12.3(12) admission set for the web-extraction fetcher.

    `allow_pdf` (ADR-0038, operator-gated via `AGORA_FETCH_ALLOW_PDF`) adds
    `application/pdf`. `allow_documents` (ADR-0082, operator-gated via
    `AGORA_FETCH_ALLOW_DOCUMENTS`) adds the EPUB/DOCX canonical types plus
    the binary catch-alls (so misdeclared documents reach the magic-byte
    classifier in the evidence seam rather than being refused at the
    transport). With BOTH flags off the set is the §12.3(13) baseline,
    returned unchanged. The search-service fetcher (`tools/search.py`) uses
    its own `application/json`-only set and never this helper.
    """
    if not allow_pdf and not allow_documents:
        return ALLOWED_CONTENT_TYPES
    types = set(ALLOWED_CONTENT_TYPES)
    if allow_pdf:
        types.add(PDF_CONTENT_TYPE)
    if allow_documents:
        types.update(DOCUMENT_CONTENT_TYPES)
        types.update(BINARY_CATCHALL_CONTENT_TYPES)
    return frozenset(types)


_REDIRECT_STATUSES = {301, 302, 303, 307, 308}


class FetchOutcome(StrEnum):
    """Typed visible outcomes (§12.4: fetch errors have typed outcomes)."""

    OK = "ok"
    DENIED = "denied"  # a §12.3 policy denial (code = TransportDenyCode value)
    UNSUPPORTED_CONTENT_TYPE = "unsupported_content_type"  # e.g. PDF (§12.3(13))
    PAYLOAD_TOO_LARGE = "payload_too_large"  # compressed or decoded cap (§12.3(10))
    TIMEOUT = "timeout"  # connect timeout or total deadline (§12.3(11))
    TLS_ERROR = "tls_error"
    HTTP_ERROR = "http_error"  # 4xx/5xx from the final hop
    TRANSFER_ERROR = "transfer_error"  # malformed/empty response


@dataclass(frozen=True)
class FetchResult:
    outcome: FetchOutcome
    """`code` is the `TransportDenyCode` value when denied, else ""."""
    code: str = ""
    """Redacted detail: host + machine code only (no path/query/headers)."""
    detail: str = ""
    status: int = 0
    final_url: str = ""
    content_type: str = ""
    body: bytes = b""
    hops: int = 0
    """Peer address of the LAST successful connection (the TLS-pinned target)."""
    connected_to: tuple[str, int] | None = None
    elapsed_s: float = 0.0
    """Response headers of the final hop, for the extraction handoff."""
    headers: dict[str, str] = field(default_factory=dict, compare=False)
    """ADR-0040 (P9.5): True when this body was produced by the isolated
    browser transport (rendered DOM) rather than the raw socket fetch. The
    evidence seam records ``SourceVersion.fetch_type = "browser"`` for it —
    a rendered page is visible as such in the source read (§16.2), never
    masquerading as a plain HTTP fetch."""
    browser: bool = False

    @property
    def ok(self) -> bool:
        return self.outcome is FetchOutcome.OK


class Fetcher(Protocol):
    """ADR-0040 (P9.5) — the web-extraction transport contract.

    Both ``HardenedFetcher`` (raw socket, the §12.3 baseline) and
    ``BrowserFetcher`` (isolated Chromium render, operator-gated) satisfy
    this structurally, so ``ToolDeps.fetcher`` is typed against the
    protocol, not the raw class — the executor is agnostic to which
    transport the operator chose. Both return a typed ``FetchResult`` and
    never raise on policy denial.
    """

    def fetch(
        self,
        url: str,
        *,
        resolver: Resolver | None = None,
    ) -> FetchResult: ...


class HardenedFetcher:
    """The `public_web` transport (§12.2). One instance per process."""

    def __init__(
        self,
        *,
        max_bytes: int = 5242880,
        max_compressed_bytes: int = 10485760,
        max_redirects: int = 5,
        connect_timeout_s: float = 10.0,
        total_deadline_s: float = 30.0,
        user_agent: str = "AgoraResearchBot/1.0 (+local)",
        allow_local: bool = False,
        deny_networks: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...] = (),
        pinned_destination: tuple[str, int] | None = None,
        content_types: frozenset[str] = ALLOWED_CONTENT_TYPES,
    ) -> None:
        if max_compressed_bytes < max_bytes:
            raise ValueError("max_compressed_bytes must be >= max_bytes")
        if total_deadline_s < connect_timeout_s:
            raise ValueError("total_deadline_s must be >= connect_timeout_s")
        self._max_bytes = max_bytes
        self._max_compressed_bytes = max_compressed_bytes
        self._max_redirects = max_redirects
        self._connect_timeout_s = connect_timeout_s
        self._total_deadline_s = total_deadline_s
        self._user_agent = user_agent
        self._allow_local = allow_local
        self._deny_networks = deny_networks
        self._pinned_destination = pinned_destination
        # §12.3(12) is per-USE: the web-extraction fetch admits text/html,
        # xhtml+xml, text/plain; the fixed search service admits application/
        # json. The policy comes from composition (settings), never the model.
        self._content_types = content_types

    @classmethod
    def from_settings(
        cls,
        settings: AgoraSettings,
        *,
        content_types: frozenset[str] = ALLOWED_CONTENT_TYPES,
        pin_url: str | None = None,
        total_deadline_s: float | None = None,
    ) -> HardenedFetcher:
        """Build the process fetcher from validated settings.

        The §12.2 fixed-service pin is derived here (and ONLY here) from
        `AGORA_SEARXNG_URL` via `search_service_pin()`, so a model-supplied
        argument can never steer the internal search destination. Deny
        networks and the loopback fixture exemption come straight from the
        settings the safety gate already validated. `content_types` is the
        per-use §12.3(12) policy (web extraction defaults; the search route
        passes application/json) — also composition, never the model.

        ADR-0088: `pin_url` (an operator-configured `AGORA_*_URL`, never
        model-supplied) pins a *fallback* search service instead of the
        primary — each fallback gets its own exact (host, port) pin.
        """
        import ipaddress as _ip

        deny = tuple(
            _ip.ip_network(part.strip())
            for part in settings.AGORA_FETCH_DENY_NETWORKS.split(",")
            if part.strip()
        )
        return cls(
            max_bytes=settings.AGORA_FETCH_MAX_BYTES,
            max_compressed_bytes=settings.AGORA_FETCH_MAX_COMPRESSED_BYTES,
            max_redirects=settings.AGORA_FETCH_MAX_REDIRECTS,
            connect_timeout_s=settings.AGORA_FETCH_CONNECT_TIMEOUT_S,
            total_deadline_s=(
                total_deadline_s if total_deadline_s is not None else settings.AGORA_FETCH_TOTAL_DEADLINE_S
            ),
            user_agent=settings.AGORA_FETCH_USER_AGENT,
            allow_local=settings.AGORA_FETCH_ALLOW_LOCAL_FIXTURES,
            deny_networks=deny,
            pinned_destination=(
                settings.search_service_pin_for_url(pin_url) if pin_url else settings.search_service_pin()
            ),
            content_types=content_types,
        )

    # ------------------------------------------------------------------ API

    def fetch(
        self,
        url: str,
        *,
        resolver: Resolver | None = None,
        ssl_context: ssl.SSLContext | None = None,
    ) -> FetchResult:
        """Fetch `url` under the §12.3 policy. Never raises on policy denial;
        returns a typed `FetchResult` instead (detail text is redacted).

        `resolver` and `ssl_context` are test seams (fixture DNS / fixture CA).
        Production passes neither.
        """
        return self._execute(
            url,
            method="GET",
            headers={
                "Accept": "text/html, application/xhtml+xml, text/plain",
                "Accept-Encoding": "gzip",
            },
            body=b"",
            resolver=resolver,
            ssl_context=ssl_context,
        )

    def fetch_json(
        self,
        url: str,
        *,
        resolver: Resolver | None = None,
        ssl_context: ssl.SSLContext | None = None,
    ) -> FetchResult:
        """GET a JSON API under the SAME §12.3 policy as :meth:`fetch`,
        but advertising `Accept: application/json` — content-negotiating
        services (OpenSERP) return `text/plain` when JSON is not offered
        first, which the JSON providers would then reject. Same pin,
        deadline, and cap enforcement; only the Accept header differs."""
        return self._execute(
            url,
            method="GET",
            headers={"Accept": "application/json", "Accept-Encoding": "gzip"},
            body=b"",
            resolver=resolver,
            ssl_context=ssl_context,
        )

    def post_json(
        self,
        url: str,
        *,
        payload: dict[str, object],
        headers: dict[str, str] | None = None,
        resolver: Resolver | None = None,
        ssl_context: ssl.SSLContext | None = None,
    ) -> FetchResult:
        """POST a JSON body to a public https destination under the SAME §12.3
        policy as :meth:`fetch` (SSRF validation, deny-networks, redirect
        bound, content-type, size caps) — ADR-0058 keyed-API path.

        This is the escape hatch for a *keyed* search provider (Tavily): the
        §12.2 `fixed_search_service` pin is the *internal SearXNG's* policy
        (loopback, model cannot steer it); a public keyed API needs a POST
        with an operator-supplied credential, and the destination is still
        operator-fixed (never model-supplied) and still SSRF-validated.
        `headers` carries the operator credential (e.g. `Authorization`);
        they are never logged. Never raises on policy denial.
        """
        body = json.dumps(payload).encode("utf-8")
        return self._execute(
            url,
            method="POST",
            headers={"Content-Type": "application/json", **(headers or {})},
            body=body,
            resolver=resolver,
            ssl_context=ssl_context,
        )

    def _execute(
        self,
        url: str,
        *,
        method: str,
        headers: dict[str, str],
        body: bytes,
        resolver: Resolver | None = None,
        ssl_context: ssl.SSLContext | None = None,
    ) -> FetchResult:
        started = time.monotonic()
        deadline = started + self._total_deadline_s
        current = url
        parsed: ParsedUrl | None = None
        hops = 0
        connected_to: tuple[str, int] | None = None
        try:
            while True:
                parsed = parse_public_url(
                    current,
                    allow_local=self._allow_local,
                    pinned_destination=self._pinned_destination,
                )
                address = resolve_and_validate(
                    parsed.host,
                    parsed.port,
                    allow_local=self._allow_local,
                    deny_networks=self._deny_networks,
                    pinned=self._pinned_destination,
                    resolver=resolver,
                )
                connected_to = (str(address), parsed.port)
                sock = self._connect(parsed, address, deadline, ssl_context)
                status, resp_headers, resp_body = self._request(
                    parsed, sock, deadline, method=method, extra_headers=headers, body=body
                )
                if status in _REDIRECT_STATUSES:
                    if hops >= self._max_redirects:
                        return _result(
                            FetchOutcome.DENIED,
                            code=TransportDenyCode.TOO_MANY_REDIRECTS,
                            detail=f"too_many_redirects:{parsed.host}",
                            hops=hops,
                            connected_to=connected_to,
                            started=started,
                        )
                    location = resp_headers.get("location", "")
                    if not location:
                        return _result(
                            FetchOutcome.HTTP_ERROR,
                            status=status,
                            final_url=current,
                            detail=f"redirect_without_location:{parsed.host}",
                            hops=hops,
                            connected_to=connected_to,
                            started=started,
                        )
                    hops += 1
                    sock.close()
                    current = _absolute_location(location, parsed)
                    continue
                if status >= 400:
                    return _result(
                        FetchOutcome.HTTP_ERROR,
                        status=status,
                        final_url=current,
                        detail=f"status_{status}:{parsed.host}",
                        hops=hops,
                        connected_to=connected_to,
                        started=started,
                    )
                content_type = _content_type(resp_headers)
                if content_type not in self._content_types:
                    return _result(
                        FetchOutcome.UNSUPPORTED_CONTENT_TYPE,
                        status=status,
                        final_url=current,
                        content_type=content_type,
                        detail=f"{content_type}:{parsed.host}",
                        hops=hops,
                        connected_to=connected_to,
                        started=started,
                    )
                decoded = self._decode_body(resp_body, resp_headers.get("content-encoding", ""))
                if len(decoded) > self._max_bytes:
                    return _result(
                        FetchOutcome.PAYLOAD_TOO_LARGE,
                        status=status,
                        final_url=current,
                        content_type=content_type,
                        detail=f"decoded_{len(decoded)}_gt_{self._max_bytes}:{parsed.host}",
                        hops=hops,
                        connected_to=connected_to,
                        started=started,
                    )
                return _result(
                    FetchOutcome.OK,
                    status=status,
                    final_url=current,
                    content_type=content_type,
                    body=decoded,
                    hops=hops,
                    connected_to=connected_to,
                    headers=resp_headers,
                    started=started,
                )
        except TransportDenyError as e:
            return _result(
                FetchOutcome.DENIED,
                code=e.code,
                detail=f"{e.code}:{parsed.host if parsed else 'unknown'}",
                hops=hops,
                connected_to=connected_to,
                started=started,
            )
        except _PayloadTooLarge:
            return _result(
                FetchOutcome.PAYLOAD_TOO_LARGE,
                detail=f"cap:{parsed.host if parsed else 'unknown'}",
                hops=hops,
                connected_to=connected_to,
                started=started,
            )
        except _DeadlineExceeded:
            return _result(
                FetchOutcome.TIMEOUT,
                detail=f"deadline:{self._total_deadline_s}",
                hops=hops,
                connected_to=connected_to,
                started=started,
            )
        except _ConnectTimeout:
            return _result(
                FetchOutcome.TIMEOUT,
                detail=f"connect:{parsed.host if parsed else 'unknown'}",
                hops=hops,
                connected_to=connected_to,
                started=started,
            )
        except TimeoutError:
            # A read-side socket timeout is the deadline manifesting on the
            # wire (§12.3(11)): typed TIMEOUT, not a generic transfer error.
            return _result(
                FetchOutcome.TIMEOUT,
                detail=f"deadline:{self._total_deadline_s}",
                hops=hops,
                connected_to=connected_to,
                started=started,
            )
        except ssl.SSLError as e:
            return _result(
                FetchOutcome.TLS_ERROR,
                detail=_ssl_redacted(e),
                hops=hops,
                connected_to=connected_to,
                started=started,
            )
        except (OSError, _MalformedResponse) as e:
            return _result(
                FetchOutcome.TRANSFER_ERROR,
                detail=f"{type(e).__name__}:{parsed.host if parsed else 'unknown'}",
                hops=hops,
                connected_to=connected_to,
                started=started,
            )

    # -------------------------------------------------------------- internals

    def _connect(
        self,
        parsed: ParsedUrl,
        address: Any,
        deadline: float,
        ssl_context: ssl.SSLContext | None,
    ) -> socket.socket:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise _DeadlineExceeded
        timeout = min(self._connect_timeout_s, remaining)
        try:
            # Connect to the ALREADY VALIDATED IP (§12.3(5)); there is no second
            # DNS resolution here, so a later rebinding cannot move the target.
            if parsed.scheme == "https":
                ctx = ssl_context or ssl.create_default_context()
                sock = socket.create_connection((str(address), parsed.port), timeout=timeout)
                try:
                    # SNI + certificate verification are BOTH the original host:
                    # we dial the pinned IP but the TLS identity is the name the
                    # user asked for (T-SSRF-2 / TLS-host acceptance).
                    return ctx.wrap_socket(sock, server_hostname=parsed.host)
                except BaseException:
                    sock.close()
                    raise
            return socket.create_connection((str(address), parsed.port), timeout=timeout)
        except TimeoutError as e:  # socket.timeout is an alias of TimeoutError
            raise _ConnectTimeout from e

    def _request(
        self,
        parsed: ParsedUrl,
        sock: socket.socket,
        deadline: float,
        *,
        method: str = "GET",
        extra_headers: dict[str, str] | None = None,
        body: bytes = b"",
    ) -> tuple[int, dict[str, str], bytes]:
        split = urlsplit(parsed.raw)
        # The request target is path + query (the fixed SearXNG route — and
        # any legitimate query-param API — depends on it; a bare path would
        # silently drop the query). Control characters in the target would
        # inject request lines/headers: deny as malformed.
        target = split.path or "/"
        if split.query:
            target = f"{target}?{split.query}"
        if "\r" in target or "\n" in target:
            raise TransportDenyError(
                TransportDenyCode.MALFORMED_URL, f"{parsed.host}", "control chars in request target"
            )
        host_header = parsed.host if parsed.port in (80, 443) else f"{parsed.host}:{parsed.port}"
        header_lines = ""
        for key, value in (extra_headers or {}).items():
            # A header name/value carrying CRLF would inject extra header
            # lines: deny as malformed (the same guard as the request target).
            if "\r" in key or "\n" in key or "\r" in value or "\n" in value:
                raise TransportDenyError(
                    TransportDenyCode.MALFORMED_URL, f"{parsed.host}", "control chars in header"
                )
            header_lines += f"{key}: {value}\r\n"
        request = (
            f"{method} {target} HTTP/1.1\r\n"
            f"Host: {host_header}\r\n"
            f"User-Agent: {self._user_agent}\r\n"
            f"{header_lines}"
            f"Content-Length: {len(body)}\r\n"
            "Connection: close\r\n"
            "\r\n"
        ).encode("ascii")
        try:
            sock.sendall(request)
            if body:
                sock.sendall(body)
        except OSError:
            sock.close()
            raise
        try:
            stream = _Stream(sock, deadline)
            status, headers, remainder = self._read_status_and_headers(stream)
            body = self._read_body(stream, headers, remainder)
        finally:
            sock.close()
        return status, headers, body

    @staticmethod
    def _read_status_and_headers(
        stream: _Stream,
    ) -> tuple[int, dict[str, str], bytes]:
        buf = bytearray()
        while b"\r\n\r\n" not in buf:
            chunk = stream.recv(65536)
            if not chunk:
                raise _MalformedResponse
            if len(buf) + len(chunk) > 1_048_576:  # header block cap
                raise _MalformedResponse
            buf.extend(chunk)
        head, sep, rest = bytes(buf).partition(b"\r\n\r\n")
        lines = head.decode("latin-1", "replace").split("\r\n")
        try:
            status = int(lines[0].split(" ", 2)[1])
        except (IndexError, ValueError) as e:
            raise _MalformedResponse from e
        headers: dict[str, str] = {}
        for line in lines[1:]:
            key, _, value = line.partition(":")
            if key:
                headers[key.strip().lower()] = value.strip()
        return status, headers, rest

    def _read_body(self, stream: _Stream, headers: dict[str, str], remainder: bytes) -> bytes:
        encodings = [t.strip().lower() for t in headers.get("transfer-encoding", "").split(",")]
        if "chunked" in encodings:
            # §12.3: chunked transfer encoding (Cloudflare/CDN default) must be
            # de-framed BEFORE content decoding — feeding chunk-size lines to
            # the gzip decoder raises _MalformedResponse on every CDN page.
            return _read_chunked(stream, remainder, self._max_compressed_bytes)
        if "content-length" in headers:
            try:
                length = int(headers["content-length"])
            except ValueError:
                length = None
            if length is not None:
                if length > self._max_compressed_bytes:
                    # §12.3(10): bound the COMPRESSED transfer before reading
                    # beyond the cap.
                    raise _PayloadTooLarge
                return _recv_exactly(stream, length, remainder, self._max_compressed_bytes)
        # No Content-Length: read until close (Connection: close is requested).
        return _recv_until_close(stream, remainder, self._max_compressed_bytes)

    def _decode_body(self, body: bytes, encoding: str) -> bytes:
        if not encoding:
            return body
        if "gzip" in encoding:
            dec: Any = zlib.decompressobj(zlib.MAX_WBITS | 16)
            return _decompress_capped(dec, body, self._max_bytes)
        if "deflate" in encoding:
            dec = zlib.decompressobj()
            return _decompress_capped(dec, body, self._max_bytes)
        return body  # identity/unknown — raw body (cap already enforced)


def _result(
    outcome: FetchOutcome,
    *,
    code: str = "",
    detail: str = "",
    status: int = 0,
    final_url: str = "",
    content_type: str = "",
    body: bytes = b"",
    hops: int = 0,
    connected_to: tuple[str, int] | None = None,
    headers: dict[str, str] | None = None,
    started: float,
) -> FetchResult:
    return FetchResult(
        outcome=outcome,
        code=code,
        detail=detail,
        status=status,
        final_url=final_url,
        content_type=content_type,
        body=body,
        hops=hops,
        connected_to=connected_to,
        elapsed_s=round(time.monotonic() - started, 3),
        headers=headers or {},
    )


class _PayloadTooLarge(RuntimeError):
    pass


class _MalformedResponse(RuntimeError):
    pass


class _DeadlineExceeded(RuntimeError):
    pass


class _ConnectTimeout(RuntimeError):
    pass


def _decompress_capped(dec: Any, data: bytes, cap: int) -> bytes:
    """§12.3(10): decompression cannot bypass the decoded cap — the body is
    fed in chunks and aborted the moment output exceeds `cap`."""
    out = bytearray()
    step = 65536
    for i in range(0, len(data), step):
        try:
            out.extend(dec.decompress(data[i : i + step], cap + 1 - len(out)))
        except (OSError, zlib.error) as e:
            raise _MalformedResponse from e
        if len(out) > cap:
            raise _PayloadTooLarge
    try:
        out.extend(dec.flush())
    except (OSError, zlib.error) as e:
        raise _MalformedResponse from e
    if len(out) > cap:
        raise _PayloadTooLarge
    return bytes(out)


class _Stream:
    """A deadline-bounded byte stream over a socket, seeded with any bytes
    already received past the header terminator (the server may coalesce
    header and body into one segment; those body bytes must not be lost)."""

    def __init__(self, sock: socket.socket, deadline: float, initial: bytes = b"") -> None:
        self._sock = sock
        self._deadline = deadline
        self._left = initial

    def recv(self, size: int) -> bytes:
        while not self._left:
            if time.monotonic() > self._deadline:
                raise _DeadlineExceeded
            data = self._sock.recv(size)
            if not data:
                return b""  # peer closed
            self._left = data
        n = min(size, len(self._left))
        chunk, self._left = self._left[:n], self._left[n:]
        return chunk


def _recv_exactly(stream: _Stream, length: int, remainder: bytes, cap: int) -> bytes:
    buf = bytearray(remainder)
    while len(buf) < length:
        chunk = stream.recv(min(65536, length - len(buf)))
        if not chunk:
            raise _MalformedResponse
        buf.extend(chunk)
        if len(buf) > cap:
            raise _PayloadTooLarge
    return bytes(buf[:length])


def _recv_until_close(stream: _Stream, remainder: bytes, cap: int) -> bytes:
    buf = bytearray(remainder)
    while True:
        chunk = stream.recv(65536)
        if not chunk:
            return bytes(buf)
        buf.extend(chunk)
        if len(buf) > cap:
            raise _PayloadTooLarge


def _read_chunked(stream: _Stream, remainder: bytes, cap: int) -> bytes:
    """De-frame a ``Transfer-Encoding: chunked`` body (§12.3).

    The accumulated (still content-encoded) bytes are capped at ``cap``,
    mirroring ``_recv_exactly`` — decompression bounds apply afterwards in
    ``_decode_body``. Chunk extensions (``;name=value``) are accepted and
    ignored; trailers after the terminal chunk are consumed and discarded.
    Malformed framing raises ``_MalformedResponse``.
    """
    buf = bytearray(remainder)

    def fill() -> bool:
        chunk = stream.recv(65536)
        if not chunk:
            return False
        buf.extend(chunk)
        return True

    def readline() -> bytes | None:
        while True:
            idx = bytes(buf).find(b"\r\n")
            if idx >= 0:
                line = bytes(buf[:idx])
                del buf[: idx + 2]
                return line
            if not fill():
                return None

    def read_exact(n: int) -> bytes:
        while len(buf) < n:
            if not fill():
                raise _MalformedResponse
        out = bytes(buf[:n])
        del buf[:n]
        return out

    out = bytearray()
    while True:
        line = readline()
        if line is None:
            raise _MalformedResponse
        try:
            size = int(line.split(b";", 1)[0].strip(), 16)
        except ValueError as e:
            raise _MalformedResponse from e
        if size == 0:
            # Terminal chunk: consume trailer lines up to the blank line.
            while True:
                trailer = readline()
                if trailer is None or trailer == b"":
                    return bytes(out)
        out.extend(read_exact(size))
        if len(out) > cap:
            raise _PayloadTooLarge
        if read_exact(2) != b"\r\n":
            raise _MalformedResponse


def _content_type(headers: dict[str, str]) -> str:
    raw = headers.get("content-type", "")
    media = raw.split(";", 1)[0].strip().lower()
    return media or "unknown"


def _absolute_location(location: str, current: ParsedUrl) -> str:
    if location.startswith("//"):
        return f"{current.scheme}:{location}"
    split = urlsplit(location)
    if split.scheme in ("http", "https") and split.hostname:
        return location
    path = location if location.startswith("/") else "/" + location
    return f"{current.scheme}://{current.host}:{current.port}{path}"


def _ssl_redacted(e: ssl.SSLError) -> str:
    reason = getattr(e, "reason", "")
    return f"reason_{reason}" if reason else "handshake_failed"
