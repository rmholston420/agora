# ADR 0016: Hardened transport and the §12.2 fixed-service pin

**Date:** 2026-11-21
**Status:** Accepted
**Deciders:** hermes (no invariant/permission change; §12.2/§12.3 implementation)

## Context
T5.1 (spec: "Implement public/fixed-service policy, DNS pinning,
redirect/size/time limits"; acceptance T-SSRF-1/2/3/4/5 plus TLS-host and
URL-credential cases) requires the `public_web` transport (§12.3) and the
`fixed_search_service` policy (§12.2: "The model cannot supply SearXNG
host/path. Internal search-service permission is not a general private-network
fetch exemption"). §12.3(8) forbids inherited proxy configuration and
(9) credentials/cookies across destinations — a library HTTP client cannot
guarantee either structurally.

## Decision
1. **Raw-socket client.** `tools/transport.py::HardenedFetcher` uses `socket`
   + `ssl` directly (no `httpx`/`requests`): proxy inheritance is impossible
   by construction (§12.3(8)), no cookie jar exists (§12.3(9)), and the
   only User-Agent is `AgoraResearchBot/1.0 (+local)` (§12.3(15)).
2. **Pure policy layer.** `tools/ssrf.py` (no I/O) decides:
   `parse_public_url` (§12.3(1)/(2)), `validate_address` (§12.3(3)/(4),
   including IPv4-mapped IPv6), `validate_resolved` + `resolve_and_validate`
   (resolve ONCE, validate EVERY address, return the connect target —
   §12.3(5)/(6), T-SSRF-3).
3. **DNS pinning.** The fetcher connects to the validated IP and never
   re-resolves; each redirect hop is re-validated manually (≤5, §12.3(7)).
4. **The §12.2 pin is an EXACT (host, port) pair derived from settings.**
   `AgoraSettings.search_service_pin()` returns
   `(host, port)` parsed from `AGORA_SEARXNG_URL` when
   `AGORA_SEARCH_PROVIDER == "searxng"`, else `None`. The pin is threaded
   through `parse_public_url(pinned_destination=...)` (admits the
   non-default port at parse) and `validate_resolved(pinned=...)` (admits
   the resolved address at resolve) — but ONLY when (a) the parsed
   (host, port) equals the pin exactly AND (b) the resolved address is
   loopback. A different port, a different host, or a non-loopback resolved
   address is still denied. Explicit `AGORA_FETCH_DENY_NETWORKS` dominate
   the pin (checked first). The model never supplies the destination:
   `HardenedFetcher.from_settings` is the only composition point.
5. **Caps and deadlines** (§12.3(10)/(11)): compressed-transfer cap
   (`AGORA_FETCH_MAX_COMPRESSED_BYTES`, default 10 MiB ≥ decoded 5 MiB)
   bounds the wire; chunked decompression aborts on decoded-cap breach
   (T-SSRF-5); 10 s connect / 30 s total deadline including redirects and
   the extraction handoff.
6. **Test-fixture exemption** (§12.3 note) stays a test-only seam:
   `AGORA_FETCH_ALLOW_LOCAL_FIXTURES` (loopback-only, production startup
   rejects it — SEC-4 safety gate) plus the offline-guard
   `allow_fixture_destinations` context manager (per-destination,
   context-scoped).

## Requirement amendments
| Original requirement | Replacement | Rationale |
|---|---|---|
| — (no amendment) | — | §12.2/§12.3 implemented as written. |

## Migration implications
None (new module + new settings knobs with safe defaults; no schema change).

## Acceptance tests
- `tests/unit/test_ssrf_policy.py` (35): T-SSRF-1 address classes incl.
  mapped forms; credential/malformed rejections; DNS-pinning contract;
  deny dominance; pin exactness, pin loopback requirement, deny-over-pin.
- `tests/unit/test_transport_fetch.py` (20): T-SSRF-2 redirect-to-denied,
  T-SSRF-3 rebinding, T-SSRF-4 proxy env, T-SSRF-5 gzip bomb, TLS-host
  verification + identity mismatch, URL-credential (zero connects),
  content-type allowlist (PDF typed outcome), byte caps, deadline,
  User-Agent, redacted errors, pinned-destination fetch (pin alone
  admits; pin exact; deny dominates pin).
- `tests/unit/test_settings.py` (16): fixture exemption dev/prod gate,
  compressed-cap gate, `search_service_pin()` (explicit port / https
  default / fake→None), `from_settings` wiring.

## Operator approval
Not required (no invariant or permission change; §12.2/§12.3 as written).
