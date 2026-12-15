"""ADR-0015 (Motion 03-F6, operator-authorized A1): the worker's default DBOS
executor id must be STABLE across a restart so ``recover_workflows`` (executor-
scoped) re-enqueues the same process's interrupted PENDING workflows. The old
random-per-launch id made a mid-run upgrade replay nothing (the 2026-12-15 live
burn's silent n_repaired=0). Pure-function test — no DB.
"""

from __future__ import annotations

import pytest

from agora.runtime.worker import _default_executor_id
from agora.settings import AgoraSettings


def _settings(**kw: object) -> AgoraSettings:
    return AgoraSettings(_env_file=None, **kw)  # type: ignore[arg-type]


def test_explicit_executor_id_wins() -> None:
    s = _settings(AGORA_EXECUTOR_ID="  my-stable-id  ")
    assert _default_executor_id(s) == "my-stable-id"  # stripped, verbatim


def test_default_is_hostname_stable() -> None:
    # The default derives from the hostname (a `docker restart` of the same
    # container preserves it), so it is byte-identical across launches.
    import socket

    s = _settings()
    assert _default_executor_id(s) == f"agora-worker-{socket.gethostname().strip()}"
    # And it is deterministic (two calls, same value — the whole point of A1).
    assert _default_executor_id(s) == _default_executor_id(s)


def test_no_random_when_hostname_available(monkeypatch: pytest.MonkeyPatch) -> None:
    # With a real hostname there must be NO random component: two independent
    # settings objects yield the same id.
    import socket

    monkeypatch.setattr(socket, "gethostname", lambda: "afixedhost")
    assert _default_executor_id(_settings()) == "agora-worker-afixedhost"


def test_random_fallback_only_when_hostname_empty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Empty/unavailable hostname -> random (last resort). Still a well-formed id;
    # the burn driver's fail-closed guard treats an unstabilizable id as RED
    # before it would ever burn the GPU slot. (gethostname() returns "" rather
    # than raising in practice, so that is the branch under test.)
    import socket

    monkeypatch.setattr(socket, "gethostname", lambda: "")
    val = _default_executor_id(_settings())
    assert val.startswith("agora-worker-")
    assert len(val) > len("agora-worker-")  # the random hex suffix is present
