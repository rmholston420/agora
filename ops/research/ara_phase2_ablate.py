"""ARA Phase 2 — arm ablation runner (Motion 05, protocol §3/§5/§6).

Single-variable: only the evidence-delivery route varies across arms
(a=retrieval, b=fill, c=adaptive). Grounded in the real MAD-paper corpus
(ops/research/ara_phase2_cases.json).

TWO execution paths:
* `--dry-run` (DEFAULT, lane-safe, ZERO :8090): corpus-integrity check
  (every required_source exists, passage counts sane) + a REAL
  retrieval-coverage check — for each case it runs the production RRF
  hybrid (FTS leg + vector leg via :8095, RRF_K=60, pool=100, top-k) as
  read-only SQL and reports what fraction of the case's required_sources
  the retrieval arm would surface. This decides whether arm (a) can win at
  all (protocol §5: retrieval must hit >=90% source-supported accuracy,
  which requires it to REACH the required sources). No :8090, no debate
  impact — safe to run while motion 10 holds the slot.
* `--fire`: the :8090 burn. Reuses the Phase 1 fail-closed exclusive-slot
  gate (slot free, model identity, no live round state, GPU context, CUDA
  ISA). Per case x arm x draw: build the arm's prompt, send a completion,
  snapshot /metrics before/after for the real prefill/decode cost, apply
  the cache guard (cached/prompt <2%), record the answer + usage. n>=3
  per cell (protocol §4.4). Answer scoring against the frozen gold is a
  separate `--score` pass (read-only; Bolt :8092 is the 2nd reader).

The FTS/vector leg SQL here MIRRORS backend/src/agora/services/library.py
(_fts_leg / _vector_leg, _fuse_rrf, RRF_K=60, HYBRID_LEG_POOL=100) so the
coverage check measures the real production retrieval, not a re-implementation.
The in-room visibility filter (_principal_visible_version_ids) is an
orthogonal concern and is NOT applied here: this is a corpus-level
mechanism check, so it queries the full corpus (all source_versions).

Usage (from backend/ or any dir — path-independent):
    uv run python ../ops/research/ara_phase2_ablate.py            # dry-run (default)
    uv run python ../ops/research/ara_phase2_ablate.py --dry-run
    uv run python ../ops/research/ara_phase2_ablate.py --fire     # :8090 burn (fail-closed)
    uv run python ../ops/research/ara_phase2_ablate.py --score    # score recorded answers
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:8090"
MODEL = "qwen3.8-27b-code"
EMBED_BASE = "http://127.0.0.1:8095"
REPO = Path(__file__).resolve().parents[2]
CASES = REPO / "ops" / "research" / "ara_phase2_cases.json"
OUT = REPO / "ops" / "research" / "ara-ablation" / "results.jsonl"
PG = ["docker", "exec", "-e", "PGUSER=agora", "agora-app-postgres", "psql", "-d", "agora", "-tA"]

# Mirror library.py production constants (single source of truth, kept in lockstep).
RRF_K = 60
HYBRID_LEG_POOL = 100
RETRIEVAL_K = 8  # library_search default top-k for the retrieval arm (ADR-0036)
MAX_TOKENS = 2048  # completion budget (the answers are synthesis, not filler)
CACHE_GUARD = 0.02

# ---- :8090 /metrics (Phase 1 pattern, reused) ---------------------------------
_METRIC_FIELDS = {
    "prompt_tokens": "llamacpp:prompt_tokens_total",
    "prompt_seconds": "llamacpp:prompt_seconds_total",
    "gen_tokens": "llamacpp:tokens_predicted_total",
    "gen_seconds": "llamacpp:tokens_predicted_seconds_total",
    "processing": "llamacpp:requests_processing",
}


def _get_metrics() -> dict[str, float]:
    with urllib.request.urlopen(f"{BASE}/metrics", timeout=10) as r:
        body = r.read().decode()
    out: dict[str, float] = {}
    for key, line in _METRIC_FIELDS.items():
        m = re.search(rf"^{re.escape(line)} ([0-9.eE+-]+)\s*$", body, re.MULTILINE)
        if m:
            out[key] = float(m.group(1))
    return out


def _psql(sql: str) -> str:
    return subprocess.run(PG + ["-c", sql], check=True, capture_output=True, text=True, timeout=60).stdout


def _embed(text: str) -> list[float]:
    req = urllib.request.Request(
        f"{EMBED_BASE}/v1/embeddings",
        data=json.dumps({"model": "local", "input": text}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)["data"][0]["embedding"]


# ---- production RRF retrieval (read-only, mirrors library.py) ----------------
# NOTE: the legs return IDs + ordinal only (UUIDs/ints — no newlines, no pipes),
# because psql -tA output is line-split and a passage's `text` contains
# newlines (a full-text column would fragment a logical row across lines).
# Full text is fetched separately via _passage_text when needed (the fire prompt).
def _passage_text(pid: str) -> str:
    return _psql(f"select p.text from passages p where p.id='{pid}';").strip()


def _passage_source(pid: str) -> str:
    return _psql(
        "select s.id::text from passages p "
        "join source_versions sv on sv.id=p.source_version_id "
        f"join sources s on s.id=sv.source_id where p.id='{pid}';"
    ).strip()


def _fts_leg(query: str, limit: int) -> list[dict]:
    """tsquery match + ts_rank_cd DESC, tie-break passage id (full corpus)."""
    qq = query.replace("'", "''")
    sql = (
        "select p.id::text, s.id::text, p.ordinal from passages p "
        "join source_versions sv on sv.id=p.source_version_id "
        "join sources s on s.id=sv.source_id "
        f"where p.tsv @@ websearch_to_tsquery('english', '{qq}') "
        f"order by ts_rank_cd(p.tsv, websearch_to_tsquery('english', '{qq}')) desc, p.id "
        f"limit {limit};"
    )
    out = _psql(sql)
    hits = []
    for line in out.splitlines():
        if not line.strip():
            continue
        pid, sid, ordinal = line.split("|")
        hits.append({"passage_id": pid, "source_id": sid, "ordinal": int(ordinal)})
    return hits


def _vector_leg(query: str, limit: int) -> list[dict] | None:
    v = _embed(query)
    lit = "[" + ",".join(repr(float(x)) for x in v) + "]"
    # psql -tA has no bind params; inline the literal (floats only — safe).
    sql = (
        "select p.id::text, s.id::text, p.ordinal from passages p "
        "join source_versions sv on sv.id=p.source_version_id "
        "join sources s on s.id=sv.source_id "
        "where p.embedding is not null "
        f"order by p.embedding <=> CAST('{lit}' AS vector), p.id limit {limit};"
    )
    out = _psql(sql)
    hits = []
    for line in out.splitlines():
        if not line.strip():
            continue
        pid, sid, ordinal = line.split("|")
        hits.append({"passage_id": pid, "source_id": sid, "ordinal": int(ordinal)})
    return hits


def _fuse_rrf(*legs: list[dict]) -> list[dict]:
    scores: dict[str, float] = {}
    rows: dict[str, dict] = {}
    for leg in legs:
        for rank, hit in enumerate(leg, start=1):
            pid = str(hit["passage_id"])
            scores[pid] = scores.get(pid, 0.0) + 1.0 / (RRF_K + rank)
            rows.setdefault(pid, hit)
    ordered = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    return [{**rows[pid], "rrf_score": score} for pid, score in ordered]


def _retrieval(query: str, k: int = RETRIEVAL_K, pool: int = HYBRID_LEG_POOL) -> list[dict]:
    fts = _fts_leg(query, pool)
    try:
        vec = _vector_leg(query, pool)
    except Exception:  # noqa: BLE001  (embed leg down -> degrade to FTS, mirror library.py)
        vec = None
    if vec is None:
        return fts[:k]
    return _fuse_rrf(fts, vec)[:k]


# ---- dry-run: corpus integrity + retrieval coverage (ZERO :8090) --------------
def _dry_run() -> dict[str, object]:
    cases = json.loads(CASES.read_text())["cases"]
    case_reports: list[dict[str, object]] = []
    reds: list[str] = []
    for c in cases:
        req = c["required_sources"]
        # corpus integrity: each required source exists + passage count
        sql = (
            "select s.id::text, count(p.id) from sources s "
            "join source_versions sv on sv.source_id=s.id "
            "left join passages p on p.source_version_id=sv.id "
            f"where s.id in ({','.join(repr(r) for r in req)}) group by s.id;"
        )
        present = dict(
            (ln.split("|")[0], int(ln.split("|")[1])) for ln in _psql(sql).splitlines() if ln.strip()
        )
        missing = [r for r in req if r not in present]
        # retrieval coverage: does the fused top-k surface the required sources?
        hits = _retrieval(c["query"])
        surfaced = {h["source_id"] for h in hits}
        covered = [r for r in req if r in surfaced]
        case_reports.append(
            {
                "id": c["id"],
                "type": c["type"],
                "required": len(req),
                "missing_from_corpus": missing,
                "passages_by_source": {r: present.get(r, 0) for r in req},
                "retrieval_topk": RETRIEVAL_K,
                "surfaced_sources": sorted(surfaced),
                "required_surfaced": covered,
                "coverage": round(len(covered) / max(1, len(req)), 3),
            }
        )
        cov = round(len(covered) / max(1, len(req)), 3)
        if missing:
            reds.append(f"{c['id']}: missing sources {missing}")
        if cov < 1.0:
            reds.append(f"{c['id']}: retrieval coverage {cov} < 1.0 (arm a can't win)")
    return {"cases": case_reports, "go": not reds, "reds": reds}


# ---- fire: :8090 burn (fail-closed, Phase 1 gate reused) ----------------------
def _preflight() -> list[str]:
    reds: list[str] = []
    try:
        with urllib.request.urlopen(f"{BASE}/v1/models", timeout=10) as r:
            models = [m["id"] for m in json.load(r)["data"]]
        if MODEL not in models:
            reds.append(f"model mismatch: {models}")
    except Exception as exc:  # noqa: BLE001
        reds.append(f":8090 not serving: {exc!r}")
        return reds
    m = _get_metrics()
    if m.get("processing", 0) != 0:
        reds.append(f"slot busy at gate: requests_processing={m['processing']}")
    try:
        runs = _psql("select count(*) from runs where state in ('active','awaiting_operator');").strip()
        acts = _psql("select count(*) from activations where state in ('queued','running');").strip()
        if int(runs or -1) != 0 or int(acts or -1) != 0:
            reds.append(f"live round state: runs={runs} activations={acts}")
    except Exception as exc:  # noqa: BLE001
        reds.append(f"DB state unreadable: {exc!r}")
    try:
        apps = (
            subprocess.run(
                ["nvidia-smi", "--query-compute-apps=pid,used_memory", "--format=csv,noheader"],
                check=False,
                capture_output=True,
                text=True,
                timeout=15,
            )
            .stdout.strip()
            .splitlines()
        )
        big = [a for a in apps if int(a.split(",")[1].split()[0]) > 10000]
        if len(big) != 1:
            reds.append(f"expected one big GPU context, got: {apps}")
    except Exception as exc:  # noqa: BLE001
        reds.append(f"nvidia-smi unavailable: {exc!r}")
    cuda = subprocess.run(
        ["grep", "-E", "^GGML_CUDA:", str(Path.home() / "llama.cpp" / "build-cuda" / "CMakeCache.txt")],
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    ).stdout.strip()
    if cuda != "GGML_CUDA:BOOL=ON":
        reds.append(f"build-cuda GGML_CUDA not ON: {cuda!r}")
    return reds


def _full_doc_text(source_id: str) -> str:
    sql = (
        "select p.text from passages p join source_versions sv on sv.id=p.source_version_id "
        f"where sv.source_id='{source_id.replace(chr(39), chr(39) * 2)}' order by p.ordinal;"
    )
    return "\n\n".join(ln for ln in _psql(sql).splitlines() if ln.strip())


def _arm_prompt(arm: str, case: dict) -> str:
    q = case["query"]
    if arm == "retrieval":
        hits = _retrieval(q)
        snippets = "\n\n".join(f"[{h['source_id'][:8]}] {_passage_text(h['passage_id'])}" for h in hits)
        return (
            "Answer using ONLY the retrieved passages below (cite by [source]). "
            f"Question: {q}\n\nRetrieved passages:\n{snippets}"
        )
    if arm == "fill":
        docs = "\n\n---\n\n".join(_full_doc_text(sid) for sid in case["required_sources"])
        return f"Answer using the full document(s) below. Question: {q}\n\nDocument(s):\n{docs}"
    # adaptive: gate on the Phase 1 curve — fill only the single-source long
    # static doc when its length exceeds the break-even (5k); else retrieve.
    if (
        len(case["required_sources"]) == 1
        and case["type"].startswith("single-doc")
        and not case["type"].endswith("control")
    ):
        return _arm_prompt("fill", case)
    return _arm_prompt("retrieval", case)


def _existing(out: Path) -> set[tuple[str, str, int]]:
    if not out.exists():
        return set()
    done = set()
    for line in out.read_text().splitlines():
        if line.strip():
            rec = json.loads(line)
            done.add((rec["case"], rec["arm"], rec["draw"]))
    return done


def _fire(draws: int) -> None:
    reds = _preflight()
    if reds:
        print(json.dumps({"ABORT": True, "reds": reds}, indent=2))
        sys.exit(1)
    cases = json.loads(CASES.read_text())["cases"]
    arms = json.loads(CASES.read_text())["meta"]["arms"]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    done = _existing(OUT)
    for case in cases:
        for arm in arms:
            for d in range(1, draws + 1):
                if (case["id"], arm, d) in done:
                    print(f"  skip {case['id']}/{arm} draw {d}", flush=True)
                    continue
                prompt = _arm_prompt(arm, case)
                m0 = _get_metrics()
                req = urllib.request.Request(
                    f"{BASE}/v1/chat/completions",
                    data=json.dumps(
                        {
                            "model": MODEL,
                            "messages": [{"role": "user", "content": prompt}],
                            "max_tokens": MAX_TOKENS,
                            "temperature": 1.0,
                            "top_p": 0.95,
                            "top_k": 20,
                        }
                    ).encode(),
                    headers={"Content-Type": "application/json"},
                )
                t0 = time.monotonic()
                with urllib.request.urlopen(req, timeout=1800) as r:
                    resp = json.load(r)
                wall = time.monotonic() - t0
                m1 = _get_metrics()
                usage = resp.get("usage", {})
                p_tok = int(usage.get("prompt_tokens", 0))
                g_tok = int(usage.get("completion_tokens", 0))
                cached = int((usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0))
                dt_ps = m1["prompt_seconds"] - m0["prompt_seconds"]
                dt_gs = m1["gen_seconds"] - m0["gen_seconds"]
                answer = resp.get("choices", [{}])[0].get("message", {}).get("content", "")
                rec = {
                    "case": case["id"],
                    "arm": arm,
                    "draw": d,
                    "prompt_tokens": p_tok,
                    "completion_tokens": g_tok,
                    "cached_tokens": cached,
                    "prefill_s": round(dt_ps, 3),
                    "decode_s": round(dt_gs, 3),
                    "prefill_tok_s": round(p_tok / dt_ps, 1) if dt_ps > 0 else 0,
                    "decode_tok_s": round(g_tok / dt_gs, 1) if dt_gs > 0 else 0,
                    "wall_s": round(wall, 3),
                    "answer_chars": len(answer),
                    "answer": answer,
                    "finish_reason": resp.get("choices", [{}])[0].get("finish_reason"),
                    "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                    "rejected": f"cache-poisoned: cached={cached}/{p_tok}"
                    if cached / max(1, p_tok) > CACHE_GUARD
                    else None,
                }
                with OUT.open("a") as fh:
                    fh.write(json.dumps(rec, sort_keys=True) + "\n")
                print(
                    f"  {case['id']}/{arm} draw {d}: prefill {rec['prefill_s']}s, "
                    f"decode {rec['decode_tok_s']} tok/s, {rec['answer_chars']} chars"
                    + (f" REJECTED: {rec['rejected']}" if rec["rejected"] else ""),
                    flush=True,
                )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--dry-run", action="store_true", help="read-only corpus + retrieval-coverage check (default)"
    )
    ap.add_argument("--fire", action="store_true", help="the :8090 burn (fail-closed gate)")
    ap.add_argument("--score", action="store_true", help="score recorded answers against the frozen gold")
    ap.add_argument("--draws", type=int, default=3)
    args = ap.parse_args()
    if args.fire:
        _fire(args.draws)
    elif args.score:
        print(
            json.dumps(
                {"note": "scoring needs frozen gold + a judge (Bolt :8092); not yet implemented"}, indent=2
            )
        )
    else:
        print(json.dumps(_dry_run(), indent=2))


if __name__ == "__main__":
    main()
