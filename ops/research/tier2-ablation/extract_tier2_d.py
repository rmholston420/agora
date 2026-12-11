#!/usr/bin/env python3
"""a-1 Tier-2-existence — Arm D decision + cost extractor (zero-GPU).

After the 36 fresh Arm-D debates run (12 tasks x 3 seeds, via the debate
driver), this extracts for each (task, seed):
  - the synthesizer's FINAL decision (the synthesized verdict), and
  - the debate's total completion tokens (config/seat overhead included —
    exactly what the protocol charges to Arm D).

Output: d_decisions.jsonl (one record per task-seed) -> consumed by
score_tier2_ablation.py.

Input: a d_runs.json mapping task_id -> { "<seed>": transcript_path }.
Each transcript path is the driver's <id>-transcript.md for that task-seed.
The sibling <id>-metrics.json (driver bundle) supplies completion tokens; if
absent, the <id>-state.json's run_id is used for a DB join.

Usage:
  python3 extract_tier2_d.py --runs d_runs.json [--out d_decisions.jsonl]
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT_DEFAULT = HERE / "d_decisions.jsonl"


def sql(q: str) -> str:
    r = subprocess.run(
        ["docker", "exec", "-e", "PGUSER=agora", "agora-app-postgres",
         "psql", "-tA", "-d", "agora", "-c", q],
        capture_output=True, text=True)
    return r.stdout.strip()


def tokens_for_run(run_id: str) -> int:
    q = (f"select coalesce(sum((mc.usage->>'completion_tokens')::int),0) "
         f"from model_calls mc where exists(select 1 from activations a "
         f"where a.run_id='{run_id}' and mc.logical_key like "
         f"'act:'||a.id::text||':%')")
    return int(sql(q) or 0)


def run_id_from_state(transcript: Path) -> str | None:
    sf = transcript.parent / f"{transcript.name.split('-')[0]}-state.json"
    if not sf.exists():
        # try any -state.json in the dir
        sf = next(transcript.parent.glob("*-state.json"), None)
    if sf and sf.exists():
        try:
            st = json.loads(sf.read_text())
            return st.get("run_id") or st.get("run")
        except Exception:
            return None
    return None


def tokens_for_transcript(transcript: Path) -> int:
    """metrics.json sibling first, else DB by the state file's run_id."""
    mj = transcript.parent / f"{transcript.name.split('-')[0]}-metrics.json"
    if not mj.exists():
        mj = next(transcript.parent.glob("*-metrics.json"), None)
    if mj and mj.exists():
        try:
            return int(json.loads(mj.read_text())
                       ["model_calls"]["completion_tokens"])
        except Exception:
            pass
    rid = run_id_from_state(transcript)
    return tokens_for_run(rid) if rid else 0


def synthesizer_final_decision(transcript: Path) -> str | None:
    """Return the synthesizer's FINAL decision. Splits the transcript on
    '## <author> — <kind>(' post headers; takes the LAST post whose author or
    kind mentions 'synthesizer'; prefers a 'DECISION:' line within it, else
    the header-stripped body (the scoring key matches verdict phrasing in the
    body)."""
    text = transcript.read_text(encoding="utf-8")
    # A REAL post header is '## <author> — <kind> (<ISO timestamp>)'. Content
    # headers inside a post body ('## Round 3 — X (Incorporating ...)') also
    # have an em-dash + paren, but their paren starts with prose, not a date.
    # Requiring the paren to begin with a 4-digit year cleanly separates them.
    posts = re.split(r"(?m)^##\s+(.+?)\s+—\s+(.+?)\s*\(\d{4}-\d{2}-\d{2}", text)
    # posts[0] = preamble; then [author, kind, body] triples
    syn_posts: list[tuple[str, str]] = []
    for i in range(1, len(posts) - 2, 3):
        author, kind, body = posts[i], posts[i + 1], posts[i + 2]
        if "synthesizer" in author.lower() or "synthesizer" in kind.lower():
            syn_posts.append((kind, body))
    if not syn_posts:
        return None
    final_body = syn_posts[-1][1]
    m = re.search(r"(?im)^\s*DECISION:\s*(.+)$", final_body)
    if m:
        return m.group(1).strip()
    body_lines = [l for l in final_body.splitlines() if not l.startswith("## ")]
    return "\n".join(body_lines).strip()


def extract_one(task_id: str, seed: int, value: str) -> dict | None:
    tp = Path(value)
    if not tp.exists():
        return None
    decision = synthesizer_final_decision(tp)
    if decision is None:
        return None
    tokens = tokens_for_transcript(tp)
    return {"task_id": task_id, "seed": seed, "decision": decision,
            "completion_tokens": tokens, "run_id": run_id_from_state(tp),
            "transcript": str(tp)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--runs", required=True,
                    help="d_runs.json: task_id -> {seed: transcript_path}")
    ap.add_argument("--out", default=str(OUT_DEFAULT))
    args = ap.parse_args()

    runs = json.loads(Path(args.runs).read_text())
    out = Path(args.out)
    rows, total = [], 0
    for task_id, seedmap in runs.items():
        for seed, value in seedmap.items():
            total += 1
            rec = extract_one(task_id, int(seed), value)
            if rec:
                rows.append(rec)
            else:
                print(f"  [miss] {task_id} seed{seed} ({value})", file=sys.stderr)
    with out.open("w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"extracted {len(rows)}/{total} D decisions -> {out}")
    for r in rows:
        print(f"  {r['task_id']:8s} seed{r['seed']} tokens={r['completion_tokens']:7d} "
              f"dec={r['decision'][:60]!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
