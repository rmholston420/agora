"""T8.2 live-run defect: the inference-gate slot-acquire bound must be
operator-configurable (settings.AGORA_GATE_ACQUIRE_TIMEOUT_S), not a
hardcoded 600 s.

Pure unit test: no DB connection is opened — only the bound resolution and
the GateTimeoutError surfacing are exercised (with a tiny bound so the
timeout actually fires against a locked slot).
"""

from __future__ import annotations

import asyncio

import pytest

from agora.runtime.gate import DEFAULT_ACQUIRE_TIMEOUT_S, GateTimeoutError, InferenceGate
from agora.settings import AgoraSettings


def _settings(**kw: object) -> AgoraSettings:
    return AgoraSettings(_env_file=None, **kw)  # type: ignore[arg-type]


def test_default_bound_is_configurable_setting() -> None:
    s = _settings(AGORA_GATE_ACQUIRE_TIMEOUT_S=7200.0)
    gate = InferenceGate(s)
    assert gate._default_timeout_s == 7200.0


def test_settings_default_is_3600_not_600() -> None:
    # T8.2 defect fix: the old hardcoded 600 s died activations on a
    # single-slot 27B endpoint; the settings default is now 3600 s.
    s = _settings()
    assert s.AGORA_GATE_ACQUIRE_TIMEOUT_S == 3600.0
    gate = InferenceGate(s)
    assert gate._default_timeout_s == 3600.0
    assert gate._default_timeout_s != DEFAULT_ACQUIRE_TIMEOUT_S  # module fallback stays 600


def test_gate_falls_back_to_module_constant_without_field() -> None:
    # A settings-like object without the field (legacy/test doubles) must
    # still get the module-constant bound, not AttributeError.
    class _Bare:
        AGORA_GLOBAL_INFERENCE_SLOTS = 1

    gate = InferenceGate(_Bare())  # type: ignore[arg-type]
    assert gate._default_timeout_s == DEFAULT_ACQUIRE_TIMEOUT_S


async def test_timeout_surfaces_configured_bound() -> None:
    # A fake dedicated connection whose try-lock always fails (slot held
    # elsewhere) -> acquire must time out at the TINY configured bound.
    # No real DB connection is opened (the fake is injected directly).
    class _BusyConn:
        def is_closed(self) -> bool:
            return False

        async def fetchval(self, *a, **k) -> bool:
            return False

        async def close(self) -> None:
            pass

    s = _settings(AGORA_GATE_ACQUIRE_TIMEOUT_S=0.2)
    b = InferenceGate(s)
    b._conn = _BusyConn()  # type: ignore[assignment]
    with pytest.raises(GateTimeoutError) as ei:
        await asyncio.wait_for(b.acquire(), timeout=5)
    assert "0.2s" in str(ei.value)  # the configured bound, not the 600 fallback
