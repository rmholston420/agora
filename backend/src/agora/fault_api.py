"""T3.8 — standalone fake-mode API runner for the control-recovery crash test.

The control-recovery crash point (``control``) lives in the API command path
(spec §15/§16.2): the operator's control command commits its durable effect
(receipt + room state) and then the process crashes BEFORE the HTTP response
returns. This module is the real API process the harness SIGKILLs: it builds
the fake-mode app (known operator token from ``AGORA_OPERATOR_TOKEN``), runs it
under uvicorn on ``AGORA_API_PORT``, and stays alive serving until killed.

The ordinary test process is network-guarded (only 127.0.0.1:5435 is reachable
from it — spec §21.1), so the *subprocess* drives its own command: when
``AGORA_TARGET_ROOM`` / ``AGORA_COMMAND`` / ``AGORA_IDEMPOTENCY_KEY`` are set,
after the server is ready the runner sends that one control command to itself
and writes the HTTP outcome (status + body) to ``AGORA_RESULT_FILE``.

  * crash run   — the command is armed (``AGORA_FAULT_POINT=control`` +
                  ``AGORA_FAULT_ROOM``); the effect commits, the hook signals
                  (``AGORA_FAULT_SIGNAL``) and blocks, so the HTTP response
                  never returns and the result file is never written. The
                  harness SIGKILLs the process with the effect already durable.
  * recovery run— no fault env; the SAME idempotency key is re-sent and the
                  receipt-guard replays the original response without
                  re-applying the effect; the runner records that replayed
                  response in ``AGORA_RESULT_FILE`` for the harness to assert.

Usage::

    AGORA_OPERATOR_TOKEN=<32+ hex> AGORA_API_PORT=<port> python -m agora.fault_api
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time
import urllib.request


def _self_trigger(port: int, *, room: str | None, command: str) -> None:
    """Send the one command to this process's own API server and record the
    outcome. Room-scoped command (``room`` set): ``/api/rooms/{room}/commands/{command}``;
    global command (``room`` is None, e.g. ``kill``): ``/api/global/{command}``."""
    key = os.environ["AGORA_IDEMPOTENCY_KEY"]
    token = os.environ.get("AGORA_OPERATOR_TOKEN", "")
    result_file = os.environ["AGORA_RESULT_FILE"]
    path = f"/api/rooms/{room}/commands/{command}" if room else f"/api/global/{command}"
    url = f"http://127.0.0.1:{port}{path}"
    req = urllib.request.Request(
        url,
        data=b"{}",
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Idempotency-Key": key,
            "Host": f"127.0.0.1:{port}",
            "Authorization": f"Bearer {token}" if token else "",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            status = resp.status
            body = json.loads(resp.read().decode("utf-8") or "{}")
    except Exception as exc:  # noqa: BLE001 — a non-2xx / error is a recorded outcome
        status = getattr(getattr(exc, "code", None), "code", None) or 0
        try:
            body = json.loads(exc.read().decode("utf-8") or "{}")  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001
            body = {"error": repr(exc)}
    with open(result_file, "w", encoding="utf-8") as fh:
        json.dump({"status_code": status, "body": body}, fh)
    print(f"fault-api: self-trigger {command} -> {status}", flush=True)


def main() -> int:
    import uvicorn

    from agora.main import create_app
    from agora.settings import load_settings

    settings = load_settings()
    settings.validate_safety()
    # Fake-mode only (spec §21.4): the control effect is a pure DB mutation and
    # never touches the model, but force fake so the config gate is uniform.
    settings = settings.model_copy(update={"AGORA_MODEL_FAKE": True})

    app = create_app(settings)
    port = int(os.environ["AGORA_API_PORT"])
    print(f"fault-api: serving on 127.0.0.1:{port} (fault armed if AGORA_FAULT_POINT set)", flush=True)

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    deadline = time.monotonic() + 60
    while not server.started:
        if time.monotonic() > deadline:
            print("fault-api: server did not become ready in time", flush=True)
            return 1
        time.sleep(0.1)

    room = os.environ.get("AGORA_TARGET_ROOM")
    if room:
        # Drive the one command from inside the subprocess (the test process
        # cannot reach the API port under the §21.1 offline guard).
        _self_trigger(port, room=room, command=os.environ["AGORA_COMMAND"])
    elif os.environ.get("AGORA_GLOBAL_COMMAND"):
        # T-KILL-1 (SOC-11 11f): drive the global command (``kill``) from
        # inside the subprocess, same self-trigger pattern.
        _self_trigger(port, room=None, command=os.environ["AGORA_GLOBAL_COMMAND"])

    print("fault-api: idle (waiting for SIGKILL)", flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass
    finally:
        server.should_exit = True
    return 0


if __name__ == "__main__":
    sys.exit(main())
