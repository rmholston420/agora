"""EXP REQ 16 — seed-dir materializer (last Blocker 1 piece).

The Hermes Agent driver runs `hermes -p coder -z <prompt>` with
cwd at `task["source_path"]`, so that directory must be an
existing repo checked out at the instance's `base_commit`. This
module materializes it:

  git clone --no-checkout <url> <seed_dir>
  git -C <seed_dir> checkout <base_commit>

The clone URL is derived from `instance.repo` (GitHub form
`owner/name` -> `https://github.com/owner/name.git`), overridable
via `url=` (tests use a local bare repo, zero network).

Fail-closed: a checkout that does not land exactly on
`base_commit` raises; a half-cloned seed dir is removed so a retry
starts clean. No model calls; git only.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from exp_req_16_instance_adapter import Instance, instance_to_task


def default_url(repo: str) -> str:
    if repo.startswith(("http://", "https://", "git@", "file://", "/")):
        return repo
    return f"https://github.com/{repo}.git"


def _run_git(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    proc = subprocess.run(["git", *args], cwd=str(cwd) if cwd else None,
                          capture_output=True, text=True, timeout=600)
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed ({proc.returncode}): "
                           f"{proc.stderr.strip()}")
    return proc


def materialize_seed(instance: Instance, seed_root: str | Path, *,
                     url: str | None = None) -> Path:
    seed_dir = Path(seed_root) / instance.instance_id.replace("/", "_")
    if seed_dir.exists():
        raise FileExistsError(f"seed dir already exists: {seed_dir} "
                              "(remove it or use a fresh seed_root)")
    _run_git("clone", "--no-checkout", url or default_url(instance.repo),
             str(seed_dir))
    try:
        _run_git("-C", str(seed_dir), "checkout", "--quiet", instance.base_commit)
        head = _run_git("-C", str(seed_dir), "rev-parse", "HEAD").stdout.strip()
        if head != instance.base_commit:
            raise RuntimeError(f"checkout landed on {head}, "
                               f"expected {instance.base_commit}")
    except Exception:
        shutil.rmtree(seed_dir, ignore_errors=True)  # never leave a half-seed
        raise
    return seed_dir


def prepare_task(instance: Instance, seed_root: str | Path, *,
                 url: str | None = None) -> dict:
    """Materialize the seed dir and return the driver task dict."""
    seed_dir = materialize_seed(instance, seed_root, url=url)
    return instance_to_task(instance, seed_dir)
