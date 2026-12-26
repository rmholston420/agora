"""EXP REQ 16 env installer/validator tests — fakes only."""
import subprocess

import pytest

from exp_req_16_env import EnvError, setup_env, validate_env, venv_python
from exp_req_16_instance_adapter import load_instance


def _inst():
    return load_instance({
        "instance_id": "owner__repo-1", "repo": "owner/repo",
        "base_commit": "abc", "problem_statement": "Fix it.",
        "FAIL_TO_PASS": ["tests/test_a.py::test_new"],
        "PASS_TO_PASS": ["tests/test_b.py::test_old"]})


def _ok(stdout=""):
    return subprocess.CompletedProcess([], 0, stdout=stdout, stderr="")


def test_setup_env_sequence(tmp_path):
    (tmp_path / "pyproject.toml").write_text("[project]\nname='x'\n")
    calls = []

    def fake(argv, *, cwd, timeout_s):
        calls.append(argv)
        return _ok()

    vp = setup_env(tmp_path, runner=fake)
    assert vp == venv_python(tmp_path)
    assert calls[0] == ["python3.12", "-m", "venv", str(tmp_path / ".venv")]
    assert calls[1][1:] == ["-m", "pip", "install", "--upgrade", "pip"]
    assert calls[2][1:] == ["-m", "pip", "install", "-e", "."]
    assert calls[3][1:] == ["-m", "pip", "install", "pytest>=7,<9"]
    assert all(c[0] == str(tmp_path / ".venv" / "bin" / "python")
               for c in calls[1:])


def test_setup_env_rejects_non_seed(tmp_path):
    def fake(argv, *, cwd, timeout_s):
        raise AssertionError("must not run")
    with pytest.raises(EnvError, match="no setup.py"):
        setup_env(tmp_path, runner=fake)


def test_setup_env_nonzero_is_infra(tmp_path):
    (tmp_path / "setup.py").write_text("")
    def fake(argv, *, cwd, timeout_s):
        return subprocess.CompletedProcess(argv, 1, stdout="", stderr="boom")
    with pytest.raises(EnvError, match="venv creation exited 1"):
        setup_env(tmp_path, runner=fake)


def test_setup_env_build_deps_uses_no_build_isolation(tmp_path):
    (tmp_path / "pyproject.toml").write_text("[project]\nname='x'\n")
    calls = []

    def fake(argv, *, cwd, timeout_s, env=None):
        calls.append((argv, env))
        return _ok()

    setup_env(tmp_path, build_deps=("setuptools==69.5.1", "wheel"),
              build_env={"CFLAGS": "-std=gnu99"}, runner=fake)
    assert calls[2][0][1:] == ["-m", "pip", "install", "setuptools==69.5.1", "wheel"]
    assert calls[3][0][1:] == ["-m", "pip", "install", "--no-build-isolation", "-e", "."]
    assert calls[3][1] == {"CFLAGS": "-std=gnu99"}  # env forwarded to build only
    assert all(env is None for _, env in calls[:3])


def test_setup_env_build_env_forwarded_without_build_deps(tmp_path):
    (tmp_path / "setup.py").write_text("")
    calls = []

    def fake(argv, *, cwd, timeout_s, env=None):
        calls.append((argv, env))
        return _ok()

    setup_env(tmp_path, build_env={"CFLAGS": "-std=gnu99"}, runner=fake)
    assert calls[2][0][1:] == ["-m", "pip", "install", "-e", "."]
    assert calls[2][1] == {"CFLAGS": "-std=gnu99"}


def test_setup_env_refresh_ca_bundle_replaces_stale_bundle(tmp_path):
    from pathlib import Path
    host = Path("/etc/ssl/certs/ca-certificates.crt")
    if not host.exists():
        pytest.skip("host CA bundle absent")
    (tmp_path / "setup.py").write_text("")
    target = tmp_path / "requests" / "cacert.pem"
    target.parent.mkdir()
    target.write_text("stale")

    def fake(argv, *, cwd, timeout_s, env=None):
        return _ok()

    setup_env(tmp_path, refresh_ca_bundle=True, runner=fake)
    assert target.read_bytes() == host.read_bytes()


def test_setup_env_refresh_ca_bundle_noop_without_target(tmp_path):
    (tmp_path / "setup.py").write_text("")

    def fake(argv, *, cwd, timeout_s, env=None):
        return _ok()

    assert setup_env(tmp_path, refresh_ca_bundle=True, runner=fake) == venv_python(tmp_path)


def _pytest_stdout(f2p, p2p):
    lines = [f"{t} FAILED" for t in f2p] + [f"{t} PASSED" for t in p2p]
    return "\n".join(lines) + "\n"


def test_validate_env_oracle_invariant(tmp_path):
    vp = venv_python(tmp_path)
    vp.parent.mkdir(parents=True)
    vp.write_text("x")  # presence check only
    seen = {}
    def fake(argv, *, cwd, timeout_s):
        seen["argv"] = argv
        return _ok(_pytest_stdout(["tests/test_a.py::test_new"],
                                  ["tests/test_b.py::test_old"]))
    report = validate_env(tmp_path, _inst(), runner=fake)
    assert report["valid"] is True
    assert report["fail_to_pass_failed"] == 1
    assert report["pass_to_pass_passing"] == 1
    assert seen["argv"][0] == str(vp)  # venv python, not sys.executable


def test_validate_env_single_p2p_miss_retries_once(tmp_path):
    # One P2P miss that passes on re-run (live-network flake) → valid,
    # and exactly one extra P2P call is made.
    vp = venv_python(tmp_path)
    vp.parent.mkdir(parents=True)
    vp.write_text("x")
    calls = []
    def fake(argv, *, cwd, timeout_s):
        calls.append(argv)
        if len(calls) == 1:  # first P2P run: one miss
            return _ok("tests/test_b.py::test_old FAILED\n")
        if len(calls) == 2:  # P2P retry: passes
            return _ok("tests/test_b.py::test_old PASSED\n")
        return _ok("tests/test_a.py::test_new FAILED\n")  # F2P run
    report = validate_env(tmp_path, _inst(), runner=fake)
    assert report["valid"] is True
    assert len(calls) == 3


def test_validate_env_two_p2p_misses_never_retried(tmp_path):
    vp = venv_python(tmp_path)
    vp.parent.mkdir(parents=True)
    vp.write_text("x")
    from dataclasses import replace
    inst = replace(_inst(), pass_to_pass=[
        "tests/test_b.py::test_old", "tests/test_b.py::test_other"])
    calls = []
    def fake(argv, *, cwd, timeout_s):
        calls.append(argv)
        if len(calls) == 1:
            return _ok("tests/test_b.py::test_old FAILED\n"
                       "tests/test_b.py::test_other FAILED\n")
        return _ok("tests/test_a.py::test_new FAILED\n")
    report = validate_env(tmp_path, inst, runner=fake)
    assert report["valid"] is False
    assert len(calls) == 2  # P2P + F2P only, no retry


def test_validate_env_flags_unexpected(tmp_path):
    vp = venv_python(tmp_path)
    vp.parent.mkdir(parents=True)
    vp.write_text("x")
    def fake(argv, *, cwd, timeout_s):
        # F2P unexpectedly PASSED at base_commit (bad env / wrong base).
        return _ok("tests/test_a.py::test_new PASSED\n"
                   "tests/test_b.py::test_old PASSED\n")
    report = validate_env(tmp_path, _inst(), runner=fake)
    assert report["valid"] is False
    assert report["fail_to_pass_unexpectedly_passing"] == ["tests/test_a.py::test_new"]


def test_validate_env_extension_style_f2p_passing_at_base_is_ok(tmp_path):
    # Test patch only EXTENDS an existing test's expectations, so
    # the old version legitimately passes at base_commit (sphinx-8593).
    from dataclasses import replace
    inst = replace(_inst(), test_patch=(
        "diff --git a/tests/test_a.py b/tests/test_a.py\n"
        "@@ -1 +1 @@\n-old\n+new\n"))
    vp = venv_python(tmp_path)
    vp.parent.mkdir(parents=True)
    vp.write_text("x")
    def fake(argv, *, cwd, timeout_s):
        return _ok("tests/test_a.py::test_new PASSED\n"
                   "tests/test_b.py::test_old PASSED\n")
    report = validate_env(tmp_path, inst, runner=fake)
    assert report["valid"] is True
    assert report["fail_to_pass_unexpectedly_passing"] == []


def test_validate_env_p2p_added_by_test_patch_absent_at_base_is_ok(tmp_path):
    # P2P test is entirely NEW (added by the test patch), so it is
    # absent at base_commit and judged only after the patch lands
    # (pylint-8898's test_csv_regex_comma_in_quantifier).
    from dataclasses import replace
    inst = replace(_inst(), test_patch=(
        "diff --git a/tests/test_b.py b/tests/test_b.py\n"
        "@@ -1 +1 @@\n-old\n+new\n"))
    vp = venv_python(tmp_path)
    vp.parent.mkdir(parents=True)
    vp.write_text("x")
    def fake(argv, *, cwd, timeout_s):
        # test_b never collected at base; test_a fails as required.
        return _ok("tests/test_a.py::test_new FAILED\n")
    report = validate_env(tmp_path, inst, runner=fake)
    assert report["valid"] is True
    assert report["pass_to_pass_failing"] == []
    assert report["pass_to_pass_added_by_test_patch"] == ["tests/test_b.py::test_old"]


def test_validate_env_p2p_absent_with_untouched_file_is_bad(tmp_path):
    vp = venv_python(tmp_path)
    vp.parent.mkdir(parents=True)
    vp.write_text("x")
    def fake(argv, *, cwd, timeout_s):
        # test_b absent but the test patch does not touch it:
        # a real env/collection failure, not a patch-added test.
        return _ok("tests/test_a.py::test_new FAILED\n")
    report = validate_env(tmp_path, _inst(), runner=fake)
    assert report["valid"] is False
    assert report["pass_to_pass_failing"] == ["tests/test_b.py::test_old"]


def test_validate_env_missing_venv_is_infra(tmp_path):
    def fake(argv, *, cwd, timeout_s):
        raise AssertionError("must not run")
    with pytest.raises(EnvError, match="no venv interpreter"):
        validate_env(tmp_path, _inst(), runner=fake)
