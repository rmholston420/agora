import subprocess

import pytest

from exp_req_16_instance_adapter import load_instance
from exp_req_16_seed import default_url, materialize_seed, prepare_task


def _git(*args, cwd):
    subprocess.run(["git", *args], cwd=str(cwd), check=True,
                   capture_output=True, text=True,
                   env={"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
                        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
                        "PATH": "/usr/bin:/bin"})


@pytest.fixture
def local_repo(tmp_path):
    """A two-commit repo; returns (bare_path, base_commit, later_commit)."""
    src = tmp_path / "src"
    src.mkdir()
    _git("init", "-q", "-b", "main", cwd=src)
    (src / "version.txt").write_text("v1\n")
    _git("add", ".", cwd=src)
    _git("commit", "-q", "-m", "v1", cwd=src)
    base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(src),
                          capture_output=True, text=True).stdout.strip()
    (src / "version.txt").write_text("v2\n")
    _git("add", ".", cwd=src)
    _git("commit", "-q", "-m", "v2", cwd=src)
    later = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(src),
                           capture_output=True, text=True).stdout.strip()
    bare = tmp_path / "repo.git"
    subprocess.run(["git", "clone", "-q", "--bare", str(src), str(bare)],
                   check=True, capture_output=True, text=True)
    return bare, base, later


def _instance(base):
    return load_instance({
        "instance_id": "owner__repo-1", "repo": "owner/repo",
        "base_commit": base, "problem_statement": "Fix it.",
        "FAIL_TO_PASS": ["t1"], "PASS_TO_PASS": []})


def test_default_url():
    assert default_url("owner/repo") == "https://github.com/owner/repo.git"
    assert default_url("https://example.com/x.git") == "https://example.com/x.git"
    assert default_url("/local/path") == "/local/path"


def test_materialize_seed_lands_on_base_commit(tmp_path, local_repo):
    bare, base, _ = local_repo
    seed = materialize_seed(_instance(base), tmp_path / "seeds", url=str(bare))
    assert (seed / "version.txt").read_text() == "v1\n"  # base, not later
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(seed),
                          capture_output=True, text=True).stdout.strip()
    assert head == base


def test_materialize_seed_refuses_existing_dir(tmp_path, local_repo):
    bare, base, _ = local_repo
    materialize_seed(_instance(base), tmp_path / "seeds", url=str(bare))
    with pytest.raises(FileExistsError, match="already exists"):
        materialize_seed(_instance(base), tmp_path / "seeds", url=str(bare))


def test_bad_base_commit_removes_half_seed(tmp_path, local_repo):
    bare, _, _ = local_repo
    with pytest.raises(RuntimeError):
        materialize_seed(_instance("0" * 40), tmp_path / "seeds", url=str(bare))
    assert not (tmp_path / "seeds" / "owner__repo-1").exists()


def test_prepare_task_returns_engine_contract(tmp_path, local_repo):
    bare, base, _ = local_repo
    task = prepare_task(_instance(base), tmp_path / "seeds", url=str(bare))
    assert task["task_id"] == "owner__repo-1"
    assert task["source_path"] == str(tmp_path / "seeds" / "owner__repo-1")
    assert "Fix it." in task["prompt"]
