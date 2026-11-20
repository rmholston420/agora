"""Explicit live invocation example (spec §21.1). Marked live_model: excluded from
ordinary runs (addopts) and, if run explicitly, skipped unless the operator has
authorized via AGORA_LIVE=1 + AGORA_LIVE_AUTH=<operator token>.
"""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.live_model


def test_live_model_requires_authorization() -> None:
    # If this test ever executes (authorized run), it must reach a real :8090 model.
    # In unauthorized explicit runs the autouse fixture skips before reaching here.
    import urllib.request

    with urllib.request.urlopen("http://127.0.0.1:8090/v1/models", timeout=10) as r:
        assert r.status == 200
