"""P9.1 / ADR-0036 — local-only embedding endpoint (pure-first split).

Spec anchors:
* §2.1: pgvector MAY be installed; embeddings disabled until an approved
  extension (this is the approved extension; still DISABLED by default).
* §10.6: local endpoint policy — operator-pinned URL, http/https only,
  no redirect following, no proxy inheritance, no cloud fallback
  (the trust-domain check lives in ``settings.validate_safety``).
* §12.5: embedding is a RANKING enhancement for ``library_search`` — a
  failed embed call degrades to FTS, it never breaks search.

Failure contract (ADR-0036 §1): the embedder NEVER raises on a failed
call. Every failure path returns ``EmbedderResult(outcome != "ok")`` and
the search layer degrades to FTS-only.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from agora.settings import AgoraSettings

#: ADR-0036: the embed call embeds the query string only per search; the
#: backfill batches at most this many passages per call.
MAX_EMBED_BATCH = 64
MAX_EMBED_CHARS = 2000  # per text — well above the 800–1200 char passages


@dataclass(frozen=True)
class EmbedderResult:
    """One embed call's outcome. Never raises; failures are data."""

    outcome: str  # ok | http_error | timeout
    vectors: list[list[float]] = field(default_factory=list)
    dim: int | None = None
    detail: str = ""


class Embedder(Protocol):
    """The seam: pure interface consumed by ``services/library.py`` and
    ``services/embed_backfill.py``. Tests inject a deterministic fake."""

    @property
    def dim(self) -> int | None:
        """Configured/learned dimension, or None until first ok call."""
        ...

    async def embed(self, texts: list[str]) -> EmbedderResult:
        """Embed up to MAX_EMBED_BATCH texts in one call. 1:1 with input
        on ``ok``. Never raises."""
        ...


class OpenAICompatEmbedder:
    """OpenAI-compatible ``POST {base}/embeddings`` transport.

    Transport discipline mirrors ``OpenAICompatGateway`` (ADR-0036 §1):
    http/https only, redirects disabled (httpx default ``follow_redirects
    = False``), no proxy inheritance (``trust_env=False``), 30 s deadline.
    """

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str = "EMPTY",
        dim: int = 0,
        timeout_s: float = 30.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._api_key = api_key
        self._dim = dim or None
        self._timeout_s = timeout_s

    @property
    def dim(self) -> int | None:
        return self._dim

    def _validate(self, vectors: list[list[float]]) -> int | None:
        """Dim check: every vector must match. Returns dim or None on
        mismatch (the caller treats that as a failed call)."""
        if not vectors:
            return None
        seen = None
        for v in vectors:
            if seen is None:
                seen = len(v)
            elif len(v) != seen:
                return None
        if self._dim is not None and seen != self._dim:
            return None
        return seen

    async def embed(self, texts: list[str]) -> EmbedderResult:
        texts = [t[:MAX_EMBED_CHARS] for t in texts]
        if len(texts) > MAX_EMBED_BATCH:
            return EmbedderResult(outcome="http_error", detail="batch exceeds MAX_EMBED_BATCH")
        if not texts:
            return EmbedderResult(outcome="ok", vectors=[], dim=self._dim)
        payload = {"model": self._model, "input": texts}
        import httpx

        try:
            async with httpx.AsyncClient(
                timeout=self._timeout_s, follow_redirects=False, trust_env=False
            ) as client:
                resp = await client.post(
                    f"{self._base_url}/embeddings",
                    json=payload,
                    headers={"Authorization": f"Bearer {self._api_key}"},
                )
            if resp.status_code >= 400:
                return EmbedderResult(
                    outcome="http_error",
                    detail=f"{resp.status_code}: {resp.text[:300]}",
                )
            data = resp.json()
            # OpenAI shape: {"data": [{"embedding": [...], "index": i}, ...]}
            by_index = {d["index"]: d["embedding"] for d in data.get("data", [])}
            vectors = [by_index[i] for i in range(len(texts)) if i in by_index]
            if len(vectors) != len(texts):
                return EmbedderResult(
                    outcome="http_error",
                    detail="response item count mismatch",
                )
            dim = self._validate(vectors)
            if dim is None:
                return EmbedderResult(
                    outcome="http_error",
                    detail=f"dim mismatch (expected {self._dim})",
                )
            self._dim = dim
            return EmbedderResult(outcome="ok", vectors=vectors, dim=dim)
        except asyncio.CancelledError:
            return EmbedderResult(outcome="timeout", detail="cancelled")
        except Exception as exc:  # noqa: BLE001 — network boundary, same as gateway
            outcome = "timeout" if "timed out" in str(exc).lower() else "http_error"
            return EmbedderResult(outcome=outcome, detail=f"{exc!r}")


def make_embedder(settings: AgoraSettings) -> Embedder | None:
    """ADR-0036 §1: DISABLED by default. Returns None when
    ``AGORA_EMBED_BASE_URL`` is empty (the default) — the search layer
    then behaves exactly as the T5.4 FTS-only path."""
    if not settings.AGORA_EMBED_BASE_URL:
        return None
    return OpenAICompatEmbedder(
        base_url=settings.AGORA_EMBED_BASE_URL,
        model=settings.AGORA_EMBED_MODEL,
        api_key=settings.AGORA_EMBED_API_KEY,
        dim=settings.AGORA_EMBED_DIM,
        timeout_s=settings.AGORA_FETCH_TOTAL_DEADLINE_S,
    )


def embedder_fingerprint(settings: AgoraSettings) -> str:
    """Cache-key component (ADR-0036 §3): host + model + dim. Any embedder
    config change is a visible cache miss, never a silent re-rank. Empty
    string when disabled (fts results keep their T5.4 keys)."""
    if not settings.AGORA_EMBED_BASE_URL:
        return ""
    host = settings.AGORA_EMBED_BASE_URL.split("//", 1)[-1].split("/", 1)[0].lower()
    return f"emb|{host}|{settings.AGORA_EMBED_MODEL}|{settings.AGORA_EMBED_DIM}"


__all__ = [
    "Embedder",
    "EmbedderResult",
    "OpenAICompatEmbedder",
    "make_embedder",
    "embedder_fingerprint",
    "MAX_EMBED_BATCH",
]
