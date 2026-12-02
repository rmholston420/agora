"""T3.2 acceptance (spec §10.5–§10.7, T3.2 row 1642–1644).

* invalid-invalid-valid repair succeeds (explicit, bounded retries)
* three invalid outputs fail the logical request
* every physical attempt is recorded (model_calls rows)
* a hanging fake cancels promptly via the cancellation interface
* no hidden retries: gateway dispatch count == recorded attempt count
* live gateway stays capability-blocked (no dispatch without a gate)

The gateway/runner tests are pure (fake only, no DB). The recorder test
uses the real Postgres (integration) to prove ``model_calls`` accounting.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import Awaitable, Callable

import pytest
from sqlalchemy import func, select

from agora.core.errors import DomainError, ErrorCode
from agora.db.models import ModelCall
from agora.db.session import make_engine, make_session_factory
from agora.llm.attempts import logical_key_for, make_db_recorder
from agora.llm.gateway import (
    AttemptRunner,
    FakeGateway,
    GatewayResult,
    LiveGateway,
    ModelRequest,
    _success_raw_cap,
)
from agora.settings import load_settings

pytestmark = [pytest.mark.integration]


def _req(key: str) -> ModelRequest:
    return ModelRequest(
        logical_key=key,
        profile_model="fake-model",
        messages=[{"role": "user", "content": "hi"}],
    )


def _recorder() -> tuple[list[dict], Callable[..., Awaitable[None]]]:
    """In-memory recorder; returns (log, recorder)."""
    log: list[dict] = []

    async def record(**kwargs) -> None:
        log.append(kwargs)

    return log, record


# --- invalid-invalid-valid repair -------------------------------------------


async def test_repair_invalid_invalid_valid():
    gw = FakeGateway({"k": [{"content": "bad"}, {"content": "bad"}, {"content": "good"}]})
    log, record = _recorder()
    runner = AttemptRunner(gw, validator=lambda c: c == "good", recorder=record)
    result = await runner.run(_req("k"))
    assert result.outcome.value == "ok"
    assert result.content == "good"
    assert len(log) == 3  # all three attempts accounted
    assert [r["outcome"].value for r in log] == ["invalid_output", "invalid_output", "ok"]
    assert [r["attempt"] for r in log] == [1, 2, 3]
    assert len(gw.dispatches) == 3  # no hidden retries


# --- three invalid fails ------------------------------------------------------


async def test_three_invalid_fails():
    gw = FakeGateway({"k": [{"content": "x"}, {"content": "x"}, {"content": "x"}]})
    log, record = _recorder()
    runner = AttemptRunner(gw, validator=lambda c: False, recorder=record)
    with pytest.raises(DomainError) as ei:
        await runner.run(_req("k"))
    assert ei.value.code == ErrorCode.model_error
    assert "3 attempts" in ei.value.message
    assert len(gw.dispatches) == 3  # bounded: exactly max_invalid
    assert len(log) == 3


# --- no hidden retries --------------------------------------------------------


async def test_no_hidden_retries():
    gw = FakeGateway({"k": [{"content": "good"}]})
    log, record = _recorder()
    runner = AttemptRunner(gw, validator=lambda c: True, recorder=record)
    await runner.run(_req("k"))
    assert len(gw.dispatches) == 1
    assert len(log) == 1


# --- hanging fake cancels promptly --------------------------------------------


async def test_hanging_fake_cancels_promptly():
    gw = FakeGateway({"k": ["hang"]})
    log, record = _recorder()
    runner = AttemptRunner(gw, validator=lambda c: True, recorder=record)
    started = time.monotonic()
    task = asyncio.create_task(runner.run(_req("k")))
    await asyncio.sleep(0.2)
    assert not task.done()  # still hanging
    runner.cancel()
    with pytest.raises(DomainError) as ei:
        await asyncio.wait_for(task, timeout=5)
    assert ei.value.code == ErrorCode.model_error
    assert "cancelled" in ei.value.message
    assert time.monotonic() - started < 2.0  # prompt
    assert len(gw.dispatches) == 1
    assert log[0]["outcome"].value == "cancelled"


# --- scripted delay returns after the delay (regression) -----------------------


async def test_delayed_fake_returns_after_delay():
    """A scripted-delay entry must return `ok` once the delay elapses, even when
    the runner's cancel event is never set (a healthy run). Regression: the
    pre-fix branch reused the cancel-driven `_sleeping_chunk` spin, which hung
    forever whenever `cancel` was passed but never set — the live dev worker
    (AGORA_FAKE_DELAY_S>0) wedged at the first model call for minutes."""
    gw = FakeGateway({"k": [{"delay": 0.2, "content": "good"}]})
    log, record = _recorder()
    runner = AttemptRunner(gw, validator=lambda c: c == "good", recorder=record)
    result = await asyncio.wait_for(runner.run(_req("k")), timeout=5)
    assert result.outcome.value == "ok"
    assert result.content == "good"
    assert len(gw.dispatches) == 1


async def test_delayed_fake_cancels_mid_delay():
    """A cancel() issued during a scripted delay must return `cancelled`
    promptly — not after the full delay elapses."""
    gw = FakeGateway({"k": [{"delay": 10.0, "content": "good"}]})
    log, record = _recorder()
    runner = AttemptRunner(gw, validator=lambda c: True, recorder=record)
    started = time.monotonic()
    task = asyncio.create_task(runner.run(_req("k")))
    await asyncio.sleep(0.2)
    assert not task.done()  # delay still counting down
    runner.cancel()
    with pytest.raises(DomainError) as ei:
        await asyncio.wait_for(task, timeout=5)
    assert ei.value.code == ErrorCode.model_error
    assert "cancelled" in ei.value.message
    assert time.monotonic() - started < 2.0  # prompt, not the full 10 s delay


# --- terminal error stops the loop ---------------------------------------------


async def test_http_error_terminates():
    gw = FakeGateway({"k": ["http_error"]})
    log, record = _recorder()
    runner = AttemptRunner(gw, validator=lambda c: True, recorder=record)
    with pytest.raises(DomainError) as ei:
        await runner.run(_req("k"))
    assert ei.value.code == ErrorCode.model_error
    assert "http_error" in ei.value.message
    assert len(gw.dispatches) == 1  # no retry on HTTP error
    assert log[0]["outcome"].value == "http_error"


# --- cancellation interface -----------------------------------------------------


async def test_cancel_is_idempotent():
    runner = AttemptRunner(FakeGateway(), validator=lambda c: True, recorder=_recorder()[1])
    runner.cancel()
    runner.cancel()
    assert runner.cancelled


# --- live gateway capability gate -----------------------------------------------


async def test_live_gateway_capability_blocked():
    calls: list[str] = []

    def gate() -> bool:
        return False

    gw = LiveGateway("http://127.0.0.1:8090/v1", "EMPTY", capability_ok=gate)

    async def fake_post(*a, **k):
        calls.append("dispatched")

    # No httpx client should ever dispatch: the gate raises first.
    with pytest.raises(DomainError) as ei:
        await gw.complete(_req("k"))
    assert ei.value.code == ErrorCode.model_error
    assert "capability-blocked" in ei.value.message
    assert calls == []


async def test_live_gateway_gate_passes_allows_dispatch_path():
    # Gate passes: the dispatch path is reached (httpx will 404/refuse on
    # the stub URL — we only assert the gate did NOT block the dispatch).
    gw = LiveGateway("http://127.0.0.1:1/v1", "EMPTY", capability_ok=lambda: True, timeout_s=2)
    result = await gw.complete(_req("k"))
    # Loopback port 1 is closed -> http_error outcome, NOT a capability raise.
    assert result.outcome.value == "http_error"


# --- model_calls accounting (real Postgres) --------------------------------------


@pytest.fixture(scope="module")
def engine():
    return make_engine(load_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


async def test_attempts_recorded_in_model_calls(session_factory):
    key = logical_key_for(str(uuid.uuid4()), 1)
    gw = FakeGateway({key: [{"content": "bad"}, {"content": "bad"}, {"content": "good"}]})
    record = make_db_recorder(session_factory)
    runner = AttemptRunner(gw, validator=lambda c: c == "good", recorder=record)
    await runner.run(ModelRequest(logical_key=key, profile_model="fake-model", messages=[]))
    async with session_factory() as session:
        rows = (await session.execute(select(ModelCall).where(ModelCall.logical_key == key))).scalars().all()
    assert len(rows) == 3
    assert [r.attempt for r in rows] == [1, 2, 3]
    assert [r.outcome.value for r in rows] == ["invalid_output", "invalid_output", "ok"]
    assert rows[2].usage is not None


async def test_recorder_replay_dedupes(session_factory):
    key = logical_key_for(str(uuid.uuid4()), 2, repair_number=1)
    assert key.endswith(":r1")
    record = make_db_recorder(session_factory)
    from agora.db.models import ModelOutcome

    for _ in range(3):  # recovery replay of the same physical attempt
        await record(
            logical_key=key,
            attempt=1,
            profile_model="fake-model",
            outcome=ModelOutcome.ok,
            usage={"prompt_tokens": 1, "completion_tokens": 1},
        )
    async with session_factory() as session:
        n = (
            await session.execute(
                select(func.count()).select_from(ModelCall).where(ModelCall.logical_key == key)
            )
        ).scalar_one()
    assert n == 1  # no double-count on replay


# --- T8.2 live-run defect: informed repair (repair_feedback) ---------------------


class _CapturingGateway(FakeGateway):
    """A FakeGateway that records the message list of every dispatch, so a
    test can assert what the model actually saw on each attempt."""

    def __init__(self, *a, **k) -> None:
        super().__init__(*a, **k)
        self.seen_messages: list[list[dict]] = []

    async def complete(self, req: ModelRequest, *, cancel: asyncio.Event | None = None) -> GatewayResult:  # type: ignore[override]
        self.seen_messages.append([dict(m) for m in req.messages])
        return await super().complete(req, cancel=cancel)


async def test_repair_sees_validation_diagnosis():
    """An invalid attempt's diagnosis is appended to the NEXT attempt's
    request — the repair is informed, not a blind identical re-send (the
    run-2 submit_synthesis failure mode)."""
    gw = _CapturingGateway({"k": [{"content": "bad"}, {"content": "good"}]})
    log, record = _recorder()
    runner = AttemptRunner(
        gw,
        validator=lambda c: c == "good",
        recorder=record,
        repair_feedback=lambda c: f"Your output was invalid: {c!r}. Fix it.",
    )
    result = await runner.run(_req("k"))
    assert result.outcome.value == "ok"
    assert len(gw.seen_messages) == 2
    # Attempt 1: the original request, untouched.
    assert gw.seen_messages[0] == [{"role": "user", "content": "hi"}]
    # Attempt 2: original + the diagnosis of attempt 1's broken output.
    assert gw.seen_messages[2 - 1][0] == {"role": "user", "content": "hi"}
    assert gw.seen_messages[1][1]["role"] == "user"
    assert "bad" in gw.seen_messages[1][1]["content"]  # the exact broken output
    assert "invalid" in gw.seen_messages[1][1]["content"]


async def test_repair_accumulates_latest_failure():
    """A second invalid attempt appends ITS diagnosis too (context accumulates,
    which is what lets the model converge over the bounded budget)."""
    gw = _CapturingGateway({"k": [{"content": "bad1"}, {"content": "bad2"}, {"content": "good"}]})
    log, record = _recorder()
    runner = AttemptRunner(
        gw,
        validator=lambda c: c == "good",
        recorder=record,
        repair_feedback=lambda c: f"fix {c}",
    )
    result = await runner.run(_req("k"))
    assert result.outcome.value == "ok"
    assert len(gw.seen_messages) == 3
    assert [m["content"] for m in gw.seen_messages[2]] == ["hi", "fix bad1", "fix bad2"]


async def test_no_feedback_preserves_blind_retry():
    """Default (no repair_feedback): the request is byte-identical across
    attempts — the legacy behavior is unchanged."""
    gw = _CapturingGateway({"k": [{"content": "bad"}, {"content": "good"}]})
    log, record = _recorder()
    runner = AttemptRunner(gw, validator=lambda c: c == "good", recorder=record)
    await runner.run(_req("k"))
    assert gw.seen_messages[0] == gw.seen_messages[1]
    assert len(gw.seen_messages[1]) == 1  # no appended message


# --- ADR-SDX-023: success-path raw cap sized from the request -----------------


async def test_success_raw_cap_sized_from_max_tokens():
    """The success-path raw cap scales with the request's real max_tokens
    (thinking models return reasoning_content AND content in one envelope),
    with a 20k floor — replacing the flat 20000 that destroyed long raws."""
    # no max_tokens -> floor
    assert _success_raw_cap(ModelRequest(logical_key="k", profile_model="m", messages=[])) == 20_000
    # max_tokens=8000 (the qwen3.8-27b profile) -> 64k, comfortably above a real
    # 32-65k thinking envelope.
    assert (
        _success_raw_cap(
            ModelRequest(logical_key="k", profile_model="m", messages=[], settings={"max_tokens": 8000})
        )
        == 64_000
    )
    # a small max_tokens still yields the 20k floor (never below it).
    assert (
        _success_raw_cap(
            ModelRequest(logical_key="k", profile_model="m", messages=[], settings={"max_tokens": 100})
        )
        == 20_000
    )


async def test_live_gateway_keeps_full_thinking_envelope(monkeypatch):
    """A 40k response body (reasoning + content) survives intact when the
    request declares max_tokens=8000, and is truncated to the 20k floor when
    it doesn't — the before/after the ADR-SDX-022 json_corruption replay
    was confounded by."""
    import json

    import httpx

    big_content = "x" * 30_000
    envelope = {
        "choices": [
            {
                "finish_reason": "stop",
                "message": {
                    "role": "assistant",
                    "content": big_content,
                    "reasoning_content": "y" * 10_000,
                },
            }
        ],
        "usage": {"completion_tokens": 10_000},
    }
    body = json.dumps(envelope)
    assert len(body) > 20_000  # would have been truncated by the old flat cap

    class _Resp:
        status_code = 200

        def json(self):
            return envelope

        @property
        def text(self):
            return body

    class _Client:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, *a, **k):
            return _Resp()

    monkeypatch.setattr(httpx, "AsyncClient", _Client)
    gw = LiveGateway("http://127.0.0.1:1/v1", "EMPTY", capability_ok=lambda: True)

    # request declares the real budget -> cap 64k -> full body kept.
    result = await gw.complete(
        ModelRequest(logical_key="k", profile_model="m", messages=[], settings={"max_tokens": 8000})
    )
    assert result.outcome.value == "ok"
    assert result.raw == body  # not truncated
    assert result.content == big_content

    # request without max_tokens -> 20k floor -> truncated (legacy behavior).
    result2 = await gw.complete(ModelRequest(logical_key="k", profile_model="m", messages=[]))
    assert result2.outcome.value == "ok"
    assert len(result2.raw) == 20_000
