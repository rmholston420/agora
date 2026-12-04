"""Model gateway and attempt control (spec §10.5–§10.7, T3.2).

Two gateway implementations behind one interface:

* :class:`FakeGateway` — deterministic, scripted. The default (
  ``AGORA_MODEL_FAKE=True``). Scripts map a logical key to an ordered
  list of physical responses; special entries produce errors or hangs.
  The hang mode exists so cancellation can be tested without a real
  network.
* :class:`LiveGateway` — explicit adapter to the loopback OpenAI-compatible
  endpoint (``AGORA_MODEL_BASE_URL``). Live calls remain OPT-IN and
  capability-blocked: the runner refuses to dispatch unless the caller
  has passed a capability gate (P5/P7 wire the real report check in).

Retry control is EXPLICIT and bounded: :class:`AttemptRunner` performs at
most ``max_invalid`` physical attempts; every attempt is recorded by the
recorder BEFORE any validation decision (request accounting, §10.6).
There are no hidden retries: the number of gateway dispatches equals the
number of recorded attempts exactly (asserted in T3.2 acceptance).
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from agora.core.errors import model_error
from agora.db.models import ModelOutcome

#: Default budget of invalid physical attempts before the logical
#: decision fails (T3.2 acceptance: "three invalid fails").
DEFAULT_MAX_INVALID = 3


@dataclass(frozen=True)
class ModelRequest:
    """One logical model request. ``settings`` must never carry secrets
    (§10.2); the profile model name and sampling knobs live here."""

    logical_key: str
    profile_model: str
    messages: list[dict[str, Any]]
    settings: Mapping[str, Any] = field(default_factory=dict)
    timeout_s: float = 180.0


@dataclass
class GatewayResult:
    """Physical gateway outcome for one dispatch."""

    outcome: ModelOutcome
    content: str | None = None
    usage: dict[str, Any] | None = None
    finish_reason: str | None = None
    raw: str | None = None
    elapsed_ms: int = 0

    @property
    def ok(self) -> bool:
        return self.outcome == ModelOutcome.ok


class ModelGateway(Protocol):
    """Gateway interface. ``cancel`` is the caller's cancel event; a
    well-behaved gateway returns ``cancelled`` promptly when it is set."""

    name: str

    async def complete(self, req: ModelRequest, *, cancel: asyncio.Event | None = None) -> GatewayResult: ...


def _sleeping_chunk(cancel: asyncio.Event, tick: float = 0.01) -> None:
    """Poll the cancel event while sleeping (fake hang primitive)."""
    while not cancel.is_set():
        time.sleep(tick)


class FakeGateway:
    """Scripted deterministic gateway (default mode).

    ``script[logical_key]`` is an ordered list of entries:

    * ``{"content": str, "usage": dict?}`` — a completed response;
    * ``"http_error"`` — an HTTP failure outcome;
    * ``"hang"`` — blocks until the cancel event is set, then returns
      ``cancelled`` (cancellation test primitive);
    * ``"timeout"`` — immediate timeout outcome.

    Unscripted logical keys use ``default`` (a single ok response by
    default). The dispatch counter is exposed for the "no hidden
    retries" assertion.
    """

    def __init__(
        self,
        script: Mapping[str, Sequence[Any]] | None = None,
        *,
        default: Sequence[Any] | None = None,
    ) -> None:
        self.name = "fake"
        self._script: dict[str, list[Any]] = {k: list(v) for k, v in (script or {}).items()}
        self._default = list(default) if default is not None else [{"content": "ok"}]
        self.dispatches: list[str] = []  # logical keys, in dispatch order

    async def complete(self, req: ModelRequest, *, cancel: asyncio.Event | None = None) -> GatewayResult:
        started = time.monotonic()
        self.dispatches.append(req.logical_key)
        entries = self._script.get(req.logical_key, self._default)
        idx = len([d for d in self.dispatches if d == req.logical_key]) - 1
        entry = entries[idx] if idx < len(entries) else entries[-1]
        if entry == "hang":
            if cancel is None:
                # A hang with no cancel event is a caller bug; fail closed.
                return GatewayResult(
                    outcome=ModelOutcome.timeout,
                    elapsed_ms=_ms(started),
                    raw="fake hang without cancel event",
                )
            await asyncio.to_thread(_sleeping_chunk, cancel)
            return GatewayResult(outcome=ModelOutcome.cancelled, elapsed_ms=_ms(started))
        if isinstance(entry, dict) and entry.get("delay") is not None:
            # Scripted latency (recovery/crash tests): sleep the delay, then
            # ok response — still honoring the cancel event. Count down the
            # delay in small slices so a cancel() issued mid-delay returns
            # promptly; the old code spun on "wait until cancel is set",
            # which a healthy run (cancel never issued) never reaches and
            # therefore hangs forever.
            delay = float(entry["delay"])
            if cancel is None:
                await asyncio.sleep(delay)
            else:
                deadline = time.monotonic() + delay
                while not cancel.is_set():
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        break
                    await asyncio.sleep(min(0.02, remaining))
                if cancel.is_set():
                    return GatewayResult(outcome=ModelOutcome.cancelled, elapsed_ms=_ms(started))
            return GatewayResult(
                outcome=ModelOutcome.ok,
                content=str(entry.get("content", "")),
                usage=dict(entry.get("usage") or {"prompt_tokens": 1, "completion_tokens": 1}),
                finish_reason="stop",
                raw=str(entry.get("content", "")),
                elapsed_ms=_ms(started),
            )
        if entry == "http_error":
            return GatewayResult(outcome=ModelOutcome.http_error, elapsed_ms=_ms(started), raw="fake 500")
        if entry == "timeout":
            return GatewayResult(outcome=ModelOutcome.timeout, elapsed_ms=_ms(started))
        content = str(entry.get("content", ""))
        usage = dict(entry.get("usage") or {"prompt_tokens": 1, "completion_tokens": 1})
        return GatewayResult(
            outcome=ModelOutcome.ok,
            content=content,
            usage=usage,
            finish_reason="stop",
            raw=content,
            elapsed_ms=_ms(started),
        )


class LiveGateway:
    """Explicit live adapter (spec §10.7).

    Refuses to dispatch unless the injected capability gate passes —
    live calls are opt-in AND capability-blocked. The gate is a zero-arg
    callable returning a bool (P7 wires the capability-report check;
    tests pass a stub).
    """

    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        capability_ok: Callable[[], bool],
        timeout_s: float = 180.0,
    ) -> None:
        self.name = "live"
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._capability_ok = capability_ok
        self._timeout_s = timeout_s

    async def complete(self, req: ModelRequest, *, cancel: asyncio.Event | None = None) -> GatewayResult:
        started = time.monotonic()
        if not self._capability_ok():
            raise model_error("live model is capability-blocked (no passing report)")
        payload: dict[str, Any] = {
            "model": req.profile_model,
            "messages": list(req.messages),
            **dict(req.settings),
        }
        import httpx

        try:
            async with httpx.AsyncClient(timeout=self._timeout_s) as client:
                resp = await client.post(
                    f"{self._base_url}/chat/completions",
                    json=payload,
                    headers={"Authorization": f"Bearer {self._api_key}"},
                )
            if resp.status_code >= 400:
                return GatewayResult(
                    outcome=ModelOutcome.http_error,
                    elapsed_ms=_ms(started),
                    raw=resp.text[:2000],
                )
            data = resp.json()
            choice = data["choices"][0]
            content = choice.get("message", {}).get("content")
            usage = data.get("usage") or {}
            return GatewayResult(
                outcome=ModelOutcome.ok,
                content=content,
                usage=usage or None,
                finish_reason=choice.get("finish_reason"),
                raw=resp.text[: _success_raw_cap(req)],
                elapsed_ms=_ms(started),
            )
        except asyncio.CancelledError:
            return GatewayResult(outcome=ModelOutcome.cancelled, elapsed_ms=_ms(started))
        except Exception as exc:  # noqa: BLE001 — network layer boundary
            outcome = ModelOutcome.timeout if "timed out" in str(exc).lower() else ModelOutcome.http_error
            return GatewayResult(outcome=outcome, elapsed_ms=_ms(started), raw=f"{exc!r}")


def _success_raw_cap(req: ModelRequest) -> int:
    """Char budget for the persisted success-path raw response.

    A thinking model returns ``reasoning_content`` AND ``content`` in one
    envelope, drawn from a single ``max_tokens`` budget; ~4 chars/token for
    Qwen-class BPE, up to ~8 with JSON escaping (quotes/newlines double).
    Sizing from the request's real limit (not a flat constant) with a 20k
    floor keeps post-hoc invalid analysis possible — the old flat 20000
    cap truncated legitimate 32–65k envelopes mid-string and destroyed the
    raw for offline replay (ADR-SDX-023).
    """
    max_tokens = int(req.settings.get("max_tokens") or 0)
    return max(20_000, max_tokens * 8)


def _ms(started: float) -> int:
    return int((time.monotonic() - started) * 1000)


Validator = Callable[[str], bool]
"""``content -> valid``. Raises nothing; False means invalid output."""


class AttemptRunner:
    """Explicit, bounded retry control + request accounting (spec §10.6).

    * At most ``max_invalid`` PHYSICAL attempts per logical request.
    * Every attempt is recorded (via ``recorder``) before the next
      dispatch decision — the recorded attempt count ALWAYS equals the
      gateway dispatch count (no hidden retries).
    * ``cancel()`` sets the cancel event; in-flight gateways must honor
      it and return ``cancelled`` promptly.
    """

    def __init__(
        self,
        gateway: ModelGateway,
        validator: Validator,
        recorder: Callable[..., Awaitable[None]],
        *,
        max_invalid: int = DEFAULT_MAX_INVALID,
        gpu_snapshot: Callable[[], Any] | None = None,
        repair_feedback: Callable[[str], str | None] | None = None,
    ) -> None:
        if max_invalid < 1:
            raise ValueError("max_invalid must be >= 1")
        self._gateway = gateway
        self._validator = validator
        self._recorder = recorder
        self._max_invalid = max_invalid
        self._cancel = asyncio.Event()
        #: §19.2: optional sync reader returning the device snapshot dict
        #: (``None`` when unavailable) — read around every physical attempt.
        self._gpu_snapshot = gpu_snapshot
        #: T8.2 live-run defect fix: optional ``content -> diagnosis`` callable.
        #: When present and the attempt is invalid, its return (a model-readable
        #: error description) is appended as a user message to the NEXT attempt's
        #: request, so the repair is informed rather than a blind identical
        #: re-send. ``None`` (default) preserves the legacy blind-retry behavior.
        self._repair_feedback = repair_feedback

    def cancel(self) -> None:
        """Cancellation interface (T3.2): prompt, idempotent."""
        self._cancel.set()

    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set()

    async def run(self, req: ModelRequest) -> GatewayResult:
        """Execute the bounded attempt loop. Returns the final ok result;
        raises :class:`DomainError` (``model_error``) when the budget is
        exhausted or the attempt was cancelled/errored terminally.

        When ``repair_feedback`` is configured (T8.2 live-run defect fix), an
        ``invalid_output`` attempt appends the validator's diagnosis of that
        exact output to the request's message list, so the repair attempt sees
        WHAT was wrong rather than repeating the identical request. The
        enrichment is local to this logical request: it mutates a copy of the
        message list and only accumulates the latest failure (the prior
        diagnosis + its broken output stay in context, which is what lets the
        model converge)."""
        current = ModelRequest(
            logical_key=req.logical_key,
            profile_model=req.profile_model,
            messages=list(req.messages),
            settings=dict(req.settings),
            timeout_s=req.timeout_s,
        )
        for attempt in range(1, self._max_invalid + 1):
            if attempt == 1:
                self._cancel.clear()
            # §19.2: attach a start/end GPU snapshot to this physical attempt.
            gpu_started = self._gpu_snapshot() if self._gpu_snapshot is not None else None
            result = await self._gateway.complete(current, cancel=self._cancel)
            gpu_ended = self._gpu_snapshot() if self._gpu_snapshot is not None else None
            outcome = result.outcome
            if outcome == ModelOutcome.ok:
                try:
                    valid = self._validator(result.content or "")
                except Exception:  # noqa: BLE001 — validator is caller code
                    valid = False
                if not valid:
                    outcome = ModelOutcome.invalid_output
            await self._recorder(
                logical_key=current.logical_key,
                attempt=attempt,
                profile_model=current.profile_model,
                outcome=outcome,
                usage=result.usage,
                finish_reason=result.finish_reason,
                raw_response=result.raw,
                elapsed_ms=result.elapsed_ms,
                gpu_started=gpu_started,
                gpu_ended=gpu_ended,
                # ADR-0078 / CFG-001: the EFFECTIVE (outbound) settings are
                # exactly ``current.settings`` — the dict the gateway expands
                # verbatim into the wire payload (``**dict(req.settings)``).
                # Recording them per attempt makes "recorded effective ==
                # outbound request" auditable.
                effective_settings=dict(current.settings),
            )
            if outcome == ModelOutcome.ok:
                return result
            if outcome in (ModelOutcome.cancelled, ModelOutcome.timeout, ModelOutcome.http_error):
                raise model_error(f"model attempt failed: {outcome.value}")
            # invalid_output: informed repair attempt follows (next loop).
            if self._repair_feedback is not None:
                try:
                    diagnosis = self._repair_feedback(result.content or "")
                except Exception:  # noqa: BLE001 — feedback is caller code
                    diagnosis = None
                if diagnosis:
                    current = ModelRequest(
                        logical_key=current.logical_key,
                        profile_model=current.profile_model,
                        messages=[*current.messages, {"role": "user", "content": diagnosis}],
                        settings=dict(current.settings),
                        timeout_s=current.timeout_s,
                    )
        raise model_error(f"model output invalid after {self._max_invalid} attempts")
