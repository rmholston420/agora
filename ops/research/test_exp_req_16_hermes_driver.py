"""Hermes driver tests — fakes only, zero model calls, zero GPU."""
import subprocess

import pytest

from exp_req_16_hermes_driver import (
    HermesRunError, TestExecutionError, apply_test_patch, capture_patch,
    make_engine, run_hermes,
)
from exp_req_16_instance_adapter import evaluate, instance_to_task, load_instance
from exp_req_16_seed import materialize_seed


def _git(*args, cwd, env_extra=None):
    import os
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
           "PATH": "/usr/bin:/bin"}
    if env_extra:
        env.update(env_extra)
    return subprocess.run(["git", *args], cwd=str(cwd), check=True,
                          capture_output=True, text=True, env=env)


@pytest.fixture
def seeded(tmp_path):
    """Materialized seed at base_commit (v1), via a local bare repo."""
    src = tmp_path / "src"
    src.mkdir()
    _git("init", "-q", "-b", "main", cwd=src)
    (src / "version.txt").write_text("v1\n")
    _git("add", ".", cwd=src)
    _git("commit", "-q", "-m", "v1", cwd=src)
    base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(src),
                          capture_output=True, text=True).stdout.strip()
    bare = tmp_path / "repo.git"
    subprocess.run(["git", "clone", "-q", "--bare", str(src), str(bare)],
                   check=True, capture_output=True, text=True)
    inst = load_instance({
        "instance_id": "owner__repo-1", "repo": "owner/repo",
        "base_commit": base, "problem_statement": "Fix it.",
        "FAIL_TO_PASS": ["t1"], "PASS_TO_PASS": ["t0"]})
    seed = materialize_seed(inst, tmp_path / "seeds", url=str(bare))
    return inst, seed


def _fake_hermes_fix(argv, *, cwd, timeout_s):
    """Pretend Hermes fixed the issue: v1 -> v2 in version.txt."""
    assert argv[:3] == ["hermes", "-p", "coder"]
    assert argv[3] == "-z"
    open(f"{cwd}/version.txt", "w").write("v2\n")
    return subprocess.CompletedProcess(argv, 0, stdout="done", stderr="")


def _fake_hermes_fail(argv, *, cwd, timeout_s):
    return subprocess.CompletedProcess(argv, 1, stdout="", stderr="boom")


def test_factory_usage_dir_per_attempt(monkeypatch, tmp_path):
    import exp_req_16_tuning_run as tr

    seen = []

    class FakeProc:
        returncode, stdout, stderr = 1, "", ""

    def fake_run(*a, **k):
        seen.append(a[0])
        return FakeProc()

    monkeypatch.setattr(tr.subprocess, "run", fake_run)
    run = tr.live_runner_factory("cmd", usage_dir=tmp_path)
    assert run({"instance_id": "a/b"}) == ("task-failure", False)
    assert run({"instance_id": "a/b"}) == ("task-failure", False)
    assert seen[0][-3:] == ["--usage-file", str(tmp_path / "a_b.1.json"), "a/b"]
    assert seen[1][-3:] == ["--usage-file", str(tmp_path / "a_b.2.json"), "a/b"]


def test_run_hermes_usage_file_argv():
    captured = {}

    def fake_runner(argv, *, cwd, timeout_s):
        captured["argv"] = argv
        return type("P", (), {"returncode": 0, "stderr": ""})()

    run_hermes("prompt", cwd="/tmp", runner=fake_runner,
               usage_file="/tmp/u.json")
    assert captured["argv"] == [
        "hermes", "-p", "coder", "--usage-file", "/tmp/u.json", "-z", "prompt"]


def test_run_hermes_nonzero_is_infra(seeded):
    _, seed = seeded
    with pytest.raises(HermesRunError, match="exited 1"):
        run_hermes("Fix it.", cwd=str(seed), runner=_fake_hermes_fail)


def test_capture_patch_shows_agent_diff(seeded):
    _, seed = seeded
    (seed / "version.txt").write_text("v2\n")
    diff = capture_patch(seed)
    assert "-v1" in diff and "+v2" in diff


def test_apply_test_patch_real(seeded, tmp_path):
    _, seed = seeded
    # Build a test patch from a scratch clone: add a test file.
    scratch = tmp_path / "scratch"
    subprocess.run(["git", "clone", "-q", str(seed), str(scratch)],
                   check=True, capture_output=True, text=True)
    (scratch / "test_new.txt").write_text("test\n")
    _git("add", ".", cwd=scratch)
    _git("commit", "-q", "-m", "test", cwd=scratch)
    patch = subprocess.run(["git", "format-patch", "-1", "--stdout"],
                           cwd=str(scratch), capture_output=True,
                           text=True).stdout
    apply_test_patch(seed, patch)
    assert (seed / "test_new.txt").read_text() == "test\n"


def test_apply_test_patch_failure_is_infra(seeded):
    _, seed = seeded
    with pytest.raises(TestExecutionError, match="git apply"):
        apply_test_patch(seed, "not a patch\n")


def test_make_engine_end_to_end_with_fakes(seeded):
    inst, seed = seeded
    task = instance_to_task(inst, seed)
    seen = {}

    def fake_tests(seed_dir, instance):
        seen["seed_dir"] = seed_dir
        assert (seed / "version.txt").read_text() == "v2\n"  # agent ran first
        return {"t1": True, "t0": True}

    engine = make_engine(inst, hermes_runner=_fake_hermes_fix,
                         run_tests=fake_tests)
    outcomes = engine(task)
    assert outcomes == {"t1": True, "t0": True}
    assert evaluate(inst, outcomes).resolved


def test_make_engine_default_run_tests_fails_closed(seeded):
    inst, seed = seeded
    engine = make_engine(inst, hermes_runner=_fake_hermes_fix)
    with pytest.raises(TestExecutionError, match="run_tests is unwired"):
        engine(instance_to_task(inst, seed))


def test_make_engine_hermes_failure_propagates(seeded):
    inst, seed = seeded
    engine = make_engine(inst, hermes_runner=_fake_hermes_fail,
                         run_tests=lambda d, i: {"t1": True, "t0": True})
    with pytest.raises(HermesRunError):
        engine(instance_to_task(inst, seed))


def _inst_with_eval(eval_script):
    return load_instance({
        "instance_id": "owner__repo-1", "repo": "owner/repo",
        "base_commit": "abc", "problem_statement": "Fix it.",
        "FAIL_TO_PASS": ["tests/test_x.py::test_new"], "PASS_TO_PASS": ["tests/test_x.py::test_old"],
        "eval_script": eval_script})


def test_run_tests_from_eval_script_parses_pytest_verbose():
    from exp_req_16_hermes_driver import run_tests_from_eval_script

    out = (
        "tests/test_x.py::test_old PASSED [ 50%]\n"
        "tests/test_x.py::test_new FAILED [100%]\n"
        "=================== 1 failed, 1 passed in 0.42s ===================\n")
    proc = subprocess.CompletedProcess(["bash"], 1, stdout=out, stderr="")
    outcomes = run_tests_from_eval_script(
        "/tmp", _inst_with_eval("pytest -v"), runner=lambda *a, **k: proc)
    assert outcomes == {"tests/test_x.py::test_new": False,
                        "tests/test_x.py::test_old": True}


def test_run_tests_missing_eval_script_is_infra():
    from exp_req_16_hermes_driver import run_tests_from_eval_script
    with pytest.raises(TestExecutionError, match="no eval_script"):
        run_tests_from_eval_script("/tmp", _inst_with_eval(""))


def test_run_tests_absent_test_is_false_not_infra():
    from exp_req_16_hermes_driver import run_tests_from_eval_script
    proc = subprocess.CompletedProcess(["bash"], 0, stdout="", stderr="")
    outcomes = run_tests_from_eval_script(
        "/tmp", _inst_with_eval("pytest -v"), runner=lambda *a, **k: proc)
    assert outcomes == {"tests/test_x.py::test_new": False,
                        "tests/test_x.py::test_old": False}


def test_run_tests_timeout_is_infra():
    from exp_req_16_hermes_driver import run_tests_from_eval_script

    def boom(*a, **k):
        raise subprocess.TimeoutExpired(cmd="bash", timeout=1)

    with pytest.raises(TestExecutionError, match="timed out"):
        run_tests_from_eval_script("/tmp", _inst_with_eval("pytest -v"),
                                   runner=boom, timeout_s=1)


def _bare_inst(**kw):
    base = {"instance_id": "psf__requests-1", "repo": "psf/requests",
            "base_commit": "abc", "problem_statement": "Fix it.",
            "FAIL_TO_PASS": ["tests/test_a.py::test_new"],
            "PASS_TO_PASS": ["tests/test_a.py::test_old"]}
    base.update(kw)
    return load_instance(base)


def test_pytest_direct_parses_and_passes_node_ids():
    from exp_req_16_hermes_driver import run_tests_pytest_direct
    seen = {}

    def fake_runner(argv, *, cwd, timeout_s):
        seen["argv"] = argv
        out = ("tests/test_a.py::test_old PASSED [ 50%]\n"
               "tests/test_a.py::test_new PASSED [100%]\n")
        return subprocess.CompletedProcess(argv, 0, stdout=out, stderr="")

    outcomes = run_tests_pytest_direct("/tmp", _bare_inst(), runner=fake_runner)
    assert outcomes == {"tests/test_a.py::test_new": True,
                        "tests/test_a.py::test_old": True}
    assert seen["argv"][1:3] == ["-m", "pytest"]
    # per-file invocation, not node-id selection
    assert seen["argv"][-1] == "tests/test_a.py"


def test_pytest_direct_resolves_space_truncated_ids_by_prefix():
    from exp_req_16_hermes_driver import run_tests_pytest_direct

    def fake_runner(argv, *, cwd, timeout_s):
        out = ("testing/t.py::test_basic[not true-False] PASSED [ 50%]\n"
               "testing/t.py::test_basic[not false-True] PASSED [100%]\n")
        return subprocess.CompletedProcess(argv, 0, stdout=out, stderr="")

    inst = _bare_inst(FAIL_TO_PASS=["testing/t.py::test_basic[not"],
                      PASS_TO_PASS=[])
    outcomes = run_tests_pytest_direct("/tmp", inst, runner=fake_runner)
    assert outcomes == {"testing/t.py::test_basic[not": True}


def test_pytest_direct_bare_names_resolved_by_suffix():
    # sympy-19040 records bare test names (no file path, no ::).
    from exp_req_16_hermes_driver import run_tests_pytest_direct

    seen = {}

    def fake_runner(argv, *, cwd, timeout_s):
        seen["argv"] = argv
        out = ("sympy/polys/tests/test_polytools.py::test_Poly_mixed_operations "
               "PASSED [ 50%]\n"
               "sympy/core/tests/test_arit.py::test_Poly_from_dict "
               "FAILED [100%]\n")
        return subprocess.CompletedProcess(argv, 0, stdout=out, stderr="")

    inst = _bare_inst(FAIL_TO_PASS=["test_Poly_from_dict"],
                      PASS_TO_PASS=["test_Poly_mixed_operations"])
    outcomes = run_tests_pytest_direct("/tmp", inst, runner=fake_runner)
    assert outcomes == {"test_Poly_from_dict": False,
                        "test_Poly_mixed_operations": True}
    assert seen["argv"][1:3] == ["-m", "pytest"]
    assert "-k" in seen["argv"]
    assert "test_Poly_mixed_operations" in seen["argv"][-1]


def test_pytest_direct_empty_required_set_is_infra():
    from exp_req_16_hermes_driver import run_tests_pytest_direct
    with pytest.raises(TestExecutionError, match="no FAIL_TO_PASS"):
        run_tests_pytest_direct("/tmp", _bare_inst(FAIL_TO_PASS=[], PASS_TO_PASS=[]))


def test_run_tests_default_prefers_eval_script():
    from exp_req_16_hermes_driver import run_tests_default
    calls = []

    def fake_eval(d, i, **k):
        calls.append("eval")
        return {"x": True}

    import exp_req_16_hermes_driver as hd
    orig = hd.run_tests_from_eval_script
    hd.run_tests_from_eval_script = fake_eval
    try:
        assert run_tests_default("/tmp", _bare_inst(eval_script="pytest -v")) == {"x": True}
        assert calls == ["eval"]
    finally:
        hd.run_tests_from_eval_script = orig
