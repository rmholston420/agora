"""EXP REQ 16 live runner adapter: argv-safe, container-arm aware.

`exp_req_16_tuning_run.live_runner_factory` splits a command
string on whitespace — quoting breaks there. This adapter takes
an argv list and appends the instance_id as the last argument,
mapping the exit code onto the frozen failure buckets:

- 0  -> ("valid", True)
- 1  -> ("valid", False)   (tests ran and failed)
- anything else / timeout / spawn error -> ("infra", False)

`container_arm_command()` builds the mcl-lab podman invocation
with the two launch requirements that silently empty the
workspace when missed: `--network slirp4netns` (default `none`
kills every model call) and the pinned image
`mcl-agent-runtime:3.0.0`. No containers start at import or in
tests — fake commands only.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path

from exp_req_16_tuning_run import InstanceResult, TuningRun  # noqa: F401  (re-export for callers)

Runner = Callable[[dict], tuple[str, bool]]

DEFAULT_IMAGE = "mcl-agent-runtime:3.0.0"
DEFAULT_NETWORK = "slirp4netns"


def make_runner(command: list[str], *, timeout_s: float = 3600.0) -> Runner:
    """Argv-list runner: `<command> <instance_id>` -> (bucket, passed)."""
    if not command:
        raise ValueError("runner command must be non-empty")

    def run(instance: dict) -> tuple[str, bool]:
        try:
            proc = subprocess.run(
                [*command, instance["instance_id"]],
                capture_output=True, text=True, timeout=timeout_s, check=False,
            )
        except (subprocess.TimeoutExpired, OSError):
            return "infra", False
        if proc.returncode == 0:
            return "valid", True
        if proc.returncode == 1:
            return "valid", False
        return "infra", False

    return run


def container_arm_command(
    *,
    image: str = DEFAULT_IMAGE,
    network: str = DEFAULT_NETWORK,
    workspace: Path | None = None,
    entrypoint: str = "/workspace/run_instance.sh",
) -> list[str]:
    """Podman argv for one tuning instance inside the mcl-agent
    container. The instance_id is appended by `make_runner`."""
    argv = ["podman", "run", "--rm", "--network", network]
    if workspace is not None:
        argv += ["-v", f"{workspace}:/workspace:Z"]
    argv += [image, entrypoint]
    return argv


def smoke_check(command: list[str], *, timeout_s: float = 60.0) -> bool:
    """Cheap pre-fire check: the command exists and can start.
    Runs with the sentinel instance id `--smoke`; a runner that
    treats unknown ids as infra (exit != 0,1) still proves the
    spawn path. Returns True iff the process spawned at all."""
    try:
        subprocess.run(
            [*command, "--smoke"], capture_output=True, text=True, timeout=timeout_s,
        )
        return True
    except (subprocess.TimeoutExpired, OSError):
        return False
