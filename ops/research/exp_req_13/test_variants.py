"""Tests for exp_req_13.variants (fake harness; real local git clones)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from exp_req_13.variants import CONDITIONS, prepare_workspace, run_grid  # noqa: E402


def _git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    (root / "ops/research/exp_req_13").mkdir(parents=True)
    (root / "ops/research/exp_req_13/judge.py").write_text("X = 1\n", encoding="utf-8")
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.email", "t@example.com")
    _git(root, "config", "user.name", "Test")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "init")
    return root


def _trace(workspace: Path) -> str:
    path = workspace / "fake.trace.jsonl"
    msgs = [
        {"sessionId": "s1", "message": {"content": [
            {"type": "tool_use", "id": "c1", "name": "search_files",
             "input": {"pattern": "judge"}}]}},
        {"sessionId": "s1", "message": {"content": [
            {"type": "tool_result", "tool_use_id": "c1", "content": "found"}]}},
    ]
    path.write_text("\n".join(json.dumps(m) for m in msgs) + "\n", encoding="utf-8")
    return str(path)


def test_prepare_workspace_mutations(repo, tmp_path):
    base = prepare_workspace("baseline", repo, tmp_path / "b")
    assert (base / "ops/research/exp_req_13/judge.py").exists()

    ren = prepare_workspace("renamed", repo, tmp_path / "r")
    assert not (ren / "ops/research/exp_req_13/judge.py").exists()
    assert (ren / "ops/research/exp_req_13/judge_renamed.py").exists()

    dirty = prepare_workspace("uncommitted", repo, tmp_path / "u")
    assert "uncommitted local edit" in (dirty / "ops/research/exp_req_13/judge.py").read_text()

    stale = prepare_workspace("stale-index+generated", repo, tmp_path / "s")
    assert (stale / "ops/research/exp_req_13/.stale_index.json").exists()
    assert (stale / "ops/research/exp_req_13/generated_module.py").exists()

    with pytest.raises(ValueError, match="unknown condition"):
        prepare_workspace("bogus", repo, tmp_path / "x")


def test_run_grid_stamps_all_conditions(repo, tmp_path):
    seen = {}

    def fake(prompt, workspace):
        seen.setdefault(prompt, set()).add(workspace.name)
        return _trace(workspace)

    records = run_grid(
        [("t1", "prompt one"), ("t2", "prompt two")],
        repo_root=repo, run_dir=tmp_path / "runs", run_harness=fake)
    assert len(records) == 8  # 2 tasks x 4 conditions
    assert {r["condition"] for r in records} == set(CONDITIONS)
    assert seen == {"prompt one": set(CONDITIONS), "prompt two": set(CONDITIONS)}
    assert all(r["tool"] == "search_files" and r["success"] for r in records)
    # workspaces cleaned up after each condition
    assert not (tmp_path / "runs/baseline").exists()


def test_prepare_workspace_plants_index(repo, tmp_path):
    from exp_req_13.variants import _outcomes_from_records
    ws = prepare_workspace("baseline", repo, tmp_path / "base")
    assert (ws / "INDEX.md").is_file()
    assert "lifecycle.py" in (ws / "INDEX.md").read_text()
    ws_stale = prepare_workspace("stale-index+generated", repo, tmp_path / "stale")
    assert "stale snapshot" in (ws_stale / "INDEX.md").read_text()
    recs = [
        {"session_id": "s1", "tool": "read_file", "success": True},
        {"session_id": "s1", "tool": "write_file", "success": True},
        {"session_id": "s2", "tool": "terminal", "success": True},
    ]
    assert _outcomes_from_records(recs) == {"s1": (True, True), "s2": (False, False)}


def test_burn_variants_empty_transcript_is_miss_and_resume_skips(repo, tmp_path):
    """Zero-tool-call session (empty transcript) is a recorded miss,
    not a crash; a re-run reuses completed transcripts."""
    from exp_req_13.variants import burn_variants

    counter = tmp_path / "calls.txt"
    script = tmp_path / "fake_harness.py"
    script.write_text(
        "import json, sys\n"
        "from pathlib import Path\n"
        f"counter = Path({str(counter)!r})\n"
        "counter.write_text((counter.read_text() if counter.exists() else '') + 'x\\n')\n"
        "task_file, out = sys.argv[1], sys.argv[2]\n"
        "prompt = Path(task_file).read_text()\n"
        "if 'without knowing' in prompt:\n"
        "    Path(out).write_text('')  # agent answered from memory: no tool calls\n"
        "else:\n"
        "    Path(out).write_text(json.dumps({'tool': 'read_file', 'arguments': {'path': 'x.py'}, 'duration_ms': 10.0, 'success': True, 'session_id': 's1'}) + '\\n')\n",
        encoding="utf-8")
    out_dir = tmp_path / "grid"
    result = burn_variants(repo_root=repo, out_dir=out_dir,
                           harness_cmd=[sys.executable, str(script)],
                           require_preflight=False)
    assert (out_dir / "judge_report.json").is_file()
    # Round-4 guard audit: fake reads x.py only, never INDEX.md ->
    # every captured cell is a guard failure, recorded not discarded.
    guard = json.loads((out_dir / "guard_report.json").read_text())
    assert len(guard["cells"]) == 40 - 7
    assert guard["guard_failures"] == 40 - 7
    assert all(c["verdict"] == "no_index_read" for c in guard["cells"])
    assert result["guard_failures"] == 40 - 7
    # 2 tasks x 4 conditions x 5 arms (exact/exact-unknown/semantic/
    # fused/patch) = 40 cells; prompts containing "without knowing"
    # miss (agent answers from memory): semantic-lookup exact-unknown
    # in all 4 conditions + semantic-lookup semantic in the 3
    # non-stale conditions (the stale condition uses the index-directed
    # prompt) = 7 misses.
    assert result["events"] == 40 - 7
    # Patch arm ran: one transcript per task x condition.
    for task_id in ("find-lifecycle-contract", "semantic-lookup"):
        for condition in CONDITIONS:
            assert (out_dir / f"{task_id}.{condition}.patch.transcript.jsonl").is_file()
    calls_after_first = len(counter.read_text().splitlines())
    result2 = burn_variants(repo_root=repo, out_dir=out_dir,
                            harness_cmd=[sys.executable, str(script)],
                            require_preflight=False)
    assert result2["events"] == result["events"]
    # resume: only the 7 empty cells re-run (they stay empty -> miss)
    assert len(counter.read_text().splitlines()) == calls_after_first + 7


def test_outcomes_target_read_localizes():
    from exp_req_13.variants import TARGETS, _outcomes_from_records

    target = TARGETS["find-lifecycle-contract"]
    recs = [{"session_id": "s1", "tool": "read_file",
             "arguments": {"path": f"/clone/{target}"}, "success": True}]
    assert _outcomes_from_records(recs, target) == {"s1": (True, False)}


def test_outcomes_other_read_does_not_localize():
    from exp_req_13.variants import TARGETS, _outcomes_from_records

    target = TARGETS["find-lifecycle-contract"]
    recs = [{"session_id": "s1", "tool": "read_file",
             "arguments": {"path": "backend/src/agora/other.py"}, "success": True},
            {"session_id": "s1", "tool": "search_files",
             "arguments": {"pattern": "LifecycleState"}, "success": True}]
    assert _outcomes_from_records(recs, target) == {"s1": (False, False)}


def test_outcomes_failed_target_read_does_not_localize():
    from exp_req_13.variants import TARGETS, _outcomes_from_records

    target = TARGETS["semantic-lookup"]
    recs = [{"session_id": "s1", "tool": "read_file",
             "arguments": {"path": target}, "success": False}]
    assert _outcomes_from_records(recs, target) == {"s1": (False, False)}


def test_mark_stale_flags_reads_of_absent_paths(tmp_path):
    from exp_req_13.variants import mark_stale

    target = tmp_path / "backend" / "src" / "agora"
    target.mkdir(parents=True)
    (target / "lifecycle.py").write_text("x")
    recs = [
        {"tool": "read_file", "arguments": {"path": "backend/src/agora/lifecycle.py"}, "success": True},
        {"tool": "read_file", "arguments": {"path": "ops/research/exp_req_13/judge.py"}, "success": True},
        {"tool": "read_file", "arguments": {"path": "ops/research/exp_req_13/judge.py"}, "success": False},
        {"tool": "terminal", "arguments": {"command": "git log"}, "success": True},
    ]
    mark_stale(recs, tmp_path)
    assert recs[0]["stale"] is False
    assert recs[1]["stale"] is True
    assert "stale" not in recs[2]
    assert "stale" not in recs[3]


def test_patch_prompts_cover_every_task_and_name_target():
    from exp_req_13.variants import PATCH_PROMPTS, TARGETS

    assert set(PATCH_PROMPTS) == set(TARGETS)
    for task_id, prompt in PATCH_PROMPTS.items():
        assert TARGETS[task_id].rsplit("/", 1)[-1] in prompt
        assert "patch" in prompt.lower()
