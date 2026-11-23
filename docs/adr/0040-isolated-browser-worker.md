# ADR-0040: Isolated browser worker (P9.5)

**Status:** ACCEPTED (operator blanket pre-approval for P9, 2026-11-22)
**Date:** 2026-11-22
**Extends spec §25 ("isolated browser worker" deferred-extension boundary),
§12.2/§12.3 (fetch transport policy — the §12.3 gate is applied, not
relaxed), §12.4 (evidence extraction). Lifts the §25 boundary — approved P9
tasks may extend it (§1.4 non-goals list it "until" an approved P9 task
extends it).**

## Context

The hardened transport (`tools/transport.py`, `HardenedFetcher`) fetches over
raw sockets: it reads the HTTP response body and hands the *bytes* to the
§12.4 extraction pipeline. That is correct for static documents, but it
cannot see a page whose content is produced by JavaScript (SPA shells,
client-rendered tables, lazy content). An operator or a research agent that
hits such a page gets the JS skeleton, not the content.

P9.5 extends the boundary with an *operator-gated* rendering transport: when
the operator sets `AGORA_FETCH_ALLOW_BROWSER=true`, `fetch_url` (and the
operator's `inject-evidence`) render a page in a real Chromium and return the
**rendered DOM** as the body. The rendered HTML is then fed into the EXISTING
§12.4 pipeline (NFKC normalization → hash → dedup → segmentation →
transactional visibility grant), so every downstream guarantee — offset
identity, dedup triple, grant transactionality, passage authorization — is
inherited, not re-implemented.

Default behavior is unchanged: the flag defaults to `false`, and with it off
`fetch_url` uses `HardenedFetcher` exactly as before — no browser is ever
launched. The existing transport pins stay green unmodified.

## The isolation boundary (what "isolated" means)

The browser is the least-trusted component in the system: it executes
arbitrary JavaScript from a model-influenced destination. The isolation is a
**process boundary**, not a shared in-process library:

1. **A disposable Chromium is launched fresh for every fetch**, in a clean
   environment, and torn down (context close + browser close + process exit)
   before the result is returned. No fetch state (cookies, storage, cache,
   open tabs) survives to the next fetch; there is no long-lived browser
   daemon holding memory or a socket.
2. **The §12.3 SSRF gate runs in the worker process, before any Chromium
   launch**, on the operator-supplied URL — exactly as `HardenedFetcher`
   does it (`parse_public_url` + `resolve_and_validate`, every resolved
   address validated, DNS-rebind safe). A denied URL never reaches a browser.
3. **No browser capability is exposed to the agent.** `fetch_url` keeps its
   single argument `{url}`; the agent cannot drive the browser, set headers,
   click, navigate away from the validated destination, or inject anything.
   The browser is a *rendering function* `(url) -> rendered_html_bytes`, not
   a tool.
4. **The body cap, content-type policy, and redaction** are re-applied to the
   rendered output in the worker process, so the browser cannot exfiltrate a
   >5 MiB DOM or smuggle a disallowed content class past §12.3(10)/(12).

## Threat model

1. **SSRF via a rendering engine.** Chromium will happily fetch `file://`,
   `http://127.0.0.1`, `http://169.254.169.254`, and follow redirects the way
   no hardened client would. Mitigation: the URL is §12.3-validated in the
   worker *before* launch; Chromium navigates to the already-validated
   public destination and nothing else. The fixture/loopback exemption is
   the same test-only `AGORA_FETCH_ALLOW_LOCAL_FIXTURES` flag (production
   startup rejects it via `validate_safety`), so a dev test can point the
   browser at the loopback fixture but production cannot.
2. **Renderer resource exhaustion.** A page can spin a JS loop, open
   websockets, or grow a huge DOM. Mitigation: a dedicated render wall
   deadline (`AGORA_FETCH_BROWSER_DEADLINE_S`, default 20 s, SEC-4-validated
   to be <= `AGORA_FETCH_TOTAL_DEADLINE_S`) bounds the render; a renderer
   that does not settle in time returns the typed `timeout` outcome and its
   browser process is torn down with the fetch. The rendered DOM then obeys
   the SAME body cap (`AGORA_FETCH_MAX_BYTES`) as `HardenedFetcher`
   (§12.3(10)): an oversized DOM returns the typed `payload_too_large`
   outcome (not silently truncated, not silently indexed), consistent with
   the raw transport.
3. **Renderer escape / RCE.** Chromium is the standard engine; the threat is
   a 0-day in the renderer, not an Agora logic bug. The process boundary is
   the mitigation: the browser runs as a short-lived child with no access to
   the DB DSN, the LLM gate, or operator credentials (the worker never hands
   it the environment — it passes one URL in and reads one body out over a
   captured page object). A compromised renderer cannot reach Agora state it
   could not already reach as a public web fetch, and it is gone by the time
   the renderer's own exploit could be staged. (No OS-level user drop is
   added in this ADR: the worker already runs unprivileged, and adding one
   now would change the §22 deployment contract; recorded as a future
   hardening item.)
4. **No new network surface beyond the operator's public policy.** The
   browser reaches exactly the destinations `HardenedFetcher` would, under
   the same deny-networks and caps. It does not open a listening port, does
   not read the proxy environment (Chromium is configured to ignore it), and
   inherits no Agora credentials.
5. **No permission change.** `fetch_url` authorization, the room grant,
   passage visibility, and the dedup identity are untouched. The only new
   state is `SourceVersion.fetch_type = "browser"` (previously `http`/`pdf`),
   which makes the rendering class visible in the source read (§16.2)
   instead of letting a rendered page masquerade as a plain HTTP fetch.

## Permission analysis

- **Operator** (the only actor who can flip `AGORA_FETCH_ALLOW_BROWSER`):
  gains the ability to route `fetch_url` through a rendering engine. Same
  class of decision as `AGORA_FETCH_ALLOW_PDF` — a transport-policy knob,
  validated by the SEC-4 safety gate like its siblings. The model can never
  set it (process-wide setting, never a per-call argument).
- **Agents**: no new tool, no new argument on `fetch_url` (args stay `{url}`),
  no new action type. An agent allowed `fetch_url` today can, once the
  operator opts in, fetch the same URL and get the *rendered* version
  instead of the raw body. No authorization surface widens.
- **Search provider fetcher** (`tools/search.py`, the §12.2 fixed SearXNG
  pin): explicitly NOT changed — it never renders and never takes a
  model-supplied URL.

## Migration plan

- **No schema migration.** `SourceVersion.fetch_type` is `String(32)`
  (nullable); the new value `"browser"` needs no DDL. `normalized_hash` /
  `normalization_version` identity is content-derived and unchanged (it is
  the hash of the rendered-then-normalized text, same as any fetch).
- **Dependency:** `playwright==1.65.x` (newest stable) + its Chromium build.
  Both are already present in the backend venv and the browser cache; this
  ADR pins the dependency in `uv.lock` for reproducibility. Playwright drives
  Chromium over a local pipe — no network, no OS user drop required.
- **Rollback:** unset the flag (or deploy the prior commit). Rendered source
  versions remain valid library rows (ordinary source versions); new fetches
  revert to the raw `HardenedFetcher` path.

## Changes

1. `settings.py`: `AGORA_FETCH_ALLOW_BROWSER: bool = False` (fetch section,
   SEC-4 sibling of `AGORA_FETCH_ALLOW_PDF`) and
   `AGORA_FETCH_BROWSER_DEADLINE_S: float = 20.0` with the SEC-4 validator
   (must be <= `AGORA_FETCH_TOTAL_DEADLINE_S`).
2. `tools/browser_fetch.py` (NEW): `BrowserFetcher` — a drop-in
   `fetch(url) -> FetchResult` with the same signature as
   `HardenedFetcher.fetch`. Applies the §12.3 gate in-process first (reuse
   `parse_public_url` + `resolve_and_validate`), then launches a disposable
   Chromium via the `default_chromium` factory (which OWNS the full
   Playwright driver lifecycle — `close()` stops driver AND browser, so no
   renderer state or leaked driver survives a fetch), navigates to the
   validated destination, waits for load under the render deadline, and
   returns `document.documentElement.outerHTML` as the body under the
   existing content-type admission + body cap + redaction. Typed
   `FetchResult` on every failure path (denied / timeout / transfer_error) —
   never raises on policy denial or a flaky page. Plus `build_web_fetcher`
   — the single transport-selection point (fake → None, flag on →
   `BrowserFetcher`, else `HardenedFetcher`) so the tool path and
   inject-evidence cannot drift.
3. `tools/transport.py`: `FetchResult.browser: bool = False` (the
   rendering-class marker) and the structural `Fetcher` protocol both
   fetchers satisfy (the executor + injection processor are agnostic to the
   transport).
4. `services/tool_exec.py` + `services/evidence_injection.py`: the
   fetcher dependency is typed `Fetcher | None` (the protocol, not a
   concrete class).
5. `services/evidence.py`: `record_fetch_result` records
   `fetch_type = "browser"` when `fetch.browser` is set (before the
   `pdf`/`http` dispatch), so a rendered page is visible as
   `fetch_type="browser"` in the source read (§16.2).
6. Construction sites `runtime/tools.py` + `runtime/worker.py`: call
   `build_web_fetcher` (the operator's choice, never the model's). The
   worker's injection processor keeps a real `HardenedFetcher` in fake mode
   (the §21.2 loopback fixture path — fake runs never launch a renderer)
   and uses the operator's choice in live mode.
7. `tests/`: see the Acceptance section below.

## Threat: why Playwright + a fresh process per fetch (not a browser pool)

A persistent browser pool would be faster, but it is exactly the surface this
ADR exists to close: shared cookies/storage/cache across fetches is a
cross-destination information channel, and a long-lived renderer is a larger
memory + exploit-residency target. Measured cost is ~0.2 s launch + ~0.03 s
load — negligible against the 20 s render deadline — so the stateless
per-fetch process buys the isolation the §25 boundary asks for at no
meaningful cost. Playwright (over raw CDP) manages the process lifecycle and
the pipe; it is the lowest-surface way to get a real engine without hand-
rolling CDP. (A naive factory that stops the browser but not the Playwright
driver server leaks a driver process per fetch and, in a shared test process,
breaks later renders — the `default_chromium` factory owns both, and the
unit suite pins this with a consecutive-fetch regression test.)

## Acceptance (tests)

- **Unit (`tests/unit/test_browser_fetch_p95.py`, 15 tests, real Chromium)**:
  the §12.3 gate runs BEFORE launch — six denied classes (private RFC1918,
  metadata 169.254, CGNAT private, `file://`, embedded credentials,
  non-default port) + a `gopher://` scheme each return a typed `denied`
  with ZERO renderer launches (a boom-factory proves the renderer is never
  even constructed) and a redacted detail (no path); an allowed
  loopback-fixture page under the test exemption renders — the body
  CONTAINS the JS-inserted marker that the raw source skeleton does not
  (rendering proof, launch_count == 1); an oversized rendered DOM is the
  typed `payload_too_large` (not truncated, not indexed); a never-settling
  page is a typed `timeout` with the renderer torn down; consecutive
  fetches accumulate no renderer state (the driver-lifecycle regression
  pin); `build_web_fetcher` is the operator's choice (fake → None, flag on →
  `BrowserFetcher`, off → `HardenedFetcher`); the PDF admission knob stays
  orthogonal to the browser knob.
- **Integration (`tests/integration/test_browser_fetch_p95_integration.py`,
  5 tests, compose PG :5435)**: (a) LIVE render — `build_web_fetcher` under
  the operator flag (fake off) drives real Chromium over the loopback
  fixture exactly as production does (the sync fetcher via
  `asyncio.to_thread`, mirroring `tool_exec.fetch_url`) and returns the
  rendered DOM (JS-inserted text present, absent from the raw source);
  (b) a browser fetch result is indexed through the SAME §12.4 pipeline
  (contiguous passages, offset identity) with
  `SourceVersion.fetch_type = "browser"` — and a raw fetch of an equivalent
  body records `fetch_type = "http"` (the transport class is visible, never
  masquerading); (c) the `build_web_fetcher` matrix against the live
  settings (fake → None / flag on → `BrowserFetcher` / default → raw
  baseline with the P9.3 PDF admission set flowing through); (d) a second
  browser render of the same content reuses the version row and re-grants
  transactionally (dedup is content-identity, not transport-class).
