#!/usr/bin/env python3
"""a-1 Tier-2-existence — Arm A/B/C runner (fresh :8090 single-agent completions).

Arm D (T2 debate) is run SEPARATELY via the proven debate driver
(`debate_session.py`, one debate per task-seed). THIS runner does the three
single-agent arms over the frozen charter-based evidence packs:

  A  (T0)   1 completion per (task,seed).
  B  (T1)   k independent completions + majority aggregation.
  C  (T1+)  B + one self-critique pass on the majority answer (may revise once).

Budget matching (protocol §4): k is SIZED so each of A/B/C lands within ±10%
of Arm D's per-task total completion tokens (D's budget = the fresh D-pilot,
seed 0). k is an INPUT here (from `size_k.py` after the D-pilot) — this runner
does not decide it.

Contention-tolerance (motion-17 rule): a-1's metrics are decision-correctness
+ completion-tokens — BEHAVIOR-based, not wall-clock. A completion is only
dropped if it hard-fails (no answer / timeout); effective tok/s is recorded
for the contamination log but is NOT a-1's metric, so light :8090 sharing
does not invalidate it. (Fire still requires the exclusive slot per the >=1h
GPU rule.)

Output: results.jsonl (one record per completion) + arm summary. Resumable:
re-running skips (arm,task,seed,gen) already present.

Usage:
  python3 run_tier2_abc.py --arms A B C --k 17 --seeds 3 [--tasks <id> ...]
                           [--limit <n>] [--dry-run]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent            # .../agora/ops/research/tier2-ablation
RESEARCH = HERE.parent                            # .../agora/ops/research
PACKS = RESEARCH / "tier2-existence-evidence"
MANIFEST = RESEARCH / "tier2-existence-manifest.json"
OUT = HERE / "results.jsonl"

BASE = "http://127.0.0.1:8090/v1/chat/completions"
MODEL = "qwen3.8-27b-code"
MAX_TOKENS = 3000          # per sample: enough for a reasoned verdict, bounded
TIMEOUT_S = 900            # 15-min client timeout: :8090 is a SINGLE shared slot
                           # (agent inference + other burns queue behind it); a
                           # 300s timeout died the whole pilot on one queue stall
                           # (2026-12-11, after 26 healthy completions).
RETRIES = 3                # retry timeouts/HTTP 5xx; 4xx fail immediately
STARTUP_SLOT_WAIT_S = 300  # at startup, wait (bounded) for the slot to be free

# The system framing is IDENTICAL across arms (protocol §4: only the number of
# reasoning generations differs, not the framing).
SYSTEM = (
    "You are a rigorous research analyst answering a single bounded "
    "hypothesis-evaluation question. You are given a fixed evidence pack; "
    "there is NO live search. Reason ONLY over the pack. Give a decision "
    "answer first (one short line starting with 'DECISION: '), then 2-4 "
    "sentences of justification grounded in the pack. Be decisive: the "
    "question has one best decision among the options named in it."
)


# ---------------------------------------------------------------------------
def load_manifest() -> dict:
    return json.loads(MANIFEST.read_text())


def load_d_budget() -> dict[str, int]:
    """Per-task Arm D completion-token budget (the fresh re-run's expected
    cost). Sourced from d_budget_reference.json (DB-derived, frozen)."""
    try:
        ref = json.loads((HERE / "d_budget_reference.json").read_text())
        return {r["task_id"]: r["d_completion_tokens"] for r in ref["per_task"]}
    except FileNotFoundError:
        return {}


def size_k(d_budget: int, per_sample: int, floor: int = 3, cap: int = 60) -> int:
    """Protocol §4: size k so a B/C task lands within ±10% of D's budget.
    k = round(D / per_sample), clamped to [floor, cap]."""
    k = round(d_budget / per_sample)
    return max(floor, min(cap, k))


def pack_text(tid: str) -> str:
    return (PACKS / tid / "pack.md").read_text()


def _one_completion(prompt: str, seed: int, tag: str, max_tokens: int) -> dict:
    body = json.dumps({
        "model": MODEL, "max_tokens": max_tokens,
        # seed is NOT honored by llama.cpp chat here; we vary a per-gen salt in
        # the user message for independent draws (protocol: k independent draws).
        "temperature": 1.0, "top_p": 0.95,
        "messages": [{"role": "system", "content": SYSTEM},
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
    prompt_tok = u.get("prompt_tokens", 0) or 0
    content = data["choices"][0]["message"]["content"] or ""
    return {"content": content, "wall_s": round(wall, 2),
            "prompt_tokens": prompt_tok, "completion_tokens": comp,
            "tok_s": round(comp / wall if wall > 0 else 0.0, 2),
            "finish": data["choices"][0].get("finish_reason"), "tag": tag,
            "seed": seed}


def complete(prompt: str, seed: int, tag: str, max_tokens: int = MAX_TOKENS,
             dry: bool = False) -> dict:
    if dry:
        return {"content": "DECISION: [dry-run stub answer]", "wall_s": 0.0,
                "prompt_tokens": 0, "completion_tokens": 0, "tok_s": 0.0,
                "finish": "stop", "tag": tag, "seed": seed, "dry": True}
    # :8090 is a single shared slot. Timeouts/5xx are RETRIED (a draw queued
    # behind agent inference must not die the run); 4xx are deterministic
    # (bad request) and fail immediately.
    last = None
    for attempt in range(1, RETRIES + 1):
        try:
            return _one_completion(prompt, seed, tag, max_tokens)
        except urllib.error.HTTPError as e:
            if 400 <= e.code < 500:
                raise
            last = e
        except (TimeoutError, urllib.error.URLError, OSError) as e:
            last = e
        if attempt < RETRIES:
            wait_s = 60 * attempt
            print(f"  [{tag}] attempt {attempt}/{RETRIES} failed "
                  f"({type(last).__name__}: {last}); slot is shared — "
                  f"waiting {wait_s}s before retry")
            time.sleep(wait_s)
    raise RuntimeError(f"completion {tag} failed after {RETRIES} attempts: {last}")


def wait_for_slot() -> None:
    """Bounded startup wait for :8090 to be free (requests_processing == 0),
    so the first draw does not queue behind an in-flight request and inflate
    the R1 effective tok/s read of the frozen matrix."""
    deadline = time.time() + STARTUP_SLOT_WAIT_S
    while time.time() < deadline:
        try:
            with urllib.request.urlopen("http://127.0.0.1:8090/metrics",
                                        timeout=5) as r:
                m = r.read().decode()
            rproc = 0
            for line in m.splitlines():
                if line.startswith("requests_processing"):
                    rproc = int(line.split()[-1])
            if rproc == 0:
                print("  slot free at startup")
                return
            print(f"  :8090 busy at startup (requests_processing={rproc}); "
                  f"waiting up to {STARTUP_SLOT_WAIT_S}s")
            time.sleep(30)
        except (OSError, ValueError) as e:
            # Router /metrics is model-scoped (400 without a model selector);
            # the slot check is advisory only — proceed rather than burn the
            # whole startup budget on a probe the router cannot answer.
            print(f"  :8090 metrics unreachable ({e}); proceeding "
                  "(slot check is advisory — router /metrics is model-scoped)")
            return
    print("  WARNING: slot still busy after startup wait — proceeding "
          "(R1 may understate the true rate; note it in the readout)")


def salt(tid: str, seed: int, gen: int) -> str:
    """Per-draw salt so the k draws are genuinely independent (llama.cpp does
    not expose a seed in this chat path; varying the prompt is the lever)."""
    return f"\n\n[draw {gen} · seed {seed} · task {tid}]"


def extract_decision(text: str) -> str | None:
    """Pull the 'DECISION: ...' line if present, else the first line."""
    m = re.search(r"(?im)^\s*DECISION:\s*(.+)$", text)
    if m:
        return m.group(1).strip()
    for line in text.strip().splitlines():
        line = line.strip()
        if line:
            return line
    return None


def full_answer_text(text: str) -> str:
    """The arm's full committed answer (the 'DECISION:' line + justification),
    used for scoring so A/B/C are graded on their whole reasoning — symmetric
    with Arm D, whose graded text is the full synthesis body. (Grading the
    one-line decision only would systematically favor D for free.)"""
    return (text or "").strip()


def normalize_answer(ans: str | None) -> str:
    """Gold-blind normalization for majority clustering. Lowercases, strips
    markdown/quotes, collapses whitespace, trims punctuation, and drops
    common lead-in words ('the', 'a', 'option' kept — option letters are
    signal). Deterministic: same normalized string == same cluster."""
    if not ans:
        return ""
    s = ans.strip().lower()
    s = re.sub(r"[*_`#>]+", " ", s)
    s = re.sub(r"^\s*(the|a|an|my|final|answer|decision|:)?\s*", "", s)
    s = re.sub(r"\s+", " ", s)
    s = s.strip(" .,:;!?\"'")
    return s


def majority(votes: list[str | None]) -> tuple[str, int, bool]:
    """Majority over the k draw-answers via normalized clustering.
    Cluster key = normalize_answer(); the winning cluster is the largest
    (ties broken by first-seen, k is odd so ties are rare). Returns
    (representative_answer, cluster_count, unanimous). The representative is
    the most common raw string within the winning cluster."""
    clusters: dict[str, list[str]] = {}
    order: list[str] = []
    for v in votes:
        if v is None:
            continue
        key = normalize_answer(v)
        if not key:
            continue
        if key not in clusters:
            clusters[key] = []
            order.append(key)
        clusters[key].append(v)
    if not clusters:
        return ("", 0, False)
    # largest cluster; ties -> first-seen (stable)
    best_key = max(order, key=lambda k: len(clusters[k]))
    members = clusters[best_key]
    # representative = most common raw form (ties -> first)
    raw_tally: dict[str, int] = {}
    for m in members:
        raw_tally[m] = raw_tally.get(m, 0) + 1
    rep = max(raw_tally.items(), key=lambda kv: kv[1])[0]
    n_valid = sum(len(c) for c in clusters.values())
    return (rep, len(members), len(members) == n_valid)


def existing_keys() -> set[tuple]:
    keys = set()
    if OUT.exists():
        for line in OUT.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                keys.add((r["arm"], r["task_id"], r["seed"], r.get("gen")))
    return keys


def append_record(rec: dict) -> None:
    with OUT.open("a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def run_arm(arm: str, tid: str, seed: int, k: int, done: set[tuple],
            dry: bool, limit: int, max_tokens: int) -> list[dict]:
    task = next(t for t in load_manifest()["tasks"] if t["id"] == tid)
    pack = pack_text(tid)
    prompt = f"## Task\n{task['question']}\n\n## Evidence pack\n{pack}"
    recs: list[dict] = []

    def emit(base_rec: dict) -> None:
        if not dry:
            append_record(base_rec)
        else:
            print(f"  [dry] {arm} {tid} seed{seed} gen={base_rec.get('gen')}")
        recs.append(base_rec)

    if arm == "A":
        key = ("A", tid, seed, None)
        if key not in done:
            resp = complete(prompt, seed, "A", max_tokens, dry)
            full = full_answer_text(resp["content"])
            emit({"arm": "A", "task_id": tid, "difficulty": task["difficulty"],
                  "seed": seed, "gen": None, "k": 1,
                  "completion": resp,
                  "answer": extract_decision(resp["content"]),
                  "full": full})
        return recs

    # B / C: k samples. (votes = decision lines for majority clustering;
    # votes_full = full committed text, so the arm's final answer is graded on
    # its whole reasoning, symmetric with Arm D's synthesis body.)
    votes: list[str | None] = []
    votes_full: list[str] = []
    for g in range(k):
        key = (arm, tid, seed, g)
        if key in done:
            # reload an already-run draw
            for line in OUT.read_text().splitlines():
                r = json.loads(line)
                if (r["arm"], r["task_id"], r["seed"], r.get("gen")) == key:
                    votes.append(r["answer"])
                    votes_full.append(r.get("full") or r["answer"] or "")
                    break
            continue
        if limit and g >= limit:
            break
        # Salt PREPENDED (2026-12-15, ARA-Phase-2 cache rule): llama.cpp's
        # prefix cache matches the prompt HEAD, so an appended salt would
        # serve draws 2..k from a warm cache and poison the pilot's R1
        # tok/s readout. Head-salt makes each draw a true cold prefill.
        resp = complete(salt(tid, seed, g) + prompt, seed, f"{arm}-{g}", max_tokens, dry)
        ans = extract_decision(resp["content"])
        emit({"arm": arm, "task_id": tid, "difficulty": task["difficulty"],
              "seed": seed, "gen": g, "k": k, "completion": resp,
              "answer": ans, "full": full_answer_text(resp["content"])})
        votes.append(ans)
        votes_full.append(full_answer_text(resp["content"]))

    if arm == "B":
        winner, cnt, unan = majority(votes)
        # Full committed text for the majority arm: the representative decision
        # line + the supporting justifications of the winning draws (keeps the
        # scoring text on par with D's synthesis length, without inventing text).
        majority_full = "\n".join(
            f for v, f in zip(votes, votes_full)
            if v is not None and v.strip().lower() == winner.strip().lower())
        emit({"arm": "B", "task_id": tid, "difficulty": task["difficulty"],
              "seed": seed, "gen": "__aggregate__", "k": k,
              "completion": {"completion_tokens": 0, "prompt_tokens": 0,
                             "wall_s": 0, "note": "majority over k draws"},
              "answer": winner, "full": majority_full,
              "majority_count": cnt, "unanimous": unan})
        return recs

    # arm == C: critique pass on the majority answer, may revise once.
    winner, cnt, unan = majority(votes)
    crit_prompt = (
        f"You aggregated {len(votes)} independent answers to this task; the "
        f"MAJORITY answer is:\n\"{winner}\"\n\nRe-examine it: find a "
        f"counterexample in the evidence pack, or check the load-bearing step. "
        f"If the majority is wrong, revise. End with 'DECISION: <your final "
        f"answer>' (keep the majority if it holds).\n\n## Task\n{task['question']}"
        f"\n\n## Evidence pack\n{pack}"
    )
    key = ("C", tid, seed, "__critique__")
    if key not in done:
        resp = complete(crit_prompt, seed, "C-crit", max_tokens, dry)
        crit_ans = extract_decision(resp["content"]) or winner
        emit({"arm": "C", "task_id": tid, "difficulty": task["difficulty"],
              "seed": seed, "gen": "__critique__", "k": k,
              "completion": resp,
              "answer": crit_ans, "full": full_answer_text(resp["content"]),
              "pre_critique_majority": winner,
              "critique_changed": (crit_ans.strip().lower() != winner.strip().lower()),
              "majority_count": cnt, "unanimous": unan})
    return recs


def main() -> int:
    global MODEL
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--arms", nargs="+", default=["A", "B", "C"],
                    choices=["A", "B", "C"])
    ap.add_argument("--k", type=int, default=0,
                    help="fixed samples for B/C. 0 (default) = per-task k from "
                         "the D budget reference (protocol §4 budget-match).")
    ap.add_argument("--per-sample-tokens", type=int, default=3000,
                    help="est. completion tokens/sample used to size per-task k")
    ap.add_argument("--model", default=MODEL,
                    help="model id on :8090 (default: qwen3.8-27b-code; "
                         "use mu_d for the post-migration re-baseline)")
    ap.add_argument("--max-tokens", type=int, default=MAX_TOKENS)
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--tasks", nargs="*", default=None, help="subset of task ids")
    ap.add_argument("--limit", type=int, default=0, help="max draws per task (smoke test)")
    ap.add_argument("--out", default=None,
                    help="output file (default results.jsonl). Use a SEPARATE file "
                         "for the pilot: resumption is keyed on (arm,task,seed,gen), "
                         "NOT k, so pilot rows would be skipped in the budget-matched "
                         "full run and silently break the C-vs-D gate.")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--show-plan", action="store_true",
                    help="print the per-task k + estimated cost, then exit")
    args = ap.parse_args()

    if args.out:
        global OUT
        OUT = Path(args.out)
    MODEL = args.model

    tasks = load_manifest()["tasks"]
    if args.tasks:
        tasks = [t for t in tasks if t["id"] in set(args.tasks)]
    d_budget = load_d_budget()

    # Per-task k: fixed if given, else sized to the D budget (§4).
    FALLBACK_K = 17  # used only if a task lacks a D budget entry (shouldn't happen)
    def k_for(tid: str) -> int:
        if args.k:
            return args.k
        db = d_budget.get(tid)
        return size_k(db, args.per_sample_tokens) if db else FALLBACK_K

    # show-plan: cost preview (no GPU)
    if args.show_plan:
        total = 0
        print(f"{'task':8s} {'diff':8s} {'D budget':>9s} {'k':>4s} "
              f"{'A tok':>8s} {'B tok':>8s} {'C tok':>8s}")
        for t in tasks:
            k = k_for(t["id"])
            db = d_budget.get(t["id"], 0)
            a_t = args.max_tokens
            b_t = k * args.per_sample_tokens
            c_t = b_t + args.per_sample_tokens
            total += a_t + b_t + c_t
            print(f"{t['id']:8s} {t['difficulty']:8s} {db:9d} {k:4d} "
                  f"{a_t:8d} {b_t:8d} {c_t:8d}")
        print(f"\nA/B/C estimated completion tokens (3 seeds): {total*3:,}")
        print(f"(Arm D is run separately via the debate driver: {d_budget and sum(d_budget.values())*3:,} over 36 fresh debates)")
        return 0

    done = existing_keys()
    if not args.dry_run:
        wait_for_slot()
    t_start = time.time()
    n_new = 0
    for arm in args.arms:
        for t in tasks:
            k = k_for(t["id"])
            for seed in range(args.seeds):
                before = len(done)
                run_arm(arm, t["id"], seed, k, done, args.dry_run,
                        args.limit, args.max_tokens)
                done = existing_keys()
                n_new += max(0, len(done) - before)
                if not args.dry_run:
                    mins = (time.time() - t_start) / 60
                    print(f"  {arm} {t['id']} seed{seed} (k={k}) done  "
                          f"({mins:.1f} min elapsed)")
    print(f"\n{'DRY-RUN ' if args.dry_run else ''}a-1 A/B/C runner: {n_new} new records, "
          f"seeds={args.seeds}, tasks={len(tasks)}, k={'fixed '+str(args.k) if args.k else 'per-task (D-budget)'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
