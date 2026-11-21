"""T3.8 — standalone fake-mode worker runner for the SIGKILL crash harness.

Spec §21.4: the crash tests use "SIGKILL against real fake-mode worker
processes and SQL/API assertions, not mocked exceptions alone". This module is
the real worker process the harness SIGKILLs: it boots a fake-mode
:class:`~agora.runtime.worker.Worker` (startup recovery + queue registration,
exactly like ``dev-worker``) and triggers ONE specific durable path, then stays
alive serving the queue until the harness kills it.

The shared dev database accumulates leftover work across runs, so the runner is
**target-specific** — it enqueues/dispatches only the entity the test seeded,
never the ambient leftovers:

  ``AGORA_TARGET_ACTIVATION=<id>``  enqueue exactly this activation (its
                                    workflow runs and reaches the ``
                                    model_request`` / ``domain_committed``
                                    fault points).
  ``AGORA_TARGET_OUTBOX=1``         run one outbox dispatch pass (claims the
                                    seeded outbox row, enqueues it, and reaches
                                    the ``enqueued`` fault point before ack).
  (neither)                         dev mode: dispatch the durable outbox +
                                    all queued activations.

A fault point armed via the ``AGORA_FAULT_POINT`` / ``AGORA_FAULT_SIGNAL`` /
``AGORA_FAULT_DECISION`` / ``AGORA_FAULT_ACTIVATION`` / ``AGORA_FAULT_ROOM``
environment (see :mod:`agora.runtime.fault`) makes an in-flight durable step
signal the harness and then block at that exact moment, so the harness can
``SIGKILL`` the process with the partial state already durable. The fault is
scoped to the seeded entity, so a leftover workflow/outbox row can never fire it
first. With no fault env the process is a plain fake-mode worker.

The deterministic gateway defaults to a valid ``write_note`` batch so the model
step records an ``ok`` attempt (the T-REC-1 crash window is "ok attempt
recorded, response not yet persisted"); ``AGORA_FAKE_BATCH`` overrides content.

Usage::

    AGORA_TARGET_ACTIVATION=<id> python -m agora.fault_runner
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import sys


def _default_batch() -> str:
    import uuid

    return json.dumps(
        {
            "schema_version": 1,
            "summary": "fault-runner note",
            "actions": [{"type": "write_note", "content": f"fault-runner-{uuid.uuid4().hex[:8]}"}],
        },
        sort_keys=True,
        separators=(",", ":"),
    )


async def _amain() -> int:
    from agora.db.session import make_engine, make_session_factory
    from agora.llm.gateway import FakeGateway
    from agora.runtime.worker import Worker
    from agora.services.mutations import MutationService
    from agora.settings import load_settings

    settings = load_settings()
    settings.validate_safety()
    # The crash harness is fake-mode only (spec §21.4 "fake-mode"): force the
    # deterministic gateway regardless of how the process was launched.
    settings = settings.model_copy(update={"AGORA_MODEL_FAKE": True})

    batch = os.environ.get("AGORA_FAKE_BATCH") or _default_batch()
    engine = make_engine(settings)
    session_factory = make_session_factory(engine)
    mutation = MutationService(session_factory)
    gateway = FakeGateway(default=[{"content": batch}])

    # A per-cycle executor id (AGORA_EXECUTOR_ID) keeps the crash + its recovery
    # pair bound to one DBOS executor while isolating consecutive crash cycles
    # from each other (a recovery worker reuses the same id to adopt the dead
    # executor's pending workflows — the documented restart path).
    executor_id = os.environ.get("AGORA_EXECUTOR_ID", "").strip() or "agora-fault-worker"
    worker = Worker(settings, session_factory, mutation, gateway, executor_id=executor_id)
    report = await worker.start()
    armed = os.environ.get("AGORA_FAULT_POINT", "")
    target = os.environ.get("AGORA_TARGET_ACTIVATION", "")
    outbox = os.environ.get("AGORA_TARGET_OUTBOX", "") == "1"
    print(
        f"fault-runner: started executor={worker.executor_id} armed={armed or 'none'} "
        f"target={target or ('outbox' if outbox else 'none')} "
        f"recovered={report.recovered_workflows} interrupted={report.interrupted_requests}",
        flush=True,
    )

    # Trigger exactly ONE durable path (never the ambient leftovers):
    if target:
        await worker.enqueue_activation(target)
    elif outbox:
        try:
            await worker.dispatch_outbox()
        except Exception as exc:  # noqa: BLE001 — a dispatch error must not hide startup
            print(f"fault-runner: dispatch_outbox error: {exc!r}", flush=True)
    else:
        for _label, _coro in (("outbox", worker.dispatch_outbox()), ("pending", worker.dispatch_pending())):
            try:
                await _coro
            except Exception as exc:  # noqa: BLE001
                print(f"fault-runner: dispatch_{_label} error: {exc!r}", flush=True)

    print(
        "fault-runner: serving"
        + (f" (fault {armed} armed — waiting for SIGKILL)" if armed else " (no fault armed)"),
        flush=True,
    )

    # Keep the process alive: an armed in-flight hook blocks (a worker thread
    # for the workflow points, the main loop for `enqueued`); an unarmed run
    # just idles. SIGKILL is unconditional, so the harness never waits this
    # loop out.
    try:
        while True:
            await asyncio.sleep(3600)
    except asyncio.CancelledError:
        pass
    finally:
        with contextlib.suppress(Exception):
            await worker.stop()
        await engine.dispose()
    return 0


def main() -> int:
    try:
        return asyncio.run(_amain())
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
