"""T5.3 / §12.2 — live SearXNG check (opt-in, `live_net`).

Runs ONLY when the operator explicitly authorizes:
`AGORA_LIVE=1` + `AGORA_LIVE_AUTH=<operator token>` and the live SearXNG
compose service is up (`deploy/compose.searxng.yaml`, 127.0.0.1:8889).
Ordinary runs deselect this file (pyproject addopts) and the autouse
offline-guard fixture skips it on `LiveNotAuthorized`.

Live acceptance for §12.1/§12.2: a real query against the pinned
loopback SearXNG returns either real hits (1–10) or a TYPED outcome
(empty/malformed/transport failure) — never a crash, never model-visible
stack text. The destination comes from settings (the §12.2 pin), not from
this test's arguments.
"""

from __future__ import annotations

import asyncio

import pytest

from agora.settings import AgoraSettings
from agora.tools.search import MAX_RESULTS, SearXNGProvider, build_search_provider

LIVE_SEARXNG_URL = "http://127.0.0.1:8889"


@pytest.mark.live_net
def test_live_searxng_fixed_service_round_trip() -> None:
    s = AgoraSettings(
        _env_file=None,
        AGORA_SEARCH_PROVIDER="searxng",
        AGORA_SEARXNG_URL=LIVE_SEARXNG_URL,
    )
    s.validate_safety()  # SEC-4: loopback-only search service
    prov = build_search_provider(s)
    assert isinstance(prov, SearXNGProvider)
    res = asyncio.run(prov.search("agora research debate", MAX_RESULTS))
    # Typed outcomes only — a live service quirk (e.g. an engine outage)
    # surfaces as a stable machine string, never an exception.
    assert res.outcome in {"ok", "empty", "malformed", "timeout", "unavailable", "http_error"}
    if res.outcome == "ok":
        assert 1 <= len(res.hits) <= MAX_RESULTS
        for h in res.hits:
            assert h.url.startswith(("http://", "https://"))
            assert h.title
    else:
        assert res.code
