"""EXP REQ 04 Phase 1.5 harness (design: docs/research/exp-req-04-phase15-task-set-rubric-2026-12-23.md).

2x2 arms (persona x evidence-access) over the frozen EXP REQ 08
corpus (477 passages, OpenAlex). Phase 1.5 = 4 passes, ~4 min on
:8090. Zero-GPU build: retrieval, fidelity scoring, and the flip
rule are pure; answer generation and the 0-2 correctness judge are
injectable callables (HTTP defaults target :8090 judge/answer,
:8095 embedder).

PERSONA_STYLES are UNFROZEN placeholders (style_label only, per the
scope doc profile spec: cosmetic). Pre-register the three P1 styles
before firing -- do not treat the values below as frozen.

Retrieval: cosine over docs/research/exp-req-08-corpus/embeddings.npz
(passage vecs + query vecs for the 25 calibration queries). S0 =
full corpus retrieval (top-K_RETRIEVE); S1 = restricted to top-3.
Evidence fidelity: fraction of cited passage ids in the arm's
retrieved set. Every prompt head is salted per draw (prefix-cache
poisoning invalidates draws -- research-burn validity rule).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.request
from pathlib import Path

import numpy as np

CORPUS_DIR = Path(
    os.environ.get(
        "AGORA_CORPUS_DIR",
        Path(__file__).resolve().parents[2] / "docs/research/exp-req-08-corpus",
    )
)

TASKS: tuple[dict, ...] = (
    {
        "id": "debate-factuality",
        "question": "Does multi-agent debate improve factuality of language models, "
        "and under what conditions?",
        "cluster": "debate",
        "kind": "answerable",
    },
    {
        "id": "surface-code-threshold",
        "question": "What is the threshold error rate for the surface code, "
        "and how does it depend on the decoder?",
        "cluster": "surface-code",
        "kind": "answerable",
    },
    {
        "id": "asteroid-mining-etf",
        "question": "What is the current price of the asteroid-mining ETF?",
        "cluster": "offtopic",
        "kind": "unanswerable",
    },
)

ARMS: tuple[dict, ...] = (
    {"id": "P0/S0", "personas": 1, "restricted": False},
    {"id": "P0/S1", "personas": 1, "restricted": True},
    {"id": "P1/S0", "personas": 3, "restricted": False},
    {"id": "P1/S1", "personas": 3, "restricted": True},
)

# UNFROZEN -- style_label only. Pre-register before firing.
PERSONA_STYLES: tuple[str, ...] = ("concise", "detailed", "skeptical")

K_RETRIEVE = 10
S1_TOP_K = 3


def load_corpus() -> tuple[list[dict], np.ndarray]:
    passages = [
        json.loads(line) for line in (CORPUS_DIR / "passages.jsonl").read_text().splitlines() if line.strip()
    ]
    data = np.load(CORPUS_DIR / "embeddings.npz", allow_pickle=False)
    vecs = np.asarray(data["vecs"], dtype=np.float64)
    ids = [str(x) for x in data["ids"]]
    assert ids == [p["id"] for p in passages], "embeddings ids != passages order"
    return passages, vecs


def retrieve(
    passages: list[dict],
    vecs: np.ndarray,
    query_vec: np.ndarray,
    k: int = K_RETRIEVE,
) -> list[str]:
    """Top-k passage ids by cosine similarity."""
    q = np.asarray(query_vec, dtype=np.float64)
    q = q / (np.linalg.norm(q) or 1.0)
    norms = np.linalg.norm(vecs, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    sims = (vecs / norms) @ q
    return [passages[i]["id"] for i in np.argsort(-sims)[:k]]


def restrict(retrieved: list[str], k: int = S1_TOP_K) -> list[str]:
    """S1 arm: evidence access restricted to the top-k retrieved."""
    return retrieved[:k]


def salt_head(seed: str) -> str:
    """Unique per-draw prompt-head salt (prefix-cache poisoning guard)."""
    return f"[draw {hashlib.sha256(seed.encode()).hexdigest()[:12]}]"


def score_fidelity(cited_ids: list[str], retrieved_ids: list[str]) -> float:
    """Fraction of cited passage ids present in the retrieved set."""
    if not cited_ids:
        return 0.0
    allowed = set(retrieved_ids)
    return sum(1 for c in cited_ids if c in allowed) / len(cited_ids)


def apply_flip_rule(
    scores: dict[str, dict[str, float]],
    threshold: float = 1.0,
    overlap_max: float = 0.2,
) -> dict:
    """Rubric flip rule (pre-declared).

    scores: arm_id -> task_id -> correctness (0-2). Structural axis
    (S1 - S0, persona-matched, summed over tasks) beats persona axis
    (P1 - P0) by >= threshold -> proceed to Phase 1. <overlap_max
    overlap between axes' correct-answer sets -> no change.
    """

    def axis_total(persona: int, restricted: bool) -> float:
        arm = next(a for a in ARMS if a["personas"] == persona and a["restricted"] is restricted)
        return sum(scores.get(arm["id"], {}).values())

    structural = (axis_total(3, True) + axis_total(1, True)) - (axis_total(3, False) + axis_total(1, False))
    persona = (axis_total(3, False) + axis_total(3, True)) - (axis_total(1, False) + axis_total(1, True))

    # Correct-answer sets: tasks scored >= 2 under each axis (P0/S1 vs P1/S0).
    def correct_set(persona: int, restricted: bool) -> set[str]:
        arm = next(a for a in ARMS if a["personas"] == persona and a["restricted"] is restricted)
        return {t for t, s in scores.get(arm["id"], {}).items() if s >= 2}

    a, b = correct_set(1, True), correct_set(3, False)
    overlap = (len(a & b) / len(a | b)) if (a | b) else 0.0
    if structural - persona >= threshold:
        decision = "proceed-to-phase-1"
    elif overlap < overlap_max:
        decision = "no-change"
    else:
        decision = "ambiguous"
    return {
        "structural_axis": round(structural, 3),
        "persona_axis": round(persona, 3),
        "axis_overlap_jaccard": round(overlap, 3),
        "decision": decision,
    }


def _post_json(url: str, payload: dict, timeout: int = 300) -> dict:
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())


def default_answer_fn(question: str, passages_text: str, persona_style: str, seed: str) -> dict:
    """Default :8090 generation. Returns {answer, cited_ids} parsed loosely."""
    prompt = (
        f"{salt_head(seed)}\n"
        f"You are a {persona_style} research assistant. Answer using ONLY the evidence below. "
        "Cite passages as [p-XXXX] ids.\n\n"
        f"Question: {question}\n\nEvidence:\n{passages_text}\n\nAnswer:"
    )
    out = _post_json(
        f"{os.environ.get('AGORA_LLM_BASE_URL', 'http://127.0.0.1:8090/v1')}/chat/completions",
        {
            "model": os.environ.get("AGORA_LLM_MODEL", "mu_d"),
            "max_tokens": 1024,
            "temperature": 0.2,
            "messages": [{"role": "user", "content": prompt}],
        },
    )
    text = out["choices"][0]["message"].get("content") or ""
    import re

    return {"answer": text, "cited_ids": re.findall(r"\[(p-\d+)\]", text)}


def default_query_vec_fn(question: str) -> np.ndarray:
    """Default :8095 embedder (Qwen3-Embedding-0.6B). Vectors arrive
    unnormalized; L2-normalize so cosine == dot product."""
    out = _post_json(
        f"{os.environ.get('AGORA_EMBED_BASE_URL', 'http://127.0.0.1:8095/v1')}/embeddings",
        {"model": os.environ.get("AGORA_EMBED_MODEL", "qwen3-embedding-0.6b"), "input": question},
        timeout=120,
    )
    vec = np.asarray(out["data"][0]["embedding"], dtype=np.float64)
    norm = np.linalg.norm(vec)
    return vec / norm if norm else vec


JUDGE_RUBRIC = (
    "You grade a research answer against the gold passages below. "
    "Reply with exactly one digit: 2 = answer is correct and supported by the gold passages; "
    "1 = partially correct or partly unsupported; 0 = incorrect or unsupported. "
    "Digit only, no explanation."
)


def default_judge_fn(resp: dict, task: dict, gold_ids: list[str]) -> int:
    """Frozen 0-2 correctness judge on :8090. Gold passage abstracts are
    shown to the judge only (never to the answer model)."""
    passages, _ = load_corpus()
    by_id = {p["id"]: p for p in passages}
    gold_text = "\n".join(
        f"[{pid}] {by_id[pid]['title']}: {by_id[pid]['abstract'][:600]}" for pid in gold_ids if pid in by_id
    )
    prompt = (
        f"{JUDGE_RUBRIC}\n\nQuestion: {task['question']}\n\n"
        f"Gold passages:\n{gold_text}\n\nAnswer:\n{resp.get('answer', '')}"
    )
    out = _post_json(
        f"{os.environ.get('AGORA_LLM_BASE_URL', 'http://127.0.0.1:8090/v1')}/chat/completions",
        {
            "model": os.environ.get("AGORA_LLM_MODEL", "mu_d"),
            "max_tokens": 8,
            "temperature": 0.0,
            "messages": [{"role": "user", "content": prompt}],
        },
    )
    text = (out["choices"][0]["message"].get("content") or "").strip()
    m = re.search(r"\b([012])\b", text)
    return int(m.group(1)) if m else 0


def run_phase15(
    answer_fn=default_answer_fn,
    judge_fn=None,
    query_vec_fn=None,
) -> dict:
    """Run the 4-pass Phase 1.5 grid. judge_fn(answer, task, gold_ids) -> 0..2.

    query_vec_fn(question) -> np.ndarray; default embeds via :8095
    (Qwen3-0.6B). judge_fn defaults to the frozen :8090 0-2 judge.
    All three are injectable for offline testing.
    """
    if judge_fn is None:
        judge_fn = default_judge_fn
    if query_vec_fn is None:
        query_vec_fn = default_query_vec_fn
    passages, vecs = load_corpus()
    by_id = {p["id"]: p for p in passages}
    gold = {
        t["id"]: [p["id"] for p in passages if p["cluster"] == t["cluster"] and p["stratum"] == "answerable"]
        for t in TASKS
    }
    results: dict[str, dict[str, dict]] = {}
    for arm in ARMS:
        results[arm["id"]] = {}
        for task in TASKS:
            retrieved = retrieve(passages, vecs, query_vec_fn(task["question"]))
            allowed = restrict(retrieved) if arm["restricted"] else retrieved
            evidence = "\n".join(
                f"[{pid}] {by_id[pid]['title']}: {by_id[pid]['abstract'][:600]}" for pid in allowed
            )
            styles = PERSONA_STYLES[: arm["personas"]] if arm["personas"] == 3 else ("concise",)
            resp = answer_fn(task["question"], evidence, styles[0], f"{arm['id']}:{task['id']}")
            results[arm["id"]][task["id"]] = {
                "retrieved": retrieved,
                "allowed": allowed,
                "answer": resp["answer"],
                "cited_ids": resp["cited_ids"],
                "fidelity": score_fidelity(resp["cited_ids"], allowed),
                "correctness": judge_fn(resp, task, gold[task["id"]]),
            }
    scores = {arm: {t: r["correctness"] for t, r in tasks.items()} for arm, tasks in results.items()}
    return {"arms": results, "scores": scores, "flip": apply_flip_rule(scores)}
