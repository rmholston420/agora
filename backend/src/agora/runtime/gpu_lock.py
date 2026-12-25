"""ADR-0090 GPU exclusivity: one process-wide GPU lock.

``ExperimentPlan.gpu_exclusive`` means the plan's arm-seeds use the
GPU (VRAM-heavy inference/training) and must never overlap with any
other GPU experiment. The executor is synchronous, so a plain
``threading.Lock`` held for the whole plan is the enforcement point:
within one worker process, two ``gpu_exclusive`` plans can never run
arm-seeds concurrently. Non-exclusive plans never touch the lock.

Cross-process exclusivity is the DBOS queue layer
(``agora-experiments-gpu``, concurrency 1) in
``runtime/experiment_workflow`` — this lock is the in-process backstop
for the service-level execution path.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager

GPU_LOCK = threading.Lock()


@contextmanager
def gpu_exclusive_lock() -> Iterator[None]:
    """Hold the process-wide GPU lock for the duration of the block."""
    GPU_LOCK.acquire()
    try:
        yield
    finally:
        GPU_LOCK.release()
