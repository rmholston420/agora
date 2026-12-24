"""EXP REQ 20 F1/F4 barrier hook (design dd233dd).

Pure unit tests for ``_test_barrier``: no DB, no worker. Production
inertness is the contract — the hook must be a no-op when
``AGORA_TEST_BARRIER_DIR`` is unset.
"""

from __future__ import annotations

import os
import threading
import time

import pytest

from agora.services.outbox import _test_barrier


def test_inert_when_env_unset(monkeypatch, tmp_path):
    monkeypatch.delenv("AGORA_TEST_BARRIER_DIR", raising=False)
    start = time.monotonic()
    _test_barrier(["row-1"])
    assert time.monotonic() - start < 1.0
    assert not (tmp_path / "claim-entered").exists()


def test_blocks_until_go_then_returns(monkeypatch, tmp_path):
    monkeypatch.setenv("AGORA_TEST_BARRIER_DIR", str(tmp_path))
    monkeypatch.setenv("AGORA_TEST_BARRIER_TIMEOUT", "10")

    def release():
        time.sleep(0.3)
        (tmp_path / "go").touch()

    threading.Thread(target=release).start()
    start = time.monotonic()
    _test_barrier(["row-42", "row-43"])
    assert time.monotonic() - start >= 0.3
    assert (tmp_path / "claim-entered").read_text().splitlines() == ["row-42", "row-43"]


def test_timeout_raises(monkeypatch, tmp_path):
    monkeypatch.setenv("AGORA_TEST_BARRIER_DIR", str(tmp_path))
    monkeypatch.setenv("AGORA_TEST_BARRIER_TIMEOUT", "0.2")
    with pytest.raises(TimeoutError):
        _test_barrier(["row-1"])


def test_no_env_leak_from_shell(monkeypatch):
    # The hook must not fire just because a previous shell exported it.
    assert "AGORA_TEST_BARRIER_DIR" not in os.environ
