"""Shared unit-test environment hygiene.

The persistent terminal shell sources ``.env.local`` (``set -a && .
.env.local``), which exports ~32 ``AGORA_*``/``DBOS_*`` variables that leak
into ``_env_file=None`` settings and flip safety-default pins (e.g. a leaked
``AGORA_TAVILY_API_KEY`` makes a "no key" provider typed-unavailable test see
a key; a leaked ``AGORA_FETCH_ALLOW_LOCAL_FIXTURES`` changes prod app Host
validation). The durable fix is an autouse fixture that scrubs every
``AGORA_*``/``DBOS_*`` key before each unit test (mirrors the original
per-file fixture in ``test_settings.py``). Unit tests are pure or
fixture-backed — none rely on the ambient env.
"""

from __future__ import annotations

import os

import pytest


@pytest.fixture(autouse=True)
def _clean_agora_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for prefix in ("AGORA_", "DBOS_"):
        for key in [k for k in os.environ if k.startswith(prefix)]:
            monkeypatch.delenv(key, raising=False)
