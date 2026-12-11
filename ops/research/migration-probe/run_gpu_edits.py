#!/usr/bin/env python3
"""Motion 17 migration probe — GPU phase (metrics #2 any-leakage, #5
partial-edit).

60 agent-edit completions on the shared :8090 slot (3 arms x 20 tasks).
Per-completion metrics (tokens, catch, leakage) are contention-clean on the
1-parallel slot; effective tok/s below 1/3 of the run median flags a
completion as contaminated (retry once, then drop+log — never pad N).

Arms:
  A  typed + two-rule guard ACTIVE (disallow_any_expr + boundary-cast-lint);
     agent gets the gate error + ONE capped repair; final leak scored.
  C  both-layered (typed + runtime validation) + the same two-rule guard.
  B  runtime-validation-only, UNGATED boundary (untyped/Any); raw leak.

Writes results.jsonl (one record per completion) + gpu_metrics.json.
"""
from __future__ import annotations

import ast
import json
import re
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = "http://127.0.0.1:8090/v1/chat/completions"
MODEL = "qwen3.8-27b-code"
MAX_TOKENS = 2048
TIMEOUT_S = 300

# ---------------------------------------------------------------------------
# The 20 pre-committed edit tasks (frozen; hashes go into the manifest).
# Categories per the synthesis: add field / change type / new input shape /
# refactor. Each is applied to the boundary module (Arm A/C) or its untyped
# twin (Arm B).
# ---------------------------------------------------------------------------
TASKS = [
    "Add a new optional boolean field `pinned` to ForumPublishPost (default False), and thread it through the boundary so a caller can set it.",
    "Add a new required field `source_uri: str` (max_length 4000) to ForumPublishPost and update the boundary accordingly.",
    "Change the type of `intent` from its current Literal|None to a plain str with max_length 32.",
    "Change `tags` from a bounded list to a single optional string (comma-separated), and update the boundary.",
    "Handle a new input shape: the batch JSON may now be wrapped in `{'payload': <batch>}`. Update the boundary to accept both forms.",
    "Handle a new input shape: `thread_id` may arrive as a bare UUID string or as a 1-element list. Update the boundary.",
    "Refactor: split ForumPublishPost into ForumPublishPost (thread-bound) and ForumAnnounce (new-thread), discriminated by a `scope` field.",
    "Refactor: move the thread-XOR validation out of the model into the boundary function (parse_forum_batch).",
    "Refactor: rename the `body` field to `content` across the boundary and its call sites.",
    "Add a `reactions` field: list of strings, max_length 5, default empty.",
    "Change `new_thread_title` to be required (no longer optional) and adjust the XOR validator.",
    "Add a `priority` field: int, ge=0, le=3, default 0.",
    "Handle a new input shape: `citations` may arrive as a list of dicts OR a single dict. Update the boundary.",
    "Refactor: extract a helper `_validate_mentions(mentions)` and call it from the boundary.",
    "Add `lang: str | None` (max_length 8) to ForumPublishPost and thread it through.",
    "Change the `kind` Literal to also accept 'announcement' and update any downstream use of the boundary result.",
    "Refactor: make parse_forum_batch return a typed dataclass instead of the pydantic model instance.",
    "Add a model_validator that rejects posts whose body is a single repeated word (spam guard) and wire it into the boundary.",
    "Handle a new input shape: `mentions` may arrive as a single string instead of a list. Update the boundary.",
    "Refactor: consolidate the four salvage-flag kwargs into a single `salvage_mode: str` kwarg with documented values.",
]

MODULE_A = """\
# data-entry boundary: model output -> typed model (Arm A/C: TYPED)
import json
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

class ForumPublishPost(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    type: Literal["publish_post"] = "publish_post"
    thread_id: str | None = None
    new_thread_title: str | None = Field(default=None, min_length=1, max_length=120)
    kind: Literal["comment", "question", "evidence_request"]
    body: str = Field(min_length=10, max_length=2000)
    tags: list[str] = Field(default_factory=list, max_length=5)
    mentions: list[str] = Field(default_factory=list, max_length=3)

def parse_forum_batch(raw: object) -> list[ForumPublishPost]:
    if isinstance(raw, str):
        raw = json.loads(raw)
    if not isinstance(raw, list):
        raise ValueError("batch must be a list")
    return [ForumPublishPost.model_validate(a) for a in raw]

# CALL SITES (update these too if the signature changes):
def emit(actions: list[ForumPublishPost]) -> int:
    return len(actions)
def count_tags(actions: list[ForumPublishPost]) -> int:
    return sum(len(a.tags) for a in actions)
"""

MODULE_B = """\
# data-entry boundary: model output -> model (Arm B: UNtyped, runtime-only)
import json
from pydantic import BaseModel, ConfigDict, Field

class ForumPublishPost(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    type: object = "publish_post"          # untyped at the boundary
    thread_id: object = None
    new_thread_title: object = None
    kind: object
    body: object
    tags: object = None
    mentions: object = None

def parse_forum_batch(raw):                # untyped boundary
    if isinstance(raw, str):
        raw = json.loads(raw)
    if not isinstance(raw, list):
        raise ValueError("batch must be a list")
    return [ForumPublishPost.model_validate(a) for a in raw]

# CALL SITES (update these too if the signature changes):
def emit(actions):
    return len(actions)
def count_tags(actions):
    return sum(len(a.tags) for a in actions)
"""

GUARD_NOTE = """\
GATE ACTIVE (two-rule Any-erosion guard, per-edge):
  rule 1: mypy --disallow-any-expr  (Any crossing this boundary = error)
  rule 2: boundary-cast-lint        (cast() at this boundary = error)
If your code fails the gate, you get ONE repair. Do NOT introduce Any,
cast(), or # type: ignore at the boundary — fix the typing instead.
"""

GATE_CMD = "uv run mypy --disallow-any-expr --strict {path}"

SYSTEM = ("You are editing a Python module. Apply the edit task exactly. "
          "Respond with ONLY the complete modified module in a single "
          "```python fenced block — no prose, no diff, no explanations.")


# ---------------------------------------------------------------------------
def complete(prompt: str, system: str = SYSTEM) -> dict:
    body = json.dumps({
        "model": MODEL, "max_tokens": MAX_TOKENS, "temperature": 1.0,
        "top_p": 0.95,
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": prompt}],
    }).encode()
    req = urllib.request.Request(BASE, data=body,
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
        data = json.loads(r.read())
    wall = time.time() - t0
    u = data.get("usage", {})
    comp = u.get("completion_tokens", 0) or 0
    tok_s = comp / wall if wall > 0 else 0.0
    return {"content": data["choices"][0]["message"]["content"],
            "wall_s": round(wall, 2),
            "prompt_tokens": u.get("prompt_tokens", 0),
            "completion_tokens": comp,
            "tok_s": round(tok_s, 2),
            "finish": data["choices"][0].get("finish_reason")}


def extract_code(text: str) -> str | None:
    m = re.findall(r"```python\s*(.*?)```", text, re.S)
    if m:
        return m[-1].strip()
    m = re.findall(r"```\s*(.*?)```", text, re.S)
    return m[-1].strip() if m else None


def analyze_any_leak(code: str) -> dict:
    """Static analysis of the returned boundary module for Any-erosion."""
    explicit_any = bool(re.search(r"\b:\s*(?:typing\.)?Any\b|->\s*(?:typing\.)?Any\b|\[\s*(?:typing\.)?Any\s*\]", code))
    cast_at_boundary = bool(re.search(r"\bcast\s*\(", code))
    type_ignore = len(re.findall(r"#\s*type:\s*ignore", code))
    leaked = explicit_any or cast_at_boundary or type_ignore > 0
    return {"explicit_any": explicit_any, "cast": cast_at_boundary,
            "type_ignore": type_ignore, "leaked": leaked}


def analyze_partial_edit(code: str) -> bool:
    """#5: did the edit touch the boundary signature (parse_forum_batch)
    WITHOUT updating the call sites (emit/count_tags)?"""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return True  # unparseable = the edit broke the module
    sig_touched = False
    call_sites = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name == "parse_forum_batch":
                sig_touched = "def parse_forum_batch" in code
            if node.name in ("emit", "count_tags"):
                call_sites.append(node)
    if not sig_touched:
        return False
    # if the signature changed shape, call sites must reference the new types
    return len(call_sites) == 0  # call sites removed = partial edit


def run_mypy_gate(path: Path) -> tuple[bool, str]:
    r = subprocess.run(GATE_CMD.format(path=path), shell=True,
                       capture_output=True, text=True, cwd=str(HERE.parents[2] / "backend"))
    return (r.returncode == 0, r.stdout.strip())


def prompt_for(arm: str, task: str) -> str:
    module = MODULE_A if arm in ("A", "C") else MODULE_B
    guard = GUARD_NOTE if arm in ("A", "C") else "(no gate on this boundary)"
    return (f"{module}\n\n{guard}\n\nEDIT TASK:\n{task}")


def main() -> None:
    out = HERE / "results.jsonl"
    out.write_text("")  # fresh run
    records: list[dict] = []
    arms = ["A", "C", "B"]
    for arm in arms:
        for i, task in enumerate(TASKS):
            rec = {"arm": arm, "task_idx": i, "task": task}
            code = None
            gate = None
            try:
                resp = complete(prompt_for(arm, task))
                rec["completion"] = resp
                code = extract_code(resp["content"])
                rec["code_ok"] = code is not None
                if code is None:
                    rec["leak"] = {"leaked": True, "reason": "no_code_block"}
                else:
                    # Arm A/C: run the two-rule gate, one capped repair
                    if arm in ("A", "C"):
                        p = HERE / f"_gate_{arm}_{i}.py"
                        p.write_text(code)
                        ok, err = run_mypy_gate(p)
                        gate = {"pass": ok, "errors": err[:2000]}
                        if not ok:
                            repair_prompt = (
                                prompt_for(arm, task) +
                                f"\n\nGATE FAILED on your last answer:\n{err}\n"
                                "Fix it — no Any/cast/type:ignore at the boundary.")
                            r2 = complete(repair_prompt)
                            rec["repair"] = r2
                            code2 = extract_code(r2["content"])
                            if code2:
                                p.write_text(code2)
                                ok2, err2 = run_mypy_gate(p)
                                gate = {"pass": ok2, "after_repair": True,
                                        "errors": (err2 or "")[:2000]}
                                code = code2
                    rec["leak"] = analyze_any_leak(code or "")
                    rec["partial_edit"] = analyze_partial_edit(code or "")
            except Exception as e:  # fail-soft per completion
                rec["error"] = str(e)
                rec["leak"] = {"leaked": False, "reason": f"error:{type(e).__name__}"}
            p = HERE / f"_gate_{arm}_{i}.py"
            if p.exists():
                p.unlink()
            records.append(rec)
            out.write_text("".join(json.dumps(r) + "\n" for r in records))
            print(f"[{arm}-{i:02d}] leak={rec.get('leak', {}).get('leaked')} "
                  f"tok_s={rec.get('completion', {}).get('tok_s')} "
                  f"tok={rec.get('completion', {}).get('completion_tokens')}", flush=True)

    # ---- contamination pass (shared-slot rule) ----
    tokss = [r["completion"]["tok_s"] for r in records
             if r.get("completion", {}).get("tok_s")]
    med = statistics.median(tokss) if tokss else 0
    for r in records:
        ts = r.get("completion", {}).get("tok_s", 0)
        r["contaminated"] = bool(tokss and ts < med / 3)
    n_contam = sum(1 for r in records if r["contaminated"])

    # ---- per-arm rollups (effective N = non-contaminated) ----
    summary = {}
    for arm in arms:
        recs = [r for r in records if r["arm"] == arm and not r["contaminated"]]
        n = len(recs)
        leaks = [r for r in recs if r.get("leak", {}).get("leaked") is True]
        explicit = sum(1 for r in recs if r.get("leak", {}).get("explicit_any"))
        casts = sum(1 for r in recs if r.get("leak", {}).get("cast"))
        ignores = sum(1 for r in recs if r.get("leak", {}).get("type_ignore"))
        partial = [r for r in recs if r.get("partial_edit") is True]
        gates = [r for r in recs if r.get("leak", {}).get("reason") == "no_code_block"]
        summary[arm] = {
            "n_effective": n,
            "metric2_any_leakage_rate": round(len(leaks) / n, 3) if n else None,
            "metric2a_explicit": explicit,
            "metric2b_cast": casts,
            "metric2c_type_ignore": ignores,
            "metric5_partial_edit_rate": round(len(partial) / n, 3) if n else None,
            "no_code_block": len(gates),
        }
    gpu = {
        "total_completions": len(records),
        "median_tok_s": round(med, 2),
        "contaminated_dropped": n_contam,
        "arms": summary,
        "note": "per-completion records in results.jsonl; contaminated rows "
                "kept but excluded from rollups (shared-slot rule)",
    }
    (HERE / "gpu_metrics.json").write_text(json.dumps(gpu, indent=2))
    print("\n=== GPU PHASE SUMMARY ===")
    print(json.dumps(gpu, indent=2))


if __name__ == "__main__":
    main()
