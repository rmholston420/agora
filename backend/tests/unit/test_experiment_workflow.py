"""ADR-0090 GPU scheduling: enqueue routes by gpu_exclusive."""

import pytest

from agora.runtime import experiment_workflow
from agora.runtime.experiment_workflow import (
    EXPERIMENT_GPU_QUEUE_NAME,
    EXPERIMENT_QUEUE_NAME,
    enqueue_experiment,
    run_experiment,
)


@pytest.mark.asyncio
async def test_gpu_exclusive_enqueues_on_gpu_queue(monkeypatch):
    calls: list[tuple] = []

    async def fake_enqueue(queue_name, func, *args, **kwargs):
        calls.append((queue_name, func, args))

    monkeypatch.setattr(experiment_workflow.DBOS, "enqueue_workflow_async", fake_enqueue)
    await enqueue_experiment("p1", gpu_exclusive=True)
    assert calls == [(EXPERIMENT_GPU_QUEUE_NAME, run_experiment, ("p1",))]


@pytest.mark.asyncio
async def test_non_gpu_enqueues_on_general_queue(monkeypatch):
    calls: list[tuple] = []

    async def fake_enqueue(queue_name, func, *args, **kwargs):
        calls.append((queue_name, func, args))

    monkeypatch.setattr(experiment_workflow.DBOS, "enqueue_workflow_async", fake_enqueue)
    await enqueue_experiment("p2", gpu_exclusive=False)
    assert calls == [(EXPERIMENT_QUEUE_NAME, run_experiment, ("p2",))]
