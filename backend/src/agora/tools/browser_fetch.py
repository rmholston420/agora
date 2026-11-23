"""ADR-0040 (P9.5) — isolated browser transport for `fetch_url`.

Operator-gated rendering fetch: when the operator sets
``AGORA_FETCH_ALLOW_BROWSER=true``, the web-extraction fetcher can be this
class instead of ``HardenedFetcher``. It renders a page in a REAL Chromium
and returns the rendered DOM (``document.documentElement.outerHTML``) as the
body; the body then flows through the SAME §12.4 evidence pipeline (NFKC
normalization → hash → dedup → segmentation → transactional grant) as any
fetch, so every downstream guarantee is inherited.

The isolation boundary (ADR-0040 threat model):

1. **Process boundary.** A disposable Chromium is launched FRESH for every
   fetch and torn down (context close → browser close) before the result is
   returned. No cookies/storage/cache/tab state survives between fetches;
   there is no long-lived browser daemon.
2. **§12.3 gate BEFORE launch.** ``parse_public_url`` +
   ``resolve_and_validate`` run in the worker process on the operator's URL
   before any browser exists — a denied URL never reaches a renderer. The
   same DNS-rebind safety (resolve once, validate every address, dial the
   validated address) applies as to ``HardenedFetcher``.
3. **No browser capability to the agent.** ``fetch`` takes one argument
   (the URL, exactly like ``HardenedFetcher.fetch``); the renderer is a
   pure function ``url -> rendered_html``. No headers, clicks, or
   navigation control leak to the model.
4. **Caps re-applied post-render.** Content-type admission, the body byte
   cap, and detail redaction apply to the RENDERED output in the worker
   process, so the renderer cannot smuggle a >5 MiB DOM or a disallowed
   content class past §12.3(10)/(12).

The renderer never receives the worker's environment: it is a local
Playwright child process that gets one URL in and yields one body out.
"""

from __future__ import annotations

import ipaddress
import time
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from agora.tools.ssrf import (
    ParsedUrl,
    Resolver,
    TransportDenyCode,
    TransportDenyError,
    parse_public_url,
    resolve_and_validate,
)
from agora.tools.transport import (
    ALLOWED_CONTENT_TYPES,
    Fetcher,
    FetchOutcome,
    FetchResult,
    HardenedFetcher,
)

if TYPE_CHECKING:
    from agora.settings import AgoraSettings

#: A factory returning a Playwright Browser. Production: real Chromium.
#: Test seam ONLY (a fake browser proves the gate fired pre-launch; the
#: unit suite also drives real Chromium against the loopback fixture).
ChromiumFactory = Callable[[], Any]


class _BrowserTimeout(Exception):
    """The page did not settle within the render deadline."""


def _redact_host(host: str) -> str:
    """§12.3(16): detail carries host + machine code, nothing else."""
    return host or "unknown"


class BrowserFetcher:
    """Rendering fetch transport (§12.3 policy + ADR-0040 isolation).

    One instance per process (mirrors ``HardenedFetcher``); each ``fetch``
    spawns its own disposable Chromium. ``launches`` counts real browser
    launches in this process — the unit suite asserts it stays 0 on every
    policy-denied URL (the gate fired before the renderer started).
    """

    def __init__(
        self,
        *,
        max_bytes: int = 5242880,
        render_deadline_s: float = 20.0,
        allow_local: bool = False,
        deny_networks: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...] = (),
        pinned_destination: tuple[str, int] | None = None,
        content_types: frozenset[str] = ALLOWED_CONTENT_TYPES,
        chromium_factory: ChromiumFactory | None = None,
    ) -> None:
        if render_deadline_s <= 0:
            raise ValueError("render_deadline_s must be > 0")
        self._max_bytes = max_bytes
        self._render_deadline_s = render_deadline_s
        self._allow_local = allow_local
        self._deny_networks = deny_networks
        self._pinned_destination = pinned_destination
        self._content_types = content_types
        self._chromium_factory = chromium_factory
        self.launches = 0

    @property
    def launch_count(self) -> int:
        """Real renderer launches so far in this process (test assertion)."""
        return self.launches

    @classmethod
    def from_settings(cls, settings: AgoraSettings) -> BrowserFetcher:
        """Build the process browser fetcher from validated settings (the
        same §12.2/§12.3 derivation as ``HardenedFetcher.from_settings``:
        the fixed-service pin comes ONLY from ``AGORA_SEARXNG_URL``; deny
        networks and the loopback fixture exemption come from the settings
        the SEC-4 safety gate already validated)."""
        deny = tuple(
            ipaddress.ip_network(part.strip())
            for part in settings.AGORA_FETCH_DENY_NETWORKS.split(",")
            if part.strip()
        )
        return cls(
            max_bytes=settings.AGORA_FETCH_MAX_BYTES,
            render_deadline_s=settings.AGORA_FETCH_BROWSER_DEADLINE_S,
            allow_local=settings.AGORA_FETCH_ALLOW_LOCAL_FIXTURES,
            deny_networks=deny,
            pinned_destination=settings.search_service_pin(),
            # The rendered body is HTML by construction; the admission set
            # still guards the response's declared content class (a page
            # served as application/json is refused, not indexed).
            content_types=frozenset({"text/html", "application/xhtml+xml"}),
        )

    # -------------------------------------------------------------- fetch ----

    def fetch(
        self,
        url: str,
        *,
        resolver: Resolver | None = None,  # test seam: fixture DNS, as HardenedFetcher
    ) -> FetchResult:
        """Render ``url`` under the §12.3 policy. Never raises on policy
        denial or a flaky page — returns a typed ``FetchResult`` (detail
        redacted). The §12.3 gate runs BEFORE any renderer starts.
        """
        started = time.monotonic()
        parsed = None
        try:
            # §12.3(1)/(2): parse and reject BEFORE any network contact or
            # browser launch (file://, gopher://, embedded credentials,
            # non-default ports, …). parse_public_url enforces http/https +
            # the port/scheme/credential policy of §12.3(1)–(2).
            parsed = parse_public_url(
                url,
                allow_local=self._allow_local,
                pinned_destination=self._pinned_destination,
            )
            # §12.3(3)/(5)/(6): resolve ONCE, validate EVERY address. A
            # denial here means no Chromium process is ever created.
            address = resolve_and_validate(
                parsed.host,
                parsed.port,
                allow_local=self._allow_local,
                deny_networks=self._deny_networks,
                pinned=self._pinned_destination,
                resolver=resolver,
            )
            connected_to = (str(address), parsed.port)

            # --- the isolation boundary: disposable renderer -------------
            body, final_url, status, content_type = self._render(url, parsed)
            if status >= 400:
                return self._result(
                    FetchOutcome.HTTP_ERROR,
                    status=status,
                    final_url=final_url,
                    detail=f"status_{status}:{_redact_host(parsed.host)}",
                    connected_to=connected_to,
                    started=started,
                )
            if content_type not in self._content_types:
                return self._result(
                    FetchOutcome.UNSUPPORTED_CONTENT_TYPE,
                    status=status,
                    final_url=final_url,
                    content_type=content_type,
                    detail=f"{content_type}:{_redact_host(parsed.host)}",
                    connected_to=connected_to,
                    started=started,
                )
            if len(body) > self._max_bytes:
                return self._result(
                    FetchOutcome.PAYLOAD_TOO_LARGE,
                    status=status,
                    final_url=final_url,
                    content_type=content_type,
                    detail=f"rendered_{len(body)}_gt_{self._max_bytes}:{_redact_host(parsed.host)}",
                    connected_to=connected_to,
                    started=started,
                )
            return self._result(
                FetchOutcome.OK,
                status=status,
                final_url=final_url,
                content_type=content_type,
                body=body,
                connected_to=connected_to,
                started=started,
            )
        except TransportDenyError as e:
            return self._result(
                FetchOutcome.DENIED,
                code=e.code,
                detail=f"{e.code}:{_redact_host(parsed.host) if parsed else 'unknown'}",
                started=started,
            )
        except _BrowserTimeout:
            return self._result(
                FetchOutcome.TIMEOUT,
                detail=f"render_deadline:{self._render_deadline_s}",
                started=started,
            )
        except Exception as e:  # noqa: BLE001 — bounded: typed, never a crash
            return self._result(
                FetchOutcome.TRANSFER_ERROR,
                detail=f"{type(e).__name__}:{_redact_host(parsed.host) if parsed else 'unknown'}",
                started=started,
            )

    # ------------------------------------------------------------- internals --

    def _render(self, url: str, parsed: ParsedUrl) -> tuple[bytes, str, int, str]:
        """Launch a disposable Chromium, render ``url``, return
        ``(rendered_html_bytes, final_url, status, content_type)``.

        The renderer always tears down (context → browser) in ``finally`` —
        even on timeout or navigation failure, so no process outlives the
        fetch. The wall deadline covers navigation + settle (launch is a
        ~0.2 s overhead against the same total deadline ``HardenedFetcher``
        spends on connect+read).
        """
        from playwright.sync_api import TimeoutError as PWTimeout

        factory = self._chromium_factory or default_chromium
        # The factory returns a handle that OWNS its Playwright driver
        # (default_chromium and the test factory both do): handle.close()
        # stops the driver with the browser, so the fetch's renderer —
        # driver AND browser — is fully gone before the result returns.
        browser = factory()
        self.launches += 1
        try:
            context = browser.new_context(proxy=None)
            try:
                page = context.new_page()
                try:
                    response = page.goto(
                        url,
                        timeout=self._render_deadline_s * 1000.0,
                        wait_until="load",
                    )
                except PWTimeout as e:
                    raise _BrowserTimeout() from e
                # The renderer may have followed redirects; the FINAL
                # destination must still be a public http(s) URL (a
                # file:/data:/javascript: landing is a policy denial).
                final_url = page.url
                if not final_url.startswith(("http://", "https://")):
                    raise TransportDenyError(
                        TransportDenyCode.UNSUPPORTED_SCHEME,
                        _redact_host(parsed.host),
                        "render left http(s)",
                    )
                status = int(response.status) if response is not None else 0
                headers = response.headers if response is not None else {}
                content_type = (headers.get("content-type") or "").split(";", 1)[0].strip().lower()
                if not content_type:
                    content_type = "text/html"
                body = page.evaluate("() => document.documentElement.outerHTML")
                if not isinstance(body, str) or not body:
                    raise RuntimeError("empty_render")
                return body.encode("utf-8"), final_url, status, content_type
            finally:
                context.close()
        finally:
            browser.close()

    def _result(
        self,
        outcome: FetchOutcome,
        *,
        code: str = "",
        detail: str = "",
        status: int = 0,
        final_url: str = "",
        content_type: str = "",
        body: bytes = b"",
        connected_to: tuple[str, int] | None = None,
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
            connected_to=connected_to,
            elapsed_s=round(time.monotonic() - started, 3),
            browser=True,
        )


class _OwnedBrowser:
    """A renderer handle that OWNS its Playwright server (ADR-0040).

    ``browser.close()`` alone leaves the Playwright driver server running
    (leaked process; in the test process, a source of cross-test
    interference). This wrapper stops the driver in the same close, so a
    fetch's renderer — driver AND browser — is fully gone by the time the
    result returns. Test factories return the same shape.
    """

    def __init__(self, browser: Any, stop_server: Any) -> None:
        self._browser = browser
        self._stop_server = stop_server
        self._closed = False

    def new_context(self, **kw: Any) -> Any:
        return self._browser.new_context(**kw)

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            try:
                self._browser.close()
            finally:
                self._stop_server()


def default_chromium() -> _OwnedBrowser:
    """Production renderer: the Playwright Chromium build, headless, with
    the full driver lifecycle owned (closed with the browser)."""
    from playwright.sync_api import sync_playwright

    pw = sync_playwright().start()
    try:
        return _OwnedBrowser(pw.chromium.launch(headless=True), pw.stop)
    except BaseException:
        pw.stop()
        raise


def build_web_fetcher(
    settings: AgoraSettings,
    *,
    content_types: frozenset[str] = ALLOWED_CONTENT_TYPES,
) -> Fetcher | None:
    """ADR-0040 (P9.5) — the operator's web-extraction transport choice, in
    ONE place (both construction sites call this, so the two paths cannot
    drift).

    - fake model mode → ``None`` (fetch_url is the typed §9.1 denial,
      unchanged — fake runs never launch a renderer).
    - ``AGORA_FETCH_ALLOW_BROWSER`` on → ``BrowserFetcher`` (disposable
      Chromium render; ``content_types`` is ignored by design — the rendered
      body is HTML, and the renderer's admission set is fixed).
    - otherwise → ``HardenedFetcher`` (the §12.3 raw-socket baseline,
      unchanged, with the per-use ``content_types`` admission — P9.3's PDF
      knob included).

    The choice is composition (settings), never the model: no agent can
    select a renderer or set the flag per call.
    """
    if settings.AGORA_MODEL_FAKE:
        return None
    if settings.AGORA_FETCH_ALLOW_BROWSER:
        return BrowserFetcher.from_settings(settings)
    return HardenedFetcher.from_settings(settings, content_types=content_types)
