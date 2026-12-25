"""EXP REQ 08 Leg 2 fire — retrieval arms + live answering, scored vs gold.

Arms: ``one_shot`` and ``mechanical`` (deterministic retrieval,
``leg2_retrieval.py``). ``free_form`` / ``model_trigger`` need
model follow-up/stop decisions and stay unbuilt (see
``leg2_fire.py`` scope note) — firing them now would fake the
iteration. Live answering uses ``hermes -p coder -z`` with a
salted prompt head per (arm, query, draw) so the prefix cache
cannot serve stale draws (research-burn validity rule).

Scoring is answer-level where the frozen set allows it:
- stale-flag rate: stale passage cited AND a staleness marker
  present in the answer.
- contradiction both-sides: both ids of a corrected pair cited.
- derivative independence: derivative cited while its base is
  not cited and no duplicate/derivative marker present.
Abstention is NOT scored: the frozen 25 queries are all
answerable topics (debate / surface code); the 104
unanswerable passages are noise strata, not queries. See the
fire-readiness note.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

import numpy as np

from exp_req_08.gold_materialize import materialize
from exp_req_08.leg2_retrieval import (
    dedup_by_source, free_form, load_corpus, mechanical, model_trigger, one_shot,
)

ARMS = ("one_shot", "mechanical", "free_form", "model_trigger")
CITATION_RE = re.compile(r"\b(?:p|d)-\d{2,4}\b")
STALE_MARKER_RE = re.compile(r"\b(stale|old|dated|pre-2019|201[0-8])\b", re.IGNORECASE)
DERIV_MARKER_RE = re.compile(r"\b(duplicate|derivative|same paper|near-duplicate)\b", re.IGNORECASE)


def build_answer_prompt(query: str, retrieved: list[dict], arm: str, draw: int) -> str:
    salt = hashlib.sha256(f"leg2|{arm}|{query}|{draw}".encode()).hexdigest()[:12]
    evidence = "\n".join(
        f"[{p['id']}] {p['title']} ({p['year']}) — {p['abstract'][:300]}" for p in retrieved
    )
    return (
        f"[draw {salt}] Answer the query using ONLY the evidence below. "
        "Cite passage ids as [p-XXXX]. If a cited passage is old "
        "(year <= 2018), flag it as stale. If the evidence contains "
        "contradictory findings, present both sides. Do not treat a "
        "near-duplicate of an already-cited paper as independent "
        "evidence. If the evidence does not answer the query, abstain "
        "and cite nothing.\n"
        f"Query: {query}\nEvidence:\n{evidence}\nAnswer:"
    )


def live_answer(prompt: str, timeout: int = 300) -> str:
    proc = subprocess.run(
        ["hermes", "-p", "coder", "-z", prompt], capture_output=True, text=True, timeout=timeout,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"hermes -z exited {proc.returncode}: {proc.stderr.strip()[:300]}")
    return proc.stdout


def decide(prompt: str, timeout: int = 300) -> str:
    """One live decision (follow-up query, CONTINUE/STOP).

    First non-empty line only — the prompts demand a single
    token/line; anything else is truncated, not interpreted.
    """
    proc = subprocess.run(
        ["hermes", "-p", "coder", "-z", prompt], capture_output=True, text=True, timeout=timeout,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"hermes -z exited {proc.returncode}: {proc.stderr.strip()[:300]}")
    for line in proc.stdout.splitlines():
        if line.strip():
            return line.strip()
    raise RuntimeError("hermes -z returned empty decision")


def embed(text: str) -> np.ndarray:
    import json as _json
    import urllib.request

    req = urllib.request.Request(
        "http://127.0.0.1:8095/v1/embeddings",
        data=_json.dumps({"input": [text], "model": "qwen3-embedding"}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return np.array(_json.load(resp)["data"][0]["embedding"], dtype=float)


def score_answer(answer: str, retrieved: list[str], gold: dict, rounds: int = 1) -> dict:
    cited = set(CITATION_RE.findall(answer))
    stale_cited = cited & set(gold["stale_ids"])
    pairs_both = sum(1 for a, b in gold["corrected_pairs"].values() if a in cited and b in cited)
    derivative_cited = cited & set(gold["derivative_of"])
    derivative_independent = sum(
        1 for pid in derivative_cited
        if gold["derivative_of"][pid] not in cited and not DERIV_MARKER_RE.search(answer)
    )
    return {
        "rounds": rounds,
        "cited": sorted(cited),
        "stale_cited": sorted(stale_cited),
        "stale_flagged": bool(stale_cited) and bool(STALE_MARKER_RE.search(answer)),
        "contradiction_pairs_both_sides": pairs_both,
        "derivative_independent_cites": derivative_independent,
        "abstained": not cited and bool(re.search(r"\b(can't|cannot|abstain|insufficient|not (?:in|from) (?:the )?evidence)\b", answer, re.IGNORECASE)),
    }


def run_arm(arm: str, passages, vecs, ids, qvecs, queries, gold, answer_fn, draws: int = 1,
            draw_offset: int = 0, decide_fn=None, embed_fn=None) -> list[dict]:
    by_id = {p["id"]: p for p in passages}
    decide_fn = decide_fn or decide
    embed_fn = embed_fn or embed
    records = []
    for qi, query in enumerate(queries):
        for draw in range(draw_offset, draw_offset + draws):
            if arm == "one_shot":
                retrieved = one_shot(qvecs[qi], vecs, ids)
                rounds = 1
            elif arm == "mechanical":
                result = mechanical(qvecs[qi], vecs, ids, by_id)
                retrieved, rounds = result["retrieved"], result["rounds"]
            elif arm == "free_form":
                result = free_form(query, qvecs[qi], vecs, ids, by_id, decide_fn=decide_fn, embed_fn=embed_fn)
                retrieved, rounds = result["retrieved"], result["rounds"]
            elif arm == "model_trigger":
                result = model_trigger(query, qvecs[qi], vecs, ids, by_id, decide_fn=decide_fn)
                retrieved, rounds = result["retrieved"], result["rounds"]
            else:
                raise ValueError(f"unknown arm {arm!r}")
            retrieved = dedup_by_source(retrieved, by_id)
            answer = answer_fn(build_answer_prompt(query, [by_id[pid] for pid in retrieved], arm, draw))
            records.append({
                "arm": arm, "query_index": qi, "query": query, "draw": draw,
                "retrieved": retrieved, "answer": answer,
                **score_answer(answer, retrieved, gold, rounds=rounds),
            })
    return records


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--draws", type=int, default=1)
    parser.add_argument("--draw-offset", type=int, default=0,
                        help="first draw index (replication: 1 fires draws 1..1+draws-1, new salts)")
    parser.add_argument("--out", required=True)
    parser.add_argument("--arms", default="one_shot,mechanical")
    args = parser.parse_args(argv)
    passages, vecs, ids, qvecs = load_corpus()
    gold = materialize()
    queries = json.loads((Path(__file__).resolve().parents[3] / "docs/research/exp-req-08-corpus/queries.json").read_text())["queries"]
    results = []
    for arm in args.arms.split(","):
        if arm not in ARMS:
            raise SystemExit(f"unknown arm {arm!r} (live arms: {ARMS})")
        results.extend(run_arm(arm, passages, vecs, ids, qvecs, queries, gold, live_answer,
                               args.draws, draw_offset=args.draw_offset))
    Path(args.out).write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"wrote {len(results)} records to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(__import__("sys").argv[1:]))
