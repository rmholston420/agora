"""EXP REQ 16 — Hermes Agent driver (the live engine).

Agora's only agent is Hermes Agent. The engine contract from
`exp_req_16_live_runner` is `task dict -> {test_name: bool}`; this
module implements it with Hermes, not any external coding agent:

  1. run `hermes -p coder -z <prompt>` with cwd at task["source_path"]
     (the seeded repo at base_commit) — same harness pattern as
     EXP REQ 13's hermes_harness;
  2. apply the instance's test patch (fail-closed on apply error);
  3. run FAIL_TO_PASS / PASS_TO_PASS tests via an injected
     `run_tests` callable and return per-test outcomes.

The default `run_tests` fails closed: per-repo test invocation is
SWE-bench eval-script territory and must never be guessed — a wrong
test command silently manufactures PASS/FAIL. Supply a real
run_tests at fire time; fixture tests inject fakes.

Hermes failures (nonzero exit / timeout) raise HermesRunError so the
live runner buckets the instance as infra, not as a judged failure.
"""
from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable

from exp_req_16_instance_adapter import Instance

HermesRunner = Callable[..., "subprocess.CompletedProcess"]
RunTests = Callable[[str, Instance], dict]  # (seed_dir, instance) -> {test: bool}


class HermesRunError(RuntimeError):
    """Hermes did not complete the task (infra, not a judged fail)."""


class TestExecutionError(RuntimeError):
    """Test patch / test execution failed (infra)."""
    __test__ = False  # not a pytest test class


def _default_hermes_runner(argv: list[str], *, cwd: str, timeout_s: int):
    return subprocess.run(argv, cwd=cwd, capture_output=True, text=True,
                          timeout=timeout_s)


def run_hermes(prompt: str, *, cwd: str, hermes: str = "hermes",
               profile: str = "coder", timeout_s: int = 3600,
               runner: HermesRunner | None = None,
               extra_argv: tuple[str, ...] = (),
               usage_file: str | Path | None = None) -> None:
    """Run one-shot Hermes in `cwd`. Raise HermesRunError on any
    nonzero exit or timeout — the instance must not be judged on a
    session that never completed. `extra_argv` is inserted before
    `-z` (e.g. a `--reasoning LEVEL` config axis). `usage_file`
    writes the session's flat `total_tokens` record (hermes
    `--usage-file`) so compute-matching gates can run afterwards."""
    argv = [hermes, "-p", profile, *extra_argv,
            *(("--usage-file", str(usage_file)) if usage_file else ()),
            "-z", prompt]
    try:
        proc = (runner or _default_hermes_runner)(
            argv, cwd=str(cwd), timeout_s=timeout_s)
    except subprocess.TimeoutExpired as exc:
        raise HermesRunError(f"hermes timed out after {timeout_s}s") from exc
    if proc.returncode != 0:
        raise HermesRunError(
            f"hermes exited {proc.returncode}: {proc.stderr.strip()[-500:]}")


def capture_patch(seed_dir: str | Path) -> str:
    """The agent's working-tree diff vs HEAD (staged + unstaged).
    Empty string is legitimate (no change) — tests judge it."""
    proc = subprocess.run(["git", "diff", "HEAD"], cwd=str(seed_dir),
                          capture_output=True, text=True)
    if proc.returncode != 0:
        raise HermesRunError(f"git diff failed ({proc.returncode}): "
                             f"{proc.stderr.strip()}")
    return proc.stdout


def apply_test_patch(seed_dir: str | Path, test_patch: str) -> None:
    """Apply the instance's test patch. Fail-closed: an apply error
    is infra, never a silently-skipped test set."""
    if not test_patch.strip():
        return
    with tempfile.NamedTemporaryFile("w", suffix=".patch", delete=False) as fh:
        fh.write(test_patch)
        patch_file = fh.name
    proc = subprocess.run(["git", "apply", patch_file], cwd=str(seed_dir),
                          capture_output=True, text=True)
    if proc.returncode != 0:
        raise TestExecutionError(f"git apply test_patch failed "
                                 f"({proc.returncode}): {proc.stderr.strip()}")


def _unwired_run_tests(seed_dir: str, instance: Instance) -> dict:
    raise TestExecutionError(
        "run_tests is unwired: per-repo FAIL_TO_PASS/PASS_TO_PASS "
        "execution must be supplied at fire time (SWE-bench eval "
        "scripts are per-repo; never guessed)")


_PYTEST_RESULT_RE = re.compile(r"^(.+?)\s+(PASSED|FAILED|ERROR|SKIPPED)\b")


def run_tests_from_eval_script(seed_dir: str, instance: Instance, *,
                               runner: Callable[..., "subprocess.CompletedProcess"] | None = None,
                               timeout_s: int = 1800, **_ignored: object) -> dict:
    """Run the instance's SWE-bench `eval_script` in `seed_dir` and
    map pytest verbose results to the required test lists.

    Fail-closed: no eval_script on the record → TestExecutionError
    (never guess a test command); spawn failure / timeout → infra.
    A nonzero eval-script exit is NOT infra — failing tests are the
    measurement. A required test absent from the pytest output is
    recorded False (absence of evidence is not a pass, matching
    `evaluate()`'s rule).
    """
    if not instance.eval_script.strip():
        raise TestExecutionError(
            f"instance {instance.instance_id} carries no eval_script; "
            "refusing to guess a test command")
    try:
        proc = (runner or _default_hermes_runner)(
            ["bash", "-c", instance.eval_script], cwd=str(seed_dir),
            timeout_s=timeout_s)
    except subprocess.TimeoutExpired as exc:
        raise TestExecutionError(
            f"eval_script timed out after {timeout_s}s") from exc
    except OSError as exc:
        raise TestExecutionError(f"eval_script spawn failed: {exc}") from exc
    parsed: dict[str, bool] = {}
    for line in (proc.stdout or "").splitlines():
        m = _PYTEST_RESULT_RE.match(line.strip())
        if m:
            parsed[m.group(1)] = m.group(2) == "PASSED"
    return {name: parsed.get(name, False)
            for name in (*instance.fail_to_pass, *instance.pass_to_pass)}


def run_tests_pytest_direct(seed_dir: str, instance: Instance, *,
                            runner: Callable[..., "subprocess.CompletedProcess"] | None = None,
                            timeout_s: int = 1800,
                            python: str | None = None,
                            pytest_flags: tuple[str, ...] = ("--no-header",)) -> dict:
    """... (see run_tests_pytest_direct_with_presence) ..."""
    outcomes, _present = run_tests_pytest_direct_with_presence(
        seed_dir, instance, runner=runner, timeout_s=timeout_s,
        python=python, pytest_flags=pytest_flags)
    return outcomes


def run_tests_pytest_direct_with_presence(seed_dir: str, instance: Instance, *,
                            runner: Callable[..., "subprocess.CompletedProcess"] | None = None,
                            timeout_s: int = 1800,
                            python: str | None = None,
                            pytest_flags: tuple[str, ...] = ("--no-header",)) -> tuple[dict, set]:
    """Like run_tests_pytest_direct, plus the set of required IDs
    actually collected at run time. `validate_env` uses presence to
    tell a test that *failed* from one that the test patch *adds*
    (absent at base_commit, judged only after the patch lands).

    Run FAIL_TO_PASS + PASS_TO_PASS node IDs directly with pytest.
    This is the path for real SWE-bench records, which no longer
    carry an `eval_script` (the harness generates it at eval time).
    `python` selects the interpreter — at fire time this is the
    repo venv (`<seed_dir>/.venv/bin/python`, auto-detected by the
    live runner); it defaults to `sys.executable`. `pytest_flags`
    is era-dependent: `--no-header` exists only in pytest >= 7, so
    presets for pytest 5.x/6.x repos set it to (). Fail-closed:
    empty required set, spawn failure, or timeout are infra — never
    a manufactured pass.
    """
    required = (*instance.fail_to_pass, *instance.pass_to_pass)
    if not required:
        raise TestExecutionError(
            f"instance {instance.instance_id} has no FAIL_TO_PASS or "
            "PASS_TO_PASS tests; refusing to judge vacuously")
    # Run per parent FILE, then resolve each required node id
    # against the parsed results. The dataset truncates parametrized
    # ids at the first space (e.g. `test_basic[not true-False]` is
    # recorded as `test_basic[not`), so node-id selection aborts
    # collection on those. Resolution: exact match wins; otherwise
    # prefix matches (`collected.startswith(required + ' ')`) all
    # count — the required id passes iff >=1 match exists and every
    # match passes. No match -> False (absent, as before).
    files: dict[str, list[str]] = {}
    bare: list[str] = []
    for name in required:
        if "::" in name:
            files.setdefault(name.split("::", 1)[0], []).append(name)
        else:
            # Bare test names (sympy-19040's dataset records no
            # file path). Resolved by a repo-wide `-k` run below.
            bare.append(name)
    parsed: dict[str, bool] = {}
    for path in files:
        argv = [python or sys.executable, "-m", "pytest", "-v",
                *pytest_flags, path]
        try:
            proc = (runner or _default_hermes_runner)(
                argv, cwd=str(seed_dir), timeout_s=timeout_s)
        except subprocess.TimeoutExpired as exc:
            raise TestExecutionError(
                f"pytest run timed out after {timeout_s}s") from exc
        except OSError as exc:
            raise TestExecutionError(f"pytest spawn failed: {exc}") from exc
        for line in (proc.stdout or "").splitlines():
            m = _PYTEST_RESULT_RE.match(line.strip())
            if m:
                parsed[m.group(1)] = m.group(2) == "PASSED"
    if bare:
        # One repo-wide run selecting every bare name via -k, then
        # resolve by exact node-id suffix (`::name` or `::name[...]`).
        argv = [python or sys.executable, "-m", "pytest", "-v",
                *pytest_flags, "-k", " or ".join(bare)]
        try:
            proc = (runner or _default_hermes_runner)(
                argv, cwd=str(seed_dir), timeout_s=timeout_s)
        except subprocess.TimeoutExpired as exc:
            raise TestExecutionError(
                f"pytest run timed out after {timeout_s}s") from exc
        except OSError as exc:
            raise TestExecutionError(f"pytest spawn failed: {exc}") from exc
        for line in (proc.stdout or "").splitlines():
            m = _PYTEST_RESULT_RE.match(line.strip())
            if m:
                parsed[m.group(1)] = m.group(2) == "PASSED"
    out: dict[str, bool] = {}
    present: set[str] = set()
    for name in required:
        if "::" not in name:
            matches = [v for k, v in parsed.items()
                       if k.endswith("::" + name)
                       or k.endswith("::" + name + "[")]
            if matches:
                present.add(name)
            out[name] = bool(matches) and all(matches)
            continue
        if name in parsed:
            out[name] = parsed[name]
            present.add(name)
            continue
        matches = [parsed[k] for k in parsed
                   if k.startswith(name + " ")]
        if matches:
            present.add(name)
        out[name] = bool(matches) and all(matches)
    return out, present


def run_tests_default(seed_dir: str, instance: Instance, **kwargs) -> dict:
    """Dispatch: eval_script when the record carries one, else
    pytest-direct. One entry point for the live runner."""
    if instance.eval_script.strip():
        return run_tests_from_eval_script(seed_dir, instance, **kwargs)
    return run_tests_pytest_direct(seed_dir, instance, **kwargs)


def make_engine(instance: Instance, *, hermes_runner: HermesRunner | None = None,
                run_tests: RunTests | None = None, hermes: str = "hermes",
                profile: str = "coder", timeout_s: int = 3600,
                python: str | None = None,
                pytest_flags: tuple[str, ...] | None = None,
                extra_argv: tuple[str, ...] = (),
                usage_file: str | Path | None = None) -> Callable[[dict], dict]:
    """Return the injected-engine callable for one instance. The
    closure needs the Instance (test_patch + test lists) because the
    task dict carries only task_id / source_path / prompt. `python`
    (the repo venv interpreter) is forwarded to run_tests only when
    set, so two-argument injected fakes keep working."""
    def engine(task: dict) -> dict:
        seed_dir = task["source_path"]
        run_hermes(task["prompt"], cwd=seed_dir, hermes=hermes,
                   profile=profile, timeout_s=timeout_s,
                   runner=hermes_runner, extra_argv=extra_argv,
                   usage_file=usage_file)
        apply_test_patch(seed_dir, instance.test_patch)
        if python or pytest_flags is not None:
            kwargs: dict = {}
            if python:
                kwargs["python"] = python
            if pytest_flags is not None:
                kwargs["pytest_flags"] = pytest_flags
            return (run_tests or _unwired_run_tests)(
                seed_dir, instance, **kwargs)
        return (run_tests or _unwired_run_tests)(seed_dir, instance)
    return engine
