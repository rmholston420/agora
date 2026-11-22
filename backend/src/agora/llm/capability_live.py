"""Live endpoint probe for the capability suite (spec §21.5, T7.1).

A thin httpx executor of :class:`agora.llm.capability_tests.CapabilityProbe`
against an OpenAI-compatible endpoint. It is the ONLY transport the suite
uses for live runs, so every live acceptance result is a real call to the
fingerprinted endpoint — no scripted content, no invented configuration.

Honesty rules (§21.5 "unknown runtime settings are marked unknown; do not
fabricate them"):

* ``server_info`` reports the server version only from a header the server
  actually sends (``Server`` / ``X-Server``); otherwise it is ``unknown``.
* Runtime settings (context window, chat template, parser) are read from
  ``/v1/models`` when the fields exist; missing fields are ``unknown``.
* A request that errors at the HTTP layer returns ``http_error`` (with the
  status), NOT a fabricated batch.

Live calls are operator-authorized: the constructor takes an explicit
``authorize`` callable (the worker wires ``live_preflight.require_live``).
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from typing import Any

import httpx

from agora.llm.capability_tests import CapabilityRequest, ProbeResult


class LiveCapabilityProbe:
    """httpx executor of one capability request against ``base_url``."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        model: str,
        temperature: float = 1.0,
        top_p: float = 1.0,
        authorize: Callable[[], None] | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._model = model
        self._temperature = temperature
        self._top_p = top_p
        self._authorize = authorize
        # Cache the server/model metadata.
        self._server_info: dict[str, Any] | None = None

    # --- server_info ---------------------------------------------------------

    async def server_info(self) -> dict[str, Any]:
        """Fingerprint the endpoint (§21.5): endpoint, model id, server
        version, and runtime settings — unknowns stay ``unknown``."""
        if self._server_info is not None:
            return self._server_info
        if self._authorize is not None:
            self._authorize()
        info: dict[str, Any] = {
            "endpoint": self._base_url,
            "model_id": self._model,
            "server_fingerprint": "unknown",
            "runtime_settings": {
                "context_window": "unknown",
                "chat_template": "unknown",
                "parser": "unknown",
            },
        }
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                # /models gives the server's own view of the model.
                resp = await client.get(f"{self._base_url}/models")
                if resp.status_code < 400:
                    models = resp.json().get("data") or []
                    for m in models:
                        if m.get("id") == self._model or m.get("name") == self._model:
                            details = m.get("details") or {}
                            cw = details.get("context_length")
                            if cw is not None:
                                info["runtime_settings"]["context_window"] = int(cw)
                            if details.get("vocabulary"):
                                info["runtime_settings"]["vocabulary"] = details["vocabulary"]
                            break
                # Server version from a header (if the server sends one).
                for hdr in ("Server", "X-Server", "server"):
                    val = resp.headers.get(hdr)
                    if val:
                        info["server_fingerprint"] = val.strip()[:120]
                        break
        except Exception:  # noqa: BLE001 — metadata is best-effort, never fabricated
            pass
        self._server_info = info
        return info

    # --- complete -------------------------------------------------------------

    async def complete(self, req: CapabilityRequest, *, cancel: Any | None = None) -> ProbeResult:
        if self._authorize is not None:
            self._authorize()
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": list(req.messages),
            "max_tokens": req.max_tokens,
            "temperature": self._temperature,
            "top_p": self._top_p,
        }
        if req.response_format is not None:
            payload["response_format"] = req.response_format
        if req.tools is not None:
            payload["tools"] = req.tools
        started = time.monotonic()

        async def _post() -> httpx.Response:
            async with httpx.AsyncClient(timeout=req.timeout_s) as client:
                return await client.post(
                    f"{self._base_url}/chat/completions",
                    json=payload,
                    headers={"Authorization": f"Bearer {self._api_key}"},
                )

        try:
            if cancel is None:
                # A drip server (a byte per tick) defeats httpx's PER-READ
                # timeout: every read succeeds, so no total bound fires.
                # Enforce a TOTAL wall-clock deadline of req.timeout_s so the
                # request fails bounded (§21.5 "bounded, no hang").
                task = asyncio.create_task(_post())
                try:
                    resp = await asyncio.wait_for(asyncio.shield(task), timeout=req.timeout_s)
                except TimeoutError:
                    task.cancel()
                    with _suppress_cancelled():
                        await task
                    return ProbeResult(
                        outcome="timeout",
                        elapsed_ms=_ms(started),
                        usage={"uncertain": True},
                    )
                except Exception as exc:  # noqa: BLE001 — network boundary
                    return ProbeResult(
                        outcome=_exc_outcome(exc), elapsed_ms=_ms(started), raw=repr(exc)[:2000]
                    )
            else:
                # Run the request in a task; cancel the task (closing the
                # transport) when the caller's cancel event fires, so the
                # client closes promptly (§21.5 cancellation).
                task = asyncio.create_task(_post())
                waiter = asyncio.create_task(cancel.wait())
                done, _pending = await asyncio.wait(
                    {task, waiter}, timeout=req.timeout_s + 30.0, return_when=asyncio.FIRST_COMPLETED
                )
                waiter.cancel()
                if task not in done:
                    # No completion before the outer bound: force-close.
                    task.cancel()
                    with _suppress_cancelled():
                        await task
                    return ProbeResult(
                        outcome="cancelled" if cancel.is_set() else "timeout", elapsed_ms=_ms(started)
                    )
                task.cancel()
                try:
                    resp = task.result()
                except asyncio.CancelledError:
                    return ProbeResult(outcome="cancelled", elapsed_ms=_ms(started))
                except httpx.HTTPStatusError as exc:
                    resp = exc.response
                except Exception as exc:  # noqa: BLE001
                    return ProbeResult(
                        outcome=_exc_outcome(exc), elapsed_ms=_ms(started), raw=repr(exc)[:2000]
                    )
        except Exception as exc:  # noqa: BLE001 — network boundary
            return ProbeResult(outcome=_exc_outcome(exc), elapsed_ms=_ms(started), raw=repr(exc)[:2000])

        if resp is None:
            return ProbeResult(outcome="timeout", elapsed_ms=_ms(started))
        if resp.status_code >= 400:
            return ProbeResult(
                outcome="http_error",
                elapsed_ms=_ms(started),
                raw=f"HTTP {resp.status_code}: {resp.text[:2000]}",
            )
        try:
            data = resp.json()
        except ValueError as exc:
            return ProbeResult(outcome="http_error", elapsed_ms=_ms(started), raw=f"non-JSON body: {exc}")
        choice = (data.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        content = message.get("content")
        tool_args: str | None = None
        tool_calls = message.get("tool_calls") or []
        if tool_calls:
            fn = tool_calls[0].get("function") or {}
            tool_args = fn.get("arguments")
        usage = data.get("usage") or {}
        return ProbeResult(
            outcome="ok",
            content=content,
            tool_args=tool_args,
            finish_reason=choice.get("finish_reason"),
            usage=usage or None,
            elapsed_ms=_ms(started),
            raw=resp.text[:20000],
        )


def _ms(started: float) -> int:
    return int((time.monotonic() - started) * 1000)


def _exc_outcome(exc: BaseException) -> str:
    text = str(exc).lower()
    if "timed out" in text or "timeout" in text:
        return "timeout"
    return "http_error"


def _suppress_cancelled() -> Any:
    import contextlib

    return contextlib.suppress(asyncio.CancelledError)
