import json
import subprocess

import pytest
from exp_req_16_live_runner import load_tuning_ids, main, run_instance

RECORD = {"instance_id": "owner__repo-1", "repo": "owner/repo",
          "base_commit": "abc123", "problem_statement": "Fix it.",
          "FAIL_TO_PASS": ["t_pass"], "PASS_TO_PASS": ["t_keep"]}
IDENTITY = {"instance_id": "owner__repo-1", "repo": "owner/repo",
            "base_commit": "abc123", "version": "2022.09"}


@pytest.fixture
def manifest(tmp_path):
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps({"tuning": [IDENTITY]}))
    return path


@pytest.fixture
def dataset(tmp_path):
    path = tmp_path / "dataset.jsonl"
    path.write_text(json.dumps(RECORD) + "\n")
    return path


def test_run_instance_clears_stale_seed_before_prepare(manifest, dataset, tmp_path):
    """A retry must not trip materialize_seed's FileExistsError: any
    pre-existing seed dir is removed before prepare_task runs."""
    import exp_req_16_live_runner as lr
    stale = tmp_path / "seeds" / "owner__repo-1"
    stale.mkdir(parents=True)
    (stale / "edited.py").write_text("stale attempt-1 edit")
    seen = {}

    def fake_prepare(instance, seed_root, url=None):
        seen["stale_present_at_prepare"] = (stale / "edited.py").exists()
        return {"task_id": instance.instance_id}

    orig = lr.prepare_task
    lr.prepare_task = fake_prepare
    try:
        result = run_instance("owner__repo-1", engine=lambda task: {"t_pass": True, "t_keep": True},
                              manifest_path=manifest, dataset_path=dataset,
                              seed_root=tmp_path / "seeds")
    finally:
        lr.prepare_task = orig
    assert seen["stale_present_at_prepare"] is False
    assert result == ("valid", True)


def test_unknown_instance_is_infra(manifest, dataset):
    assert run_instance("nope", manifest_path=manifest,
                        dataset_path=dataset) == ("infra", False)


def test_missing_dataset_is_infra(manifest, tmp_path):
    assert run_instance("owner__repo-1", manifest_path=manifest,
                        dataset_path=tmp_path / "absent.jsonl") == ("infra", False)


def test_default_engine_fails_closed(manifest, dataset):
    # Real prepare_task would try to git-clone; stub it out, then the
    # unwired default engine must surface as infra, never a pass.
    import exp_req_16_live_runner as lr
    orig = lr.prepare_task
    lr.prepare_task = lambda instance, seed_root, url=None: {"task_id": instance.instance_id}
    try:
        assert run_instance("owner__repo-1", manifest_path=manifest,
                            dataset_path=dataset) == ("infra", False)
    finally:
        lr.prepare_task = orig


def test_fixture_engine_pass_and_fail(manifest, dataset, monkeypatch):
    monkeypatch.setattr(
        "exp_req_16_live_runner.prepare_task",
        lambda instance, seed_root, url=None: {"task_id": instance.instance_id})
    good = run_instance("owner__repo-1",
                        engine=lambda t: {"t_pass": True, "t_keep": True},
                        manifest_path=manifest, dataset_path=dataset)
    assert good == ("valid", True)
    bad = run_instance("owner__repo-1",
                       engine=lambda t: {"t_pass": False, "t_keep": True},
                       manifest_path=manifest, dataset_path=dataset)
    assert bad == ("valid", False)
    missing = run_instance("owner__repo-1",
                           engine=lambda t: {"t_keep": True},
                           manifest_path=manifest, dataset_path=dataset)
    assert missing == ("valid", False)  # no FAIL_TO_PASS outcome = failure


def test_engine_exception_is_infra(manifest, dataset, monkeypatch):
    monkeypatch.setattr(
        "exp_req_16_live_runner.prepare_task",
        lambda instance, seed_root, url=None: {"task_id": instance.instance_id})
    def boom(task):
        raise RuntimeError("container died")
    assert run_instance("owner__repo-1", engine=boom, manifest_path=manifest,
                        dataset_path=dataset) == ("infra", False)


def test_main_usage_and_unknown():
    assert main([]) == 2
    assert main(["a", "b"]) == 2
    assert main(["definitely-not-an-instance"]) == 2  # infra, not a task fail


def test_load_tuning_ids_real_manifest():
    ids = load_tuning_ids()
    assert len(ids) == 30
    assert "pydata__xarray-7233" in ids


def test_main_exit_codes_distinguish_infra(monkeypatch):
    import exp_req_16_live_runner as lr
    monkeypatch.setattr(lr, "run_instance", lambda iid, live=False, **kw: ("infra", False))
    assert main(["--live", "owner__repo-1"]) == 2
    monkeypatch.setattr(lr, "run_instance", lambda iid, live=False, **kw: ("valid", False))
    assert main(["owner__repo-1"]) == 1
    monkeypatch.setattr(lr, "run_instance", lambda iid, live=False, **kw: ("valid", True))
    assert main(["owner__repo-1"]) == 0
    assert main([]) == 2


def test_live_plumbing_uses_hermes_driver(manifest, dataset, monkeypatch):
    import exp_req_16_hermes_driver as hd
    monkeypatch.setattr(
        "exp_req_16_live_runner.prepare_task",
        lambda instance, seed_root, url=None: {
            "task_id": instance.instance_id, "source_path": "/tmp/seed",
            "prompt": "Fix it."})
    monkeypatch.setattr(hd, "run_tests_default",
                        lambda d, i, **kw: {"t_pass": True, "t_keep": True})
    import exp_req_16_env as env
    monkeypatch.setattr(env, "setup_env", lambda seed_dir, **kw: seed_dir / ".venv" / "bin" / "python")
    monkeypatch.setattr(env, "validate_env", lambda seed_dir, inst: {"valid": True})
    seen = {}

    def fake_hermes(argv, *, cwd, timeout_s):
        seen["argv"] = argv
        seen["cwd"] = cwd
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

    bucket, passed = run_instance(
        "owner__repo-1", live=True, hermes_runner=fake_hermes,
        manifest_path=manifest, dataset_path=dataset)
    assert (bucket, passed) == ("valid", True)
    assert seen["argv"][:3] == ["hermes", "-p", "coder"]
    assert seen["cwd"] == "/tmp/seed"
