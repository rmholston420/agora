"""EXP REQ 14 C2: production Hermes `coder` driver adapter.

Turns the frozen per-feature brief into one `hermes -p coder -z`
session in the workspace and returns the token charge for
`drive_arm`'s `BudgetGuard`. Fire-time only: callers must run
`drive.preflight()` first (the CLI does, and refuses on any red).

Token accounting: prefer the session's own usage block when the
CLI emits one; otherwise fall back to a conservative chars/4
estimate of the brief + returned transcript. Never report 0 for a
session that ran — an uncharged session would defeat the budget
guard. A non-zero exit raises: a dead session is not a feature
build, and charging for it would corrupt the death-checkpoint
logic. No model calls happen at import or in tests (fake commands
only).
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from exp_req_14.battery import FEATURES


def build_brief(feature, arm: str, workspace: Path) -> str:
    """Frozen feature brief: implement exactly this feature in
    `workspace`, then stop. The acceptance suite in
    `exp_req_14/acceptance/` is the contract.

    Arm A (unconstrained): any order, any batching within the
    session. Arm B (sliced): one feature per session, stop at the
    slice boundary — do not start the next feature; the F3
    cross-cutting exception is implemented in this session only
    where its acceptance tests require it, and never deferred.
    """
    if arm == "B":
        slicing = (
            "SLICED arm: implement ONLY this feature as one self-contained "
            "slice, then stop at the slice boundary. Do not start or "
            "pre-implement any other feature. "
        )
        if feature.cross_cutting:
            slicing += (
                "This is the named cross-cutting exception (F3): touch "
                "all monetary fields as its acceptance tests require, "
                "but still do not implement other features. "
            )
    else:
        slicing = (
            "UNCONSTRAINED arm: implement this feature in any way that "
            "passes its acceptance tests; batching with other features "
            "is permitted. "
        )
    return (
        f"EXP REQ 14 C2, arm {arm}. Implement feature {feature.fid}: "
        f"{feature.name}. Workspace: {workspace}. "
        f"{slicing}"
        f"Implement only this feature. Do not modify the acceptance "
        f"tests at {workspace}/test_acceptance.py. Run the acceptance "
        "tests and fix until they pass, then stop and report tokens used."
    )


def _tokens_from_usage(payload: object, brief: str, transcript: str) -> int:
    """Prefer the CLI's own usage block; fall back to chars/4.

    Accepts either a nested ``usage``/``token_usage`` block or a flat
    ``--usage-file`` payload (top-level ``total_tokens``).
    """
    if isinstance(payload, dict):
        usage = payload.get("usage") or payload.get("token_usage") or payload
        if isinstance(usage, dict) and usage:
            total = usage.get("total_tokens") or (
                int(usage.get("prompt_tokens", 0)) + int(usage.get("completion_tokens", 0))
            )
            if total:
                return int(total)
    return max(1, (len(brief) + len(transcript)) // 4)


def make_coder_driver(
    *,
    hermes_cmd: str | None = None,
    timeout_s: float = 3600.0,
    extra_env: dict[str, str] | None = None,
):
    """Return a `driver_fn(feature, arm, workspace) -> tokens` that
    drives one Hermes `coder` session per feature."""
    cmd = hermes_cmd or os.environ.get("HERMES_BIN", "hermes")

    def coder_driver(feature, arm: str, workspace: Path) -> int:
        brief = build_brief(feature, arm, workspace)
        env = dict(os.environ, HERMES_PROFILE="coder")
        env.pop("AGORA_LIVE_DISPATCH", None)
        env.pop("AGORA_LIVE", None)
        if extra_env:
            env.update(extra_env)
        usage_path = workspace / f".usage-{feature.fid}.json"
        proc = subprocess.run(
            [cmd, "-p", "coder", "-z", brief, "--usage-file", str(usage_path)],
            cwd=str(workspace), capture_output=True, text=True,
            timeout=timeout_s, env=env,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"coder session for {feature.fid} exited {proc.returncode}: "
                f"{proc.stderr.strip()[:300]}"
            )
        payload = None
        try:
            payload = json.loads(usage_path.read_text())
        except (OSError, json.JSONDecodeError, ValueError):
            pass  # no usage file: fall back to chars/4 estimate
        return _tokens_from_usage(payload, brief, proc.stdout)

    return coder_driver


def dry_run_order(seed: int = 14) -> list[str]:
    """Feature ids in the randomized order `drive_arm` will use —
    for pre-fire inspection without driving anything."""
    from exp_req_14.battery import randomized_order

    return [f.fid for f in randomized_order(seed)]


if __name__ == "__main__":
    # No model calls: print the frozen brief for the first feature.
    print(build_brief(FEATURES[0], "A", Path("/tmp/c2-workspace")))
