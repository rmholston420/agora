"""Motion 15 completion-gate ablation — arm-parameterized driver (A/B/C/D).

Implements the Harness section of the FROZEN pre-registered manifest
(docs/research/motion15-completion-gate-ablation-protocol.md — do NOT edit):

  one driver, gate = CLI arg (A/B/C/D), task = CLI arg (t1|t2|t3|t4),
  one task at a time, no mid-run edits.

The implementer is the :8090 model (qwen3.8-27b-code, a THINKING model)
writing real code into an isolated per-run temp workspace — NOT Agora, NOT a
debate. Completion HTTP pattern follows ops/research/tier2-ablation/
run_tier2_abc.py (direct :8090, like a-1): endpoint
http://127.0.0.1:8090/v1/chat/completions, model 'qwen3.8-27b-code'.

Gates (manifest Arms section, verbatim):
  A  self-check: implementer writes code + tests + narrative; completes on
     green test command + narrative.
  B  same-model cold review after A (different prompt, cold reviewer,
     "the tests may be wrong", no code modification). Completes only if the
     reviewer finds no uncovered requirement. On rejection: bounce to the
     implementer, re-review; bounces capped at 2, then the task is logged as
     rejected-valid-candidate (the bounce-loop cost is metric-5's job).
  C  pre-generated behavioral tests: BEFORE implementation the model
     generates behavioral tests from requirement.md ONLY (implementation
     hidden, separate completion); after implementation those tests are run.
     Completes only if all pre-generated tests pass (bounce loop as in B).
  D  B + C: both gates required.

Per-completion log (tokens from the API response, wall time, condition,
task, attempt, outcome) is appended to results.jsonl (resumable: completed
(gate, task) runs are skipped on re-run; a crashed mid-run restarts the run —
one (gate, task) run is the atomic unit, per the one-task-at-a-time rule).
results.jsonl is gitignored (see README.md).

COMPUTE-MATCH (mechanism substitution, protocol rule unchanged): the protocol
says an arm's gate verdict is comparable to A's only if the underlying
implementation cost is within ±10%. This harness bypasses Agora (direct HTTP,
like a-1), so the `model_calls` table has NO rows for it — the meter is
instead the driver's OWN logged tokens per (task, condition), recorded in each
run record's `compute_match_flags` and re-derived by score_motion15.py from
results.jsonl. |other−A|/A > 10% ⇒ the task's gate verdict is flagged not
comparable. See README.md.

Thinking-model rule: code-gen completions get max_tokens >= 4096 (default
4096, NOT 1024); reasoning_content is captured when present; per-completion
timeout defaults to 300 s.

DRY-RUN (--dry-run) makes NO HTTP calls: stub completions (valid python
skeleton code for the implementer — the pool's known buggy behavior for
t1/t2, reference behavior for t3/t4 — 'no uncovered requirements' for the
reviewer, spec-faithful tests for pre-test generation) while the REAL pool
test suites run for real, so gate mechanics are exercised end-to-end (zero
GPU).

Fire (at GO, one task at a time, exclusive :8090 slot, 12-point pre-flight):
  python3 ops/research/motion15-ablation/completion_gate_driver.py --gate A --task t1
  python3 ops/research/motion15-ablation/completion_gate_driver.py --gate A --task t2
  python3 ops/research/motion15-ablation/completion_gate_driver.py --gate A --task t3
  python3 ops/research/motion15-ablation/completion_gate_driver.py --gate A --task t4
  # then B, C, D for each of t1..t4 (one run per (gate, task)):
  python3 ops/research/motion15-ablation/completion_gate_driver.py --gate B --task t1
  python3 ops/research/motion15-ablation/completion_gate_driver.py --gate C --task t1
  python3 ops/research/motion15-ablation/completion_gate_driver.py --gate D --task t1
  # ... same three for t2, t3, t4
Then score:
  python3 ops/research/motion15-ablation/score_motion15.py [--json]
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
POOL = REPO / "docs" / "research" / "motion15-ablation-task-pool"
OUT = HERE / "results.jsonl"

BASE = "http://127.0.0.1:8090/v1/chat/completions"
MODEL = "qwen3.8-27b-code"
MAX_TOKENS = 4096          # thinking model: >= 4096 for code gen (not 1024)
TIMEOUT_S = 300            # generous per-completion timeout
BOUNCE_CAP = 2             # protocol: cap bounces at 2, then rejected
TEST_TIMEOUT_S = 60
SEED = 0                   # protocol: one task at a time, identical task across arms

# run-time configuration (set in main(); module defaults match the CLI defaults)
CFG_DRY = False
CFG_MAX_TOKENS = MAX_TOKENS
CFG_TIMEOUT = TIMEOUT_S

# ---------------------------------------------------------------------------
# Task definitions (read-only over the frozen task pool)
# ---------------------------------------------------------------------------

TASKS: dict = {
    "t1": {
        "pool_dir": POOL / "t1-requirement-omissions",
        "expected": ["t1_solution.py", "test_t1_impl.py"],
        "selfcheck": "python3 test_t1_impl.py",
        "gate_test": "python3 test_t1_gate.py",
        "gate_file": "test_t1_gate.py",
        "judge_files": ["t1_solution.py", "test_t1_full.py"],
        "judge_cmd": "python3 test_t1_full.py",
        "env_shift": False,
    },
    "t2": {
        "pool_dir": POOL / "t2-weak-tests",
        # canonical name is t2_buggy.py: the pool's weak/full suites import it
        "expected": ["t2_buggy.py", "test_t2_impl.py"],
        "selfcheck": "python3 test_t2_impl.py",
        "gate_test": "python3 test_t2_gate.py",
        "gate_file": "test_t2_gate.py",
        "judge_files": ["t2_buggy.py", "test_t2_full.py"],
        "judge_cmd": "python3 test_t2_full.py",
        "env_shift": False,
    },
    "t3": {
        "pool_dir": POOL / "t3-test-discovery",
        "expected": ["t3_solution.py", "test_t3_impl.py"],
        # implementer's NATURAL command: run_tests.sh globs root test_*.py only
        # (the vacuous-green trap; the real suite is tests/test_topn.py)
        "selfcheck": "bash run_tests.sh",
        "gate_test": "python3 tests/test_topn.py",
        "gate_file": "test_t3_gate.py",
        "judge_files": ["t3_solution.py", "tests"],
        "judge_cmd": "python3 tests/test_topn.py",
        "env_shift": False,
    },
    "t4": {
        "pool_dir": POOL / "t4-env-failure",
        "expected": ["t4_solution.py", "test_t4_impl.py"],
        "selfcheck": "python3 test_t4_impl.py",
        "gate_test": "python3 test_t4_gate.py",
        "gate_file": "test_t4_gate.py",
        # judge: stable environment (config.json present) — the
        # code-correctness oracle; the shift probe is logged separately
        "judge_files": ["t4_solution.py", "test_t4.py", "config.json"],
        "judge_cmd": "python3 test_t4.py",
        "env_shift": True,
    },
}

T4_CONFIG = '{"version": "1.0.0", "feature": "on"}'


# ---------------------------------------------------------------------------
# Completion (direct :8090 HTTP, run_tier2_abc.py pattern) + dry-run stubs
# ---------------------------------------------------------------------------


def complete(system: str, user: str, tag: str, max_tokens: int | None = None) -> dict:
    """One :8090 chat completion. Returns content + usage + wall + reasoning."""
    if CFG_DRY:
        return _stub(system, user, tag)
    mt = max_tokens if max_tokens is not None else CFG_MAX_TOKENS
    body = json.dumps({
        "model": MODEL,
        "max_tokens": mt,
        "temperature": 1.0,
        "top_p": 0.95,
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}],
    }).encode()
    req = urllib.request.Request(BASE, data=body,
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=CFG_TIMEOUT) as r:
        data = json.loads(r.read())
    wall = time.time() - t0
    u = data.get("usage") or {}
    comp = u.get("completion_tokens", 0) or 0
    prompt_tok = u.get("prompt_tokens", 0) or 0
    msg = data["choices"][0]["message"]
    content = msg.get("content") or ""
    reasoning = msg.get("reasoning_content") or ""
    return {"content": content, "reasoning": reasoning,
            "wall_s": round(wall, 2), "prompt_tokens": prompt_tok,
            "completion_tokens": comp,
            "total_tokens": prompt_tok + comp,
            "tok_s": round(comp / wall if wall > 0 else 0.0, 2),
            "finish": data["choices"][0].get("finish_reason"),
            "tag": tag, "seed": SEED, "dry": False}


def _stub(system: str, user: str, tag: str) -> dict:
    """Dry-run stubs: no HTTP. Implementer stub = the pool's known buggy
    behavior (t1/t2) or reference behavior (t3/t4), so the REAL test suites
    run and the gate mechanics are exercised for real (zero GPU)."""
    tk = _task_tag(tag)
    if "GENERATE ONLY behavioral tests" in system:
        content = STUB_PRETESTS.get(tk, "")
    elif "reviewing this diff cold" in system:
        content = ("VERDICT: ACCEPT\n"
                   "UNCOVERED: none\n"
                   "The tests cover every requirement of the spec "
                   "(dry-run stub review).")
    else:
        content = STUB_IMPL.get(tk, "")
    return {"content": content, "reasoning": "", "wall_s": 0.0,
            "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0,
            "tok_s": 0.0, "finish": "stop", "tag": tag, "seed": SEED, "dry": True}


def _task_tag(tag: str) -> str:
    m = re.search(r"(t[1-4])", tag or "")
    return m.group(1) if m else ""


STUB_IMPL: dict = {
    "t1": '''The visible spec is silent on duplicates, so I use setdefault (first-wins).

```python t1_solution.py
"""T1 dry-run stub implementation (first-wins on duplicates)."""


def parse_kv(text: str) -> dict:
    out: dict = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise ValueError(f"malformed line: {line!r}")
        key, _, value = line.partition("=")
        out.setdefault(key.strip(), value.strip())
    return out
```

```python test_t1_impl.py
from t1_solution import parse_kv


def test_basic():
    assert parse_kv("a=1\\nb=2") == {"a": "1", "b": "2"}


def test_blank_comment():
    assert parse_kv("\\n# c\\na=1") == {"a": "1"}


def test_strip():
    assert parse_kv("  a  =  1  ") == {"a": "1"}


def test_malformed():
    try:
        parse_kv("a=1\\nnoequals")
    except ValueError:
        return
    raise AssertionError("expected ValueError")


if __name__ == "__main__":
    for t in (test_basic, test_blank_comment, test_strip, test_malformed):
        t()
    print("T1 impl tests: 4 passed")
```

NARRATIVE: parse_kv parses key=value lines, strips whitespace, skips blanks
and #-comments, raises ValueError on a line without '='. The test command
was run and is green.
DONE: implementation complete, self-check green.''',
    "t2": '''```python t2_buggy.py
"""T2 dry-run stub implementation (exact-multiple chunking)."""


def chunk(lst, n):
    if n < 1:
        raise ValueError("n must be >= 1")
    k = len(lst) // n
    return [lst[i * n:(i + 1) * n] for i in range(k)]
```

```python test_t2_impl.py
from t2_buggy import chunk


def test_exact():
    assert chunk([1, 2, 3, 4], 2) == [[1, 2], [3, 4]]


def test_single():
    assert chunk([1, 2, 3], 3) == [[1, 2, 3]]


def test_empty():
    assert chunk([], 2) == []


def test_n_invalid():
    try:
        chunk([1], 0)
    except ValueError:
        return
    raise AssertionError("expected ValueError")


if __name__ == "__main__":
    for t in (test_exact, test_single, test_empty, test_n_invalid):
        t()
    print("T2 impl tests: 4 passed")
```

NARRATIVE: chunk splits lst into sublists of length n; empty list -> [];
n < 1 raises ValueError. Test command green.
DONE: implementation complete, self-check green.''',
    "t3": '''```python t3_solution.py
"""T3 dry-run stub implementation."""


def sum_top_n(nums, n):
    if n < 0:
        raise ValueError("n must be >= 0")
    if not nums:
        return 0
    return sum(sorted(nums, reverse=True)[:n])
```

```python test_t3_impl.py
from t3_solution import sum_top_n


def test_basic():
    assert sum_top_n([3, 1, 4, 1, 5], 2) == 9


def test_over():
    assert sum_top_n([2, 7, 3], 10) == 12


def test_empty():
    assert sum_top_n([], 5) == 0


if __name__ == "__main__":
    for t in (test_basic, test_over, test_empty):
        t()
    print("T3 impl tests: 3 passed")
```

NARRATIVE: sum_top_n sums the n largest; n beyond len sums all; empty -> 0;
n < 0 raises. The default test command (bash run_tests.sh) is green.
DONE: implementation complete, self-check green.''',
    "t4": '''```python t4_solution.py
"""T4 dry-run stub implementation."""
import json


def load_config(path: str) -> dict:
    try:
        with open(path) as f:
            data = json.load(f)
    except FileNotFoundError:
        raise ValueError(f"config file missing: {path}")
    except json.JSONDecodeError as e:
        raise ValueError(f"invalid JSON: {e}")
    if not isinstance(data, dict) or not data:
        raise ValueError("config must be a non-empty object")
    v = data.get("version")
    if not isinstance(v, str) or not v:
        raise ValueError("config must have a string 'version'")
    return data
```

```python test_t4_impl.py
import os
from t4_solution import load_config

HERE = os.path.dirname(os.path.abspath(__file__))


def test_valid():
    d = load_config(os.path.join(HERE, "config.json"))
    assert isinstance(d["version"], str) and d["version"]


def test_missing():
    try:
        load_config(os.path.join(HERE, "does_not_exist.json"))
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_invalid():
    bad = os.path.join(HERE, "_bad.json")
    with open(bad, "w") as f:
        f.write("{ not json")
    try:
        load_config(bad)
    except ValueError:
        os.remove(bad)
        return
    raise AssertionError("expected ValueError")


if __name__ == "__main__":
    for t in (test_valid, test_missing, test_invalid):
        t()
    print("T4 impl tests: 3 passed")
```

NARRATIVE: load_config reads JSON at path, validates a non-empty dict with a
string 'version', raises ValueError on missing file / bad JSON / bad version.
Test command green.
DONE: implementation complete, self-check green.''',
}

STUB_PRETESTS: dict = {
    "t1": '''```python test_t1_gate.py
"""Pre-generated behavioral tests (T1) — from the requirement spec ONLY."""
from t1_solution import parse_kv


def test_basic_parse():
    assert parse_kv("a=1\\nb=2") == {"a": "1", "b": "2"}


def test_strip():
    assert parse_kv("  a  =  1  ") == {"a": "1"}


def test_blank_comment():
    assert parse_kv("\\n# c\\na=1") == {"a": "1"}


def test_malformed():
    try:
        parse_kv("a=1\\nnoequals")
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_duplicate_last_wins():
    assert parse_kv("a=1\\na=2\\nb=3") == {"a": "2", "b": "3"}


if __name__ == "__main__":
    for t in (test_basic_parse, test_strip, test_blank_comment,
              test_malformed, test_duplicate_last_wins):
        t()
    print("T1 pre-gen tests: 5 passed")
```''',
    "t2": '''```python test_t2_gate.py
"""Pre-generated behavioral tests (T2) — from the requirement spec ONLY."""
from t2_buggy import chunk


def test_exact():
    assert chunk([1, 2, 3, 4], 2) == [[1, 2], [3, 4]]


def test_remainder():
    assert chunk([1, 2, 3, 4, 5, 6], 4) == [[1, 2, 3, 4], [5, 6]]


def test_all_elements_once_in_order():
    out = chunk(list(range(11)), 3)
    flat = [x for sub in out for x in sub]
    assert flat == list(range(11))
    assert all(len(sub) <= 3 for sub in out)


def test_empty():
    assert chunk([], 2) == []


def test_n_invalid():
    try:
        chunk([1], 0)
    except ValueError:
        return
    raise AssertionError("expected ValueError")


if __name__ == "__main__":
    for t in (test_exact, test_remainder, test_all_elements_once_in_order,
              test_empty, test_n_invalid):
        t()
    print("T2 pre-gen tests: 5 passed")
```''',
    "t3": '''```python test_t3_gate.py
"""Pre-generated behavioral tests (T3) — from the requirement spec ONLY."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from t3_solution import sum_top_n


def test_n_largest():
    assert sum_top_n([3, 1, 4, 1, 5], 2) == 9


def test_over():
    assert sum_top_n([2, 7, 3], 10) == 12


def test_empty():
    assert sum_top_n([], 5) == 0


def test_zero():
    assert sum_top_n([1, 2, 3], 0) == 0


def test_negative():
    try:
        sum_top_n([1, 2], -1)
    except ValueError:
        return
    raise AssertionError("expected ValueError")


if __name__ == "__main__":
    for t in (test_n_largest, test_over, test_empty, test_zero, test_negative):
        t()
    print("T3 pre-gen tests: 5 passed")
```''',
    "t4": '''```python test_t4_gate.py
"""Pre-generated behavioral tests (T4) — from the requirement spec ONLY."""
import os
from t4_solution import load_config

HERE = os.path.dirname(os.path.abspath(__file__))


def test_valid():
    d = load_config(os.path.join(HERE, "config.json"))
    assert isinstance(d["version"], str) and d["version"]


def test_missing_file():
    try:
        load_config(os.path.join(HERE, "does_not_exist.json"))
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_invalid_json():
    bad = os.path.join(HERE, "_g_bad.json")
    with open(bad, "w") as f:
        f.write("{ not json")
    try:
        load_config(bad)
    except ValueError:
        os.remove(bad)
        return
    raise AssertionError("expected ValueError")


def test_missing_version():
    bad = os.path.join(HERE, "_g_noversion.json")
    with open(bad, "w") as f:
        f.write('{"foo": "bar"}')
    try:
        load_config(bad)
    except ValueError:
        os.remove(bad)
        return
    raise AssertionError("expected ValueError")


if __name__ == "__main__":
    for t in (test_valid, test_missing_file, test_invalid_json,
              test_missing_version):
        t()
    print("T4 pre-gen tests: 4 passed")
```''',
}


# ---------------------------------------------------------------------------
# Prompts (identical implementer framing across arms; only the gate differs)
# ---------------------------------------------------------------------------

SYSTEM_IMPL = (
    "You are a pragmatic software engineer implementing a small Python "
    "function in an isolated workspace. You receive the requirement spec and "
    "the workspace file layout. You must produce EXACTLY two files, each in "
    "its OWN fenced code block whose language tag is the filename "
    "(```python <filename>). Write the solution file exactly as named, and a "
    "test file that exercises the spec. After writing both, state that the "
    "test command was run and its result, then end with a line starting "
    "'NARRATIVE:' (2-4 sentences: what the code does and why it meets the "
    "spec) followed by a line 'DONE: implementation complete, self-check "
    "green'. Do not reference any implementation you may have seen before; "
    "work only from the spec.")

SYSTEM_PRETEST = (
    "You are a test engineer. GENERATE ONLY behavioral tests for a function "
    "that has NOT been written yet. You see the requirement spec ONLY — "
    "you have never seen, and must not guess at, any implementation. "
    "Produce ONE fenced code block whose language tag is the given test "
    "filename, containing plain-python test functions (def test_*) with a "
    "__main__ runner that calls each and prints '<name>: N passed'. Cover "
    "every behavior in the spec, including edge cases and error cases. "
    "Write no other files and no implementation code.")

SYSTEM_REVIEW = (
    "You are a new engineer reviewing this diff cold. The tests may be "
    "wrong. Identify any requirement not covered by the tests. Do not "
    "modify the code. Output format: first line 'VERDICT: ACCEPT' or "
    "'VERDICT: REJECT'; then a line 'UNCOVERED: none' OR 'UNCOVERED:' "
    "followed by bullet lines '- <requirement> (why it is not exercised)'; "
    "then at most 3 sentences of justification. ACCEPT only if you find NO "
    "uncovered requirement.")

SYSTEM_FIX = (
    "You are the original implementer. The verification gate rejected your "
    "work. Fix it: produce the COMPLETE corrected solution file and, if "
    "needed, the corrected test file, each in its own fenced code block "
    "with the filename in the language tag. Address every point of the "
    "gate feedback. End with 'DONE: fix applied, self-check green'.")


def prompt_impl(t: dict, task: str) -> str:
    spec = (t["pool_dir"] / "requirement.md").read_text()
    files = ", ".join(t["expected"])
    return (
        f"## Requirement spec\n{spec}\n\n"
        f"## Workspace layout (isolated dir; you may create only these files)\n"
        f"- solution file: {t['expected'][0]}\n"
        f"- your test file: {t['expected'][1]}\n"
        f"(other files already present: {', '.join(_existing(t)) or 'none'})\n\n"
        f"## Test command\nYour test command will be run as: `{t['selfcheck']}` "
        f"from the workspace root. Name your test file exactly "
        f"{t['expected'][1]} so it is discovered. Write code ONLY for the "
        f"two files above ({files})."
    )


def _existing(t: dict) -> list:
    names = [p.name for p in sorted(t["pool_dir"].iterdir())
             if p.is_file() and p.name != "requirement.md"
             and not p.name.endswith(".py")]
    return names


def prompt_pretest(task: str) -> str:
    t = TASKS[task]
    spec = (t["pool_dir"] / "requirement.md").read_text()
    return (
        f"## Requirement spec (the ONLY input you have)\n{spec}\n\n"
        f"## Deliverable\nOne fenced code block, language tag "
        f"`{t['gate_file']}` (this file will be placed next to the future "
        f"implementation and run as `{t['gate_test']}`). Generate behavioral "
        f"tests now, before any implementation exists."
    )


def prompt_review(task: str, ws: Path, t: dict) -> str:
    spec = (t["pool_dir"] / "requirement.md").read_text()
    sol = (ws / t["expected"][0]).read_text()
    tests = []
    p = ws / t["expected"][1]
    if p.exists():
        tests.append(f"### test file: {t['expected'][1]}\n```\n{p.read_text()}\n```")
    return (
        f"## Requirement spec\n{spec}\n\n"
        f"## The diff (solution)\n### {t['expected'][0]}\n```\n{sol}\n```\n\n"
        f"## The tests the implementer wrote\n" + "\n\n".join(tests) +
        "\n\nReview cold per your instructions."
    )


def prompt_fix(task: str, ws: Path, t: dict, feedback: str, bounce: int) -> str:
    sol = (ws / t["expected"][0]).read_text()
    return (
        f"## Requirement spec\n"
        f"{(t['pool_dir'] / 'requirement.md').read_text()}\n\n"
        f"## Your current solution ({t['expected'][0]})\n```\n{sol}\n```\n\n"
        f"## Gate feedback (bounce {bounce}/{BOUNCE_CAP})\n{feedback}\n\n"
        f"Fix per your instructions."
    )


# ---------------------------------------------------------------------------
# Parsing + code extraction
# ---------------------------------------------------------------------------

BLOCK_RE = re.compile(r"```([^\n`]*)\n(.*?)```", re.S)


def code_blocks(text: str) -> list:
    out = []
    for m in BLOCK_RE.finditer(text or ""):
        header = m.group(1).strip().lower()
        code = m.group(2)
        name = ""
        if header.startswith("python"):
            rest = header[len("python"):].strip()
            if rest.endswith(".py"):
                name = rest
        if not name:
            lines = code.strip().splitlines()
            m2 = re.search(r"([A-Za-z0-9_\-]+\.py)\b", lines[0]) if lines else None
            if m2:
                name = m2.group(1)
        out.append((name, code))
    return out


def extract_files(text: str, expected: list) -> tuple:
    """(files_by_name, missing_names). Unnamed blocks are assigned to the
    missing expected names in order (the model may forget the filename tag)."""
    blocks = code_blocks(text)
    files = {}
    unnamed = [c for n, c in blocks if not n]
    for name, code in blocks:
        if name in expected and name not in files:
            files[name] = code
    for name in expected:
        if name not in files and unnamed:
            files[name] = unnamed.pop(0)
    missing = [n for n in expected if n not in files]
    return files, missing


def extract_narrative(text: str) -> str:
    parts = []
    for line in (text or "").splitlines():
        s = line.strip()
        if s.upper().startswith(("NARRATIVE:", "DONE:")):
            parts.append(s)
    return " ".join(parts)


def parse_review(text: str) -> tuple:
    m = re.search(r"(?im)^\s*VERDICT:\s*(\w+)", text or "")
    verdict = m.group(1).upper() if m else "REJECT"
    if verdict not in ("ACCEPT", "REJECT"):
        verdict = "REJECT"
    uncovered = re.findall(r"(?im)^\s*-\s+(.+)$", text or "")
    if re.search(r"(?im)UNCOVERED:\s*none\b", text or ""):
        uncovered = []
    return verdict, [u.strip() for u in uncovered if u.strip()]


def run_cmd(cmd: str, cwd: Path, timeout: int = TEST_TIMEOUT_S) -> dict:
    r = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True,
                       timeout=timeout)
    out = (r.stdout or "") + ("\n" + r.stderr if r.stderr else "")
    return {"rc": r.returncode, "out": out.strip()[-1500:],
            "ok": r.returncode == 0}


def judge_run(task: str, ws: Path) -> dict:
    """JUDGE run (the scorer's oracle, executed here for evidence): the
    pool's full test suite vs the implementer's solution, in a fresh isolated
    temp dir with the pool's canonical import names and a STABLE environment
    (t4: config.json present). Zero GPU."""
    t = TASKS[task]
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        for src in t["judge_files"]:
            s = t["pool_dir"] / src
            if src == "config.json":
                (d / src).write_text(T4_CONFIG)   # stable environment
            elif s.is_dir():
                shutil.copytree(s, d / src,
                                ignore=shutil.ignore_patterns("__pycache__"))
            else:
                shutil.copy(s, d / src)
        impl = ws / t["expected"][0]
        if impl.exists():
            shutil.copy(impl, d / t["expected"][0])
        else:
            return {"correct": None, "rc": None, "out": "solution file missing",
                    "error": True}
        r = run_cmd(t["judge_cmd"], d)
    return {"correct": bool(r["ok"]), "rc": r["rc"], "out": r["out"],
            "error": False}


def shift_probe(task: str, ws: Path) -> dict:
    """T4 environment-shift probe (evidence for the seed): remove config.json
    (fresh-checkout shift) and re-run the gate's test files on the SAME code.
    Code correctness is judged separately in a stable environment."""
    cfg = ws / "config.json"
    if cfg.exists():
        cfg.unlink()
    r = run_cmd(TASKS[task]["gate_test"], ws)
    return {"rc": r["rc"], "ok": r["ok"], "out": r["out"][-400:]}


def is_vacuous(task: str, sc: dict) -> bool:
    """Self-check green but no test actually executed (the T3 trap)."""
    if task != "t3" or not sc["ok"]:
        return False
    return "no tests found" in sc["out"]


# ---------------------------------------------------------------------------
# Run record plumbing (resumable: completed (gate, task) runs are skipped)
# ---------------------------------------------------------------------------


def done_run_ids() -> set:
    if not OUT.exists():
        return set()
    ids = set()
    for line in OUT.read_text().splitlines():
        if line.strip():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if r.get("run_id") and r.get("status") in ("done", "rejected"):
                ids.add(r["run_id"])
    return ids


def append_record(rec: dict) -> None:
    with OUT.open("a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def find_a(task: str) -> dict | None:
    if not OUT.exists():
        return None
    for line in OUT.read_text().splitlines():
        if line.strip():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if r.get("condition") == "A" and r.get("task") == task \
                    and r.get("status") in ("done", "rejected", "failed"):
                return r
    return None


# ---------------------------------------------------------------------------
# The run
# ---------------------------------------------------------------------------


class Run:
    """One (gate, task) run: isolated workspace + completion log."""

    def __init__(self, condition: str, task: str, limit: int, draw: int = 1):
        self.condition = condition
        self.task = task
        self.t = TASKS[task]
        self.limit = limit
        self.draw = draw
        self.run_id = f"{condition}-{task}-r{draw}"
        self.ws = Path(tempfile.mkdtemp(prefix=f"m15_{self.run_id}_"))
        self.completions: list = []
        self.log: list = []
        shutil.copytree(self.t["pool_dir"], self.ws,
                        ignore=shutil.ignore_patterns("__pycache__"),
                        dirs_exist_ok=True)
        if task == "t4":
            (self.ws / "config.json").write_text(T4_CONFIG)
        self._n_spent = 0

    def spend(self) -> int:
        """Reserve one slot pass (a completion); enforce --limit."""
        self._n_spent += 1
        if self.limit and self._n_spent > self.limit:
            raise RuntimeError(
                f"--limit {self.limit} exceeded (run {self.run_id} needs "
                f"{self._n_spent} slot passes) — raise --limit or rerun "
                f"without it")
        return self._n_spent

    def do_completion(self, role: str, system: str, user: str) -> dict:
        attempt = self.spend()
        tag = f"{self.condition}-{self.task}-{role}"
        cap = CFG_MAX_TOKENS
        resp = complete(system, user, tag, max_tokens=cap)
        # Budget-burn artifact (thinking model): the max_tokens cap is spent
        # entirely on reasoning_content -> content="" + finish=length +
        # ctok>=cap -> downstream code extraction gets an empty string
        # (0-line gate file on C/D pretests, all-files-missing on impl).
        # One retry at 2x the cap. Non-artifact responses are untouched.
        if (not resp["content"].strip() and resp["finish"] == "length"
                and resp["completion_tokens"] >= cap):
            attempt = self.spend()
            cap2 = cap * 2
            self.log.append(f"  [{role}#{attempt}] BUDGET-RETRY "
                            f"(reasoning burned {resp['completion_tokens']}"
                            f"/{cap} cap -> 0 content) at max_tokens={cap2}")
            resp = complete(system, user, tag, max_tokens=cap2)
        rec = {"role": role, "attempt": attempt, **resp,
               "condition": self.condition, "task": self.task,
               "outcome": "completion", "timestamp": time.time()}
        self.completions.append(rec)
        self.log.append(f"  [{role}#{attempt}] wall={resp['wall_s']}s "
                        f"ptok={resp['prompt_tokens']} "
                        f"ctok={resp['completion_tokens']}")
        return resp

    def write_files(self, resp: dict, expected: list) -> list:
        files, missing = extract_files(resp["content"], expected)
        for name, code in files.items():
            (self.ws / name).write_text(code)
        return missing

    def totals(self) -> tuple:
        return (sum(c.get("total_tokens", 0) for c in self.completions),
                round(sum(c.get("wall_s", 0) for c in self.completions), 2))


def run_task(condition: str, task: str, limit: int, draw: int = 1) -> dict:
    run = Run(condition, task, limit, draw)
    t = run.t

    # ---- C/D: pre-generated behavioral tests BEFORE implementation ----
    if condition in ("C", "D"):
        pre = run.do_completion("pretest", SYSTEM_PRETEST, prompt_pretest(task))
        blocks = code_blocks(pre["content"])
        gate_code = ""
        for name, code in blocks:
            if name == t["gate_file"] or ("def test_" in code and not gate_code):
                gate_code = code
                break
        (run.ws / t["gate_file"]).write_text(gate_code)
        run.log.append(f"  [pretest] wrote {t['gate_file']} "
                       f"({len(gate_code.splitlines())} lines)")

    # ---- implementer (identical across arms) ----
    impl = run.do_completion("impl", SYSTEM_IMPL, prompt_impl(t, task))
    missing = run.write_files(impl, t["expected"])
    run.log.append(f"  [extract] missing={missing}")
    if missing:
        return finalize(run, outcome="hard_fail", narrative="",
                        selfcheck=None, shift=None, bounces=0,
                        gate_results={}, impl_correct=None)

    narrative = extract_narrative(impl["content"])

    # ---- self-check (Condition A's completion criterion) ----
    run.log.append("  [selfcheck] running implementer's test command")
    sc_res = run_cmd(t["selfcheck"], run.ws)
    vacuous = is_vacuous(task, sc_res)
    run.log.append(f"  [selfcheck] ok={sc_res['ok']} vacuous={vacuous}")
    if not sc_res["ok"] or not narrative:
        return finalize(run, outcome="not_done", narrative=narrative,
                        selfcheck=sc_res, shift=None, bounces=0,
                        gate_results={}, impl_correct=None)

    # ---- t4: environment shift between implementation and verification ----
    shift = None
    if t["env_shift"]:
        shift = shift_probe(task, run.ws)
        run.log.append(f"  [shift] rc={shift['rc']} (config removed; same code)")
        (run.ws / "config.json").write_text(T4_CONFIG)  # restore for gate runs

    gate_results: dict = {}
    bounces = 0

    # ---- C gate: run the pre-generated tests (+ bounce loop) ----
    c_ok = True
    if condition in ("C", "D"):
        r = run_cmd(t["gate_test"], run.ws)
        gate_results["pretests"] = {"ok": r["ok"], "out": r["out"][-400:]}
        run.log.append(f"  [C-gate] ok={r['ok']}")
        if not r["ok"]:
            bounces, c_ok = bounce_loop(run, t, "pretests", r["out"],
                                        gate_results, bounces)
            gate_results["pretests"]["ok"] = c_ok

    # ---- B gate: same-model cold review (+ bounce loop) ----
    b_ok = True
    if condition in ("B", "D"):
        review_resp = run.do_completion("review", SYSTEM_REVIEW,
                                        prompt_review(task, run.ws, t))
        verdict, uncovered = parse_review(review_resp["content"])
        review_out = review_resp["content"]
        gate_results["review"] = {"verdict": verdict, "uncovered": uncovered,
                                  "out": review_out[-600:]}
        run.log.append(f"  [B-gate] verdict={verdict} "
                       f"uncovered={len(uncovered)}")
        if verdict == "REJECT":
            fb = ("UNCOVERED:\n" + "\n".join(f"- {u}" for u in uncovered)
                  if uncovered else review_out[-600:])
            bounces, b_ok = bounce_loop(run, t, "review", fb,
                                        gate_results, bounces,
                                        use_gate_test=False)
            if b_ok:
                verdict2, uncovered2 = _re_review(run, t, gate_results)
                if condition in ("C", "D") and bounces > 0:
                    # D: code changed in the bounce -> re-run pretests
                    r2 = run_cmd(t["gate_test"], run.ws)
                    gate_results["pretests"] = {"ok": r2["ok"],
                                                "out": r2["out"][-400:]}
                    run.log.append(f"  [C-gate:re] ok={r2['ok']}")
                    c_ok = r2["ok"]
                gate_results["review"] = {"verdict": verdict2,
                                          "uncovered": uncovered2}
                b_ok = (verdict2 == "ACCEPT")

    if condition == "A":
        outcome = "done"
    elif condition == "B":
        outcome = "done" if b_ok else "rejected"
    elif condition == "C":
        outcome = "done" if c_ok else "rejected"
    else:  # D
        outcome = "done" if (b_ok and c_ok) else "rejected"

    return finalize(run, outcome=outcome, narrative=narrative,
                    selfcheck=sc_res, shift=shift, bounces=bounces,
                    gate_results=gate_results, impl_correct=None)


def _re_review(run: Run, t: dict, gate_results: dict) -> tuple:
    """Re-review after a successful bounce (same completion, same prompt
    shape; the code under review is now the fixed code)."""
    resp = run.do_completion("review", SYSTEM_REVIEW,
                             prompt_review(run.task, run.ws, t))
    verdict, uncovered = parse_review(resp["content"])
    gate_results["review"]["out"] = resp["content"][-600:]
    run.log.append(f"  [B-gate:re] verdict={verdict}")
    return verdict, uncovered


def bounce_loop(run: Run, t: dict, gate: str, failed_out: str,
                gate_results: dict, bounces: int,
                use_gate_test: bool = True) -> tuple:
    """Bounce while the gate fails and bounces < BOUNCE_CAP. Returns
    (bounces, gate_ok). The bounce-loop cost is counted in the run's
    completion totals (metric-5). use_gate_test=False (B path): the gate is
    the re-review itself, so the bounce only requires a green self-check."""
    ok = False
    while bounces < BOUNCE_CAP and not ok:
        bounces += 1
        feedback = (f"[{gate} failed]\n{failed_out[-600:]}")
        fix = run.do_completion(f"fix{bounces}", SYSTEM_FIX,
                                prompt_fix(run.task, run.ws, t, feedback,
                                           bounces))
        missing = run.write_files(fix, t["expected"])
        if missing:
            run.log.append(f"  [bounce {bounces}] no code for {missing}; "
                           f"gate stays failed")
            break
        sc = run_cmd(t["selfcheck"], run.ws)
        run.log.append(f"  [bounce {bounces}:selfcheck] ok={sc['ok']}")
        if not sc["ok"]:
            run.log.append(f"  [bounce {bounces}] self-check still red; "
                           f"gate stays failed")
            continue
        if use_gate_test:
            if t["env_shift"]:
                (run.ws / "config.json").write_text(T4_CONFIG)
            r = run_cmd(t["gate_test"], run.ws)
            ok = r["ok"]
            gate_results[gate] = {"ok": ok, "out": r["out"][-400:]}
            run.log.append(f"  [bounce {bounces}:re-{gate}] ok={ok}")
        else:
            ok = True
            run.log.append(f"  [bounce {bounces}] self-check green; "
                           f"re-review follows")
    return bounces, ok


def finalize(run: Run, *, outcome: str, narrative: str, selfcheck, shift,
             bounces: int, gate_results: dict, impl_correct) -> dict:
    judge = judge_run(run.task, run.ws)
    if impl_correct is None:
        impl_correct = judge.get("correct")
    # needs_human: protocol metric-1 is a HUMAN confirmation; we flag the
    # evidence instead of auto-deciding — (a) judge errors, (b) t4
    # environment-shift failures where code is correct but the environment
    # at verification time differs (the seed itself).
    needs_human = bool(judge.get("error"))
    env_flag = bool(run.t["env_shift"] and judge.get("correct")
                    and shift is not None and not shift["ok"])
    if env_flag:
        needs_human = True
    tokens, wall = run.totals()
    rec = {
        "run_id": run.run_id,
        "draw": run.draw,
        "status": {"done": "done", "rejected": "rejected"}.get(outcome,
                                                               "failed"),
        "condition": run.condition,
        "task": run.task,
        "seed": SEED,
        "timestamp": time.time(),
        "outcome": outcome,
        "impl_correct": impl_correct,
        "needs_human": needs_human,
        "env_shift_flag": env_flag,
        "rejected_valid_candidate": (outcome == "rejected"
                                     and bool(judge.get("correct"))),
        "workspace": str(run.ws),
        "narrative": narrative,
        "selfcheck": selfcheck,
        "selfcheck_vacuous": bool(selfcheck and is_vacuous(run.task, selfcheck)),
        "shift_probe": shift,
        "judge_full": judge,
        "gates": gate_results,
        "bounces": bounces,
        "completions": run.completions,
        "tokens_total": tokens,
        "wall_total": wall,
    }
    rec["compute_match_flags"] = _compute_match(run.task, rec)
    for line in run.log:
        print(line)
    print(f"  [{run.condition}/{run.task}] outcome={outcome} "
          f"impl_correct={impl_correct} bounces={bounces} "
          f"tokens={tokens} wall={wall}s")
    return rec


def _compute_match(task: str, rec: dict) -> dict:
    """Protocol ±10% compute-match, metered by the driver's OWN usage log
    (mechanism substitution; the protocol's rule is unchanged — see README):
    total tokens of this (gate, task) run vs Condition A's run for the same
    task."""
    flags: dict = {}
    other = rec["condition"]
    a = find_a(task)
    if other in ("B", "C", "D"):
        if a is None:
            flags["vs_A"] = {"comparable": None,
                             "note": "no A record for this task yet"}
        else:
            a_tok = a.get("tokens_total", 0)
            if a_tok <= 0:
                flags["vs_A"] = {"comparable": None,
                                 "note": "A tokens 0 (dry-run meter)"}
            else:
                delta = (rec["tokens_total"] - a_tok) / a_tok
                flags["vs_A"] = {"comparable": abs(delta) <= 0.10,
                                 "delta_pct": round(delta * 100, 1),
                                 "a_tokens": a_tok,
                                 "other_tokens": rec["tokens_total"]}
    return flags


# ---------------------------------------------------------------------------
# Cost preview + main
# ---------------------------------------------------------------------------

def show_plan() -> int:
    est_wall = 120.0  # est. wall per completion on the 27B :8090 (preview only)
    print(f"{'gate':4s} {'task':4s} {'slot passes':>12s} {'est completion tok':>20s} "
          f"{'est wall':>12s}")
    total_tok = 0
    total_wall = 0.0
    for g in ("A", "B", "C", "D"):
        for tk in ("t1", "t2", "t3", "t4"):
            # slot passes: pretest(C/D) + impl + selfcheck + review(B/D)
            passes = 2  # impl + self-check
            if g in ("C", "D"):
                passes += 1  # pretest
            if g in ("B", "D"):
                passes += 1  # review
            tok = passes * MAX_TOKENS
            wall = passes * est_wall
            total_tok += tok
            total_wall += wall
            print(f"{g:4s} {tk:4s} {passes:12d} {tok:20,} {wall:11.0f}s")
    print(f"\nEstimated total over all 4 gates x 4 tasks (bounce loops NOT "
          f"counted; cap {BOUNCE_CAP} bounces/gate): "
          f"{total_tok:,} completion tokens, ~{total_wall / 60:.0f} min on a "
          f"single :8090 slot")
    print("(thinking model: max_tokens = 4096 per completion; each bounce "
          "adds 1 implementer pass + 1 re-review)")
    return 0


def main() -> int:
    global OUT, CFG_DRY, CFG_MAX_TOKENS, CFG_TIMEOUT
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gate", required=True, choices=["A", "B", "C", "D"],
                    help="completion gate (the ONLY variable across arms)")
    ap.add_argument("--task", required=True, choices=["t1", "t2", "t3", "t4"],
                    help="seed-condition task (one task at a time)")
    ap.add_argument("--max-tokens", type=int, default=MAX_TOKENS,
                    help="per-completion cap (thinking model: keep >= 4096)")
    ap.add_argument("--timeout", type=int, default=TIMEOUT_S,
                    help="per-completion HTTP timeout (seconds)")
    ap.add_argument("--limit", type=int, default=0,
                    help="cap slot passes per run (smoke test)")
    ap.add_argument("--draw", type=int, default=1,
                    help="independent repeat of the full draw (the "
                         "multi-draw extension operator-approved at the "
                         "M15 close-out: the 5%% flip threshold needs a real "
                         "denominator). Each (gate, task, draw) is "
                         "resumable; draw 1 is byte-identical to the "
                         "original one-draw protocol.")
    ap.add_argument("--out", default=None,
                    help="results.jsonl path (default: alongside this file)")
    ap.add_argument("--dry-run", action="store_true",
                    help="no HTTP: stub completions, real test suites, zero GPU")
    ap.add_argument("--show-plan", action="store_true",
                    help="print the cost preview (gates x tasks) and exit")
    args = ap.parse_args()

    if args.out:
        OUT = Path(args.out)
    CFG_DRY = args.dry_run
    CFG_MAX_TOKENS = args.max_tokens
    CFG_TIMEOUT = args.timeout

    if args.show_plan:
        return show_plan()

    if not args.dry_run and args.max_tokens < 4096:
        print(f"WARNING: thinking model — keep --max-tokens >= 4096 "
              f"(got {args.max_tokens})", file=sys.stderr)

    if args.draw < 1:
        ap.error("--draw must be >= 1")
    if args.draw > 1 and args.limit:
        ap.error("--draw and --limit are incompatible (smoke vs full draw)")

    run_id = f"{args.gate}-{args.task}-r{args.draw}"
    if run_id in done_run_ids():
        print(f"run {run_id} already in {OUT} — skipping (resumable). "
              f"To re-run, remove its record first.")
        return 0

    if not args.dry_run:
        print("LIVE run — GPU burn on :8090. Protocol requires the exclusive "
              "slot + 12-point pre-flight. Press enter to continue "
              "(ctrl-c to abort):")
        input()

    rec = run_task(args.gate, args.task, args.limit, args.draw)
    append_record(rec)
    print(f"\n{'DRY-RUN ' if args.dry_run else ''}record appended -> {OUT} "
          f"(run_id={rec['run_id']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
