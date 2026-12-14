"""ARA phase 1 — local prefill/decode calibration anchor (Motion 05, §4).

Measures the prefill/decode cost split on the :8090 slot (qwen3.8-27b-code,
192k, 5090, single-parallel) at 5k / 15k / 30k / 50k prompt tokens. This
curve is the empirical base the routing thresholds (option c) are set
against (docs/research/ara-routing-ablation-protocol.md §4).

PROBE TYPE 2 (wall-clock): requires the EXCLUSIVE slot — no other
inference may ride :8090 (including the Hermes agent's own model),
because queue delay corrupts the prefill/decode split. The --dry-run gate
enforces this (fail-closed): slot free, model identity, no live round
state, GPU context owned by :8090, GPU ISA tripwire.

Measurement method (per protocol §3 — /metrics, NOT wall-clock only):
* send a chat completion with a filler prompt tokenized to exactly the
  target length (trivially continuable repetition -> decode is fast and
  predictable, and does not affect the prefill number);
* snapshot llamacpp:prompt_tokens_total / prompt_seconds_total and
  tokens_predicted_total / tokens_predicted_seconds_total before and
  after; the deltas are the prefill cost (prompt) and decode cost
  (generation) of this call;
* guard: response usage.cached_tokens must be <2% of prompt_tokens, else
  the KV cache (cache-prompt/cache-reuse) poisoned the prefill -> the
  draw is REJECTED (a fresh draw is required, run lengths descending).

Lengths run DESCENDING (50k -> 30k -> 15k -> 5k) so no shorter prompt is
ever a prefix of an already-embedded longer one (prefix-cache safety).

Usage (from backend/, or any dir — path-independent):
    uv run python ../ops/research/ara_calibrate.py --dry-run
    uv run python ../ops/research/ara_calibrate.py            # full run
    uv run python ../ops/research/ara_calibrate.py --draws 1 --lengths 5000
    uv run python ../ops/research/ara_calibrate.py --score    # report only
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
REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "ops" / "research" / "ara-calibration" / "results.jsonl"
PG = ["docker", "exec", "-e", "PGUSER=agora", "agora-app-postgres", "psql", "-d", "agora", "-tA"]

DEFAULT_LENGTHS = [50000, 30000, 15000, 5000]  # descending order is significant (prefix-cache safety)
MAX_TOKENS = 2048
CACHE_GUARD = 0.02  # cached/prompt above this -> draw rejected

# One ~100-token filler paragraph; repetition is trivially continuable so
# the decode phase stays fast and does not confound the prefill measure.
_FILLER = (
    "The calibration anchor measures the cost split on this local slot. "
    "Every token in this filler paragraph exists to pad the prompt to the "
    "target length so the prefill wall-clock can be read from the server "
    "metrics counters. The meaning of the paragraph is irrelevant; the "
    "repetition is deliberate and the model may continue it without "
    "difficulty. Token padding is the whole point of this text block. "
)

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


def _tokenize(text: str) -> int:
    """Server tokenizer count (exact, no renderer undercount)."""
    req = urllib.request.Request(
        f"{BASE}/tokenize",
        data=json.dumps({"content": text}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return len(json.load(r)["tokens"])


def _prompt_for(target: int, salt: str = "") -> tuple[str, int]:
    """Filler text tokenized to exactly `target` tokens (trims at word-ish
    boundaries; tolerance is exact — _tokenize is authoritative).

    `salt` is a head marker (e.g. "S2") for cache isolation: the slot's
    persistent prefix cache matches the prompt HEAD, so a unique salt makes
    every draw a true cold prefill. The body is sized target - salt_n so
    the total stays exact (salt_n = actual token count of salt + space).
    """
    if salt:
        prefix = salt + " "
    else:
        prefix = ""
    body_target = target - _tokenize(prefix) if prefix else target
    reps = body_target // 100 + 3
    text = (_FILLER * reps)[: body_target * 4]  # chars budget ~4x tokens
    # Trim to the largest prefix whose COMBINED token count <= target, then
    # top up (combined — boundary effects at the salt seam make the additive
    # salt-count off by ~1).
    lo, hi = 0, len(text)
    best = ""
    while lo <= hi:
        mid = (lo + hi) // 2
        if _tokenize(prefix + text[:mid]) <= target:
            best, lo = text[:mid], mid + 1
        else:
            hi = mid - 1
    while _tokenize(prefix + best) < target:  # top up word-by-word
        cand = best + " pad"
        if _tokenize(prefix + cand) <= target:
            best = cand
        else:
            break
    body = prefix + best
    return body, _tokenize(body)


def _preflight() -> list[str]:
    """Fail-closed exclusive-slot gate. Returns [] on GO, else RED reasons."""
    reds: list[str] = []
    # 1. serving + model identity
    try:
        with urllib.request.urlopen(f"{BASE}/v1/models", timeout=10) as r:
            models = [m["id"] for m in json.load(r)["data"]]
        if MODEL not in models:
            reds.append(f"model mismatch: {models}")
    except Exception as exc:  # noqa: BLE001
        reds.append(f":8090 not serving: {exc!r}")
        return reds
    # 2. slot free (no in-flight request at gate time)
    m = _get_metrics()
    if m.get("processing", 0) != 0:
        reds.append(f"slot busy at gate: requests_processing={m['processing']}")
    # 3. no live round state in the packaged DB (a debate/worker run would
    #    queue behind us and corrupt the exclusive-slot assumption)
    try:
        runs = subprocess.run(
            PG + ["-c", "select count(*) from runs where state in ('active','awaiting_operator')"],
            check=False, capture_output=True, text=True, timeout=30,
        ).stdout.strip()
        acts = subprocess.run(
            PG + ["-c", "select count(*) from activations where state in ('queued','running')"],
            check=False, capture_output=True, text=True, timeout=30,
        ).stdout.strip()
        if int(runs or -1) != 0 or int(acts or -1) != 0:
            reds.append(f"live round state: runs={runs} activations={acts}")
    except Exception as exc:  # noqa: BLE001
        reds.append(f"DB state unreadable: {exc!r}")
    # 4. GPU context owned by :8090 (restart-ISA tripwire, item 12)
    try:
        apps = subprocess.run(
            ["nvidia-smi", "--query-compute-apps=pid,used_memory", "--format=csv,noheader"],
            check=False, capture_output=True, text=True, timeout=15,
        ).stdout.strip().splitlines()
        big = [a for a in apps if int(a.split(",")[1].split()[0]) > 10000]
        if len(big) != 1:
            reds.append(f"expected exactly one big GPU context, got: {apps}")
    except Exception as exc:  # noqa: BLE001
        reds.append(f"nvidia-smi unavailable: {exc!r}")
    cuda = subprocess.run(
        ["grep", "-E", "^GGML_CUDA:", str(Path.home() / "llama.cpp" / "build-cuda" / "CMakeCache.txt")],
        check=False, capture_output=True, text=True, timeout=10,
    ).stdout.strip()
    if cuda != "GGML_CUDA:BOOL=ON":
        reds.append(f"build-cuda GGML_CUDA not ON: {cuda!r}")
    # 5. contention advisory (not a RED on its own — the slot gate covers
    #    the GPU; CPU jobs do not change prefill wall-clock)
    return reds


def _existing(out: Path) -> set[tuple[int, int]]:
    if not out.exists():
        return set()
    done = set()
    for line in out.read_text().splitlines():
        if line.strip():
            rec = json.loads(line)
            done.add((rec["length"], rec["draw"]))
    return done


def _one_draw(length: int, draw: int) -> dict:
    prompt, n_tok = _prompt_for(length, salt=f"S{draw}")
    if n_tok != length:
        raise SystemExit(f"FATAL: cannot hit exactly {length} tokens (got {n_tok})")
    m0 = _get_metrics()
    req = urllib.request.Request(
        f"{BASE}/v1/chat/completions",
        data=json.dumps(
            {
                "model": MODEL,
                "messages": [{"role": "user", "content": prompt + " Continue."}],
                "max_tokens": MAX_TOKENS,
                "temperature": 1.0,
                "top_p": 0.95,
                "top_k": 20,
            }
        ).encode(),
        headers={"Content-Type": "application/json"},
    )
    t0 = time.monotonic()
    with urllib.request.urlopen(req, timeout=900) as r:
        resp = json.load(r)
    wall = time.monotonic() - t0
    m1 = _get_metrics()
    usage = resp.get("usage", {})
    prompt_tok = int(usage.get("prompt_tokens", 0))
    gen_tok = int(usage.get("completion_tokens", 0))
    cached = int((usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0))
    dt_prompt = m1["prompt_tokens"] - m0["prompt_tokens"]
    dt_prompt_s = m1["prompt_seconds"] - m0["prompt_seconds"]
    dt_gen = m1["gen_tokens"] - m0["gen_tokens"]
    dt_gen_s = m1["gen_seconds"] - m0["gen_seconds"]
    rec = {
        "length": length,
        "draw": draw,
        "prompt_salt": f"S{draw}",
        "prompt_tokens": prompt_tok,
        "completion_tokens": gen_tok,
        "cached_tokens": cached,
        "prefill_s": round(dt_prompt_s, 3),
        "prefill_tokens": int(dt_prompt),
        "prefill_tok_s": round(dt_prompt / dt_prompt_s, 1) if dt_prompt_s > 0 else 0,
        "decode_tok_s": round(dt_gen / dt_gen_s, 1) if dt_gen_s > 0 else 0,
        "decode_s": round(dt_gen_s, 3),
        "wall_s": round(wall, 3),
        "finish_reason": resp.get("choices", [{}])[0].get("finish_reason"),
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    if cached / max(1, prompt_tok) > CACHE_GUARD:
        rec["rejected"] = f"cache-poisoned: cached={cached}/{prompt_tok}"
    else:
        rec["rejected"] = None
    return rec


def _score() -> dict:
    if not OUT.exists():
        raise SystemExit("no results yet (run the draws first)")
    recs = [json.loads(l) for l in OUT.read_text().splitlines() if l.strip()]
    recs = [r for r in recs if not r.get("rejected")]
    by_len: dict[int, list[dict]] = {}
    for r in recs:
        by_len.setdefault(r["length"], []).append(r)
    curve = {}
    for ln in sorted(by_len, reverse=True):
        rs = by_len[ln]
        n = len(rs)
        curve[str(ln)] = {
            "n": n,
            "prefill_s_mean": round(sum(r["prefill_s"] for r in rs) / n, 2),
            "prefill_tok_s_mean": round(sum(r["prefill_tok_s"] for r in rs) / n, 1),
            "decode_tok_s_mean": round(sum(r["decode_tok_s"] for r in rs) / n, 1),
            "ms_per_1k_tokens": round(1000 * sum(r["prefill_s"] for r in rs) / n / (ln / 1000), 2),
        }
    # Break-even estimate: fill marginal prefill cost vs a retrieval arm
    # whose prompt is ~2k tokens (snippets). break-even = the fill length
    # where fill prefill time exceeds RETRIEVAL_PROMPT_K x its own rate.
    RETRIEVAL_PROMPT_K = 2000
    rows = sorted(
        ((ln, curve[str(ln)]) for ln in sorted(by_len, reverse=True) if len(by_len[ln]) >= 1),
        key=lambda x: x[0],
    )
    be = None
    for (ln, c) in rows:
        fill_ms = c["prefill_s_mean"] * 1000
        ret_ms_at_len = (RETRIEVAL_PROMPT_K / 1000) * c["ms_per_1k_tokens"]
        if fill_ms > ret_ms_at_len:
            be = {"length": ln, "fill_ms": round(fill_ms), "retrieval_ms_equiv": round(ret_ms_at_len)}
            break
    return {
        "source": str(OUT),
        "records": len(recs),
        "retrieval_prompt_k": RETRIEVAL_PROMPT_K,
        "curve": curve,
        "break_even": be,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true", help="run the fail-closed gate only")
    ap.add_argument("--draws", type=int, default=3, help="draws per length (protocol: n>=3)")
    ap.add_argument("--lengths", type=int, nargs="*", default=list(DEFAULT_LENGTHS))
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--score", action="store_true", help="score existing results only")
    args = ap.parse_args()

    if args.score:
        print(json.dumps(_score(), indent=2))
        return

    if args.dry_run:
        reds = _preflight()
        print(json.dumps({"go": not reds, "reds": reds, "lengths": args.lengths, "draws": args.draws}, indent=2))
        sys.exit(0 if not reds else 1)

    reds = _preflight()
    if reds:
        print(json.dumps({"ABORT": True, "reds": reds}, indent=2))
        sys.exit(1)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    done = _existing(args.out)
    # descending by length (cache-prefix safety)
    for ln in sorted(args.lengths, reverse=True):
        for d in range(1, args.draws + 1):
            if (ln, d) in done:
                print(f"  skip {ln} draw {d} (already banked)")
                continue
            print(f"  {ln} draw {d} ...", flush=True)
            rec = _one_draw(ln, d)
            with args.out.open("a") as fh:
                fh.write(json.dumps(rec, sort_keys=True) + "\n")
            print(
                f"    prefill {rec['prefill_s']}s @ {rec['prefill_tok_s']} tok/s, "
                f"decode {rec['decode_tok_s']} tok/s, wall {rec['wall_s']}s"
                + (f" REJECTED: {rec['rejected']}" if rec["rejected"] else "")
            )
    print(json.dumps(_score(), indent=2))


if __name__ == "__main__":
    main()
