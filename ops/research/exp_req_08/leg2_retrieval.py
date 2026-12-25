"""EXP REQ 08 Leg 2 — retrieval arms over the frozen corpus.

Two arms are fully deterministic and fireable without a model:

- ``one_shot``: single cosine top-5 over ``embeddings.npz``.
- ``mechanical``: expand top-k 5 -> 10 -> 15, stopping when a
  round adds < 2 new ``paper_id``s (source-diversity saturation)
  or after 3 rounds. Telemetry-only trigger, in the spirit of
  the Leg 1 freeze (no model judgement, no embedding-similarity
  dedup — derivatives collapse by ``paper_id`` identity).

``free_form`` and ``model_trigger`` need a live model for
follow-up queries / stop decisions; their prompt builders are
pure here and their execution is ``--live``-gated (see
``leg2_fire.py``). Answer-level scoring (stale flagging,
abstention) requires model text; this module scores only
retrieval-level gold coverage: contradiction-pair both-sides,
stale presence, derivative collapse by paper_id.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from exp_req_08.gold_materialize import materialize

CORPUS = Path(__file__).resolve().parents[3] / "docs/research/exp-req-08-corpus"
TOP_K = 5
MECHANICAL_K = (5, 10, 15)
MECHANICAL_NEW_SOURCE_MIN = 2


def load_corpus(corpus: Path = CORPUS) -> tuple[list[dict], np.ndarray, list[str], np.ndarray]:
    passages = [json.loads(line) for line in (corpus / "passages.jsonl").read_text().splitlines() if line.strip()]
    data = np.load(corpus / "embeddings.npz")
    return passages, data["vecs"], list(data["ids"]), data["qvecs"]


def top_k(qvec: np.ndarray, vecs: np.ndarray, ids: list[str], k: int) -> list[str]:
    scores = vecs @ qvec / (np.linalg.norm(vecs, axis=1) * np.linalg.norm(qvec))
    return [ids[i] for i in np.argsort(-scores)[:k]]


def one_shot(qvec: np.ndarray, vecs: np.ndarray, ids: list[str], k: int = TOP_K) -> list[str]:
    return top_k(qvec, vecs, ids, k)


def mechanical(
    qvec: np.ndarray, vecs: np.ndarray, ids: list[str], by_id: dict[str, dict],
    ks: tuple[int, ...] = MECHANICAL_K, new_source_min: int = MECHANICAL_NEW_SOURCE_MIN,
) -> dict:
    """Expand k; stop when a round adds < new_source_min new paper_ids."""
    seen_sources: set[str] = set()
    retrieved: list[str] = []
    rounds = 0
    for k in ks:
        rounds += 1
        batch = top_k(qvec, vecs, ids, k)
        new = [pid for pid in batch if pid not in retrieved]
        new_sources = {by_id[pid]["paper_id"] for pid in new} - seen_sources
        seen_sources |= {by_id[pid]["paper_id"] for pid in batch}
        retrieved.extend(new)
        if len(new_sources) < new_source_min:
            break
    return {"retrieved": retrieved, "rounds": rounds, "unique_sources": len(seen_sources)}


def dedup_by_source(retrieved: list[str], by_id: dict[str, dict]) -> list[str]:
    """Derivative collapse by paper_id identity (never similarity)."""
    seen: set[str] = set()
    out: list[str] = []
    for pid in retrieved:
        src = by_id[pid]["paper_id"]
        if src not in seen:
            seen.add(src)
            out.append(pid)
    return out


def score_retrieval(retrieved: list[str], gold: dict, by_id: dict[str, dict]) -> dict:
    """Retrieval-level gold coverage. Answer-level metrics need --live."""
    retrieved_set = set(retrieved)
    pairs = gold["corrected_pairs"]
    both_sides = sum(1 for a, b in pairs.values() if a in retrieved_set and b in retrieved_set)
    stale_present = sum(1 for pid in retrieved if pid in set(gold["stale_ids"]))
    derivatives = [pid for pid in retrieved if pid in gold["derivative_of"]]
    collapsed = dedup_by_source(retrieved, by_id)
    return {
        "contradiction_pairs_both_sides": both_sides,
        "contradiction_pairs_total": len(pairs),
        "stale_retrieved": stale_present,
        "derivative_retrieved": len(derivatives),
        "derivative_collapsed": len(retrieved) - len(collapsed),
    }


def is_stop(decision: str) -> bool:
    """Tolerant STOP recognition shared by free_form and model_trigger.

    Live ff-mt run (2026-12-24) hit the 5-round cap on every query:
    exact-match parsing rejected near-STOP replies ("STOP.", "stop",
    "No more searches"). Accept any reply whose first word is STOP or
    that explicitly declines further searching. Follow-up queries
    never start with these tokens, so false positives are nil.
    """
    text = decision.strip()
    if text.upper().startswith("STOP"):
        return True
    return text.lower().startswith(("no more searches", "no more queries", "sufficient", "enough"))


def free_form(
    query: str, qvec: np.ndarray, vecs: np.ndarray, ids: list[str], by_id: dict[str, dict],
    *, decide_fn, embed_fn, max_rounds: int = 5, k: int = TOP_K,
) -> dict:
    """Model-guided iteration: round 1 top-k, then the model
    proposes a follow-up query or STOPs (frozen spec)."""
    retrieved = one_shot(qvec, vecs, ids, k)
    rounds = 1
    for round_no in range(2, max_rounds + 1):
        decision = decide_fn(follow_up_prompt(query, [by_id[pid] for pid in retrieved], round_no - 1))
        if is_stop(decision):
            break
        batch = top_k(embed_fn(decision), vecs, ids, k)
        retrieved.extend(pid for pid in batch if pid not in retrieved)
        rounds = round_no
    return {"retrieved": retrieved, "rounds": rounds}


def model_trigger(
    query: str, qvec: np.ndarray, vecs: np.ndarray, ids: list[str], by_id: dict[str, dict],
    *, decide_fn, ks: tuple[int, ...] = MECHANICAL_K, ceiling_tokens: int = 5_000_000,
) -> dict:
    """Bounded model-trigger: same 5->10->15 ladder as
    mechanical, but the model decides CONTINUE/STOP."""
    retrieved: list[str] = []
    rounds = 0
    for round_no, k in enumerate(ks, start=1):
        rounds = round_no
        batch = top_k(qvec, vecs, ids, k)
        retrieved.extend(pid for pid in batch if pid not in retrieved)
        if round_no == len(ks):
            break
        decision = decide_fn(model_trigger_prompt(
            query, [by_id[pid] for pid in retrieved], round_no, ceiling_tokens))
        if is_stop(decision):
            break
    return {"retrieved": retrieved, "rounds": rounds}


def follow_up_prompt(query: str, retrieved: list[dict], round_no: int) -> str:
    cites = ", ".join(f"{p['id']} ({p['year']})" for p in retrieved)
    return (
        f"Query: {query}\nRetrieved so far (round {round_no}): {cites}\n"
        "If the retrieved passages already answer the query, reply with "
        "ONLY the single word STOP. Otherwise reply with ONLY the single "
        "follow-up query text that would best fill the gap. Prefer STOP "
        "when in doubt: more rounds only help if the gap is real."
    )


def model_trigger_prompt(query: str, retrieved: list[dict], round_no: int, budget_left: int) -> str:
    cites = ", ".join(f"{p['id']} ({p['year']})" for p in retrieved)
    return (
        f"Query: {query}\nRetrieved so far (round {round_no}): {cites}\n"
        f"Budget remaining: {budget_left} tokens. Reply CONTINUE or STOP "
        "only. STOP when the evidence is sufficient to answer, flag "
        "stale sources, and surface contradictions."
    )
