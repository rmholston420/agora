"""EXP REQ 16 — freeze the 40-task manifest + sealed 30/10 split.

Source: SWE-bench Verified (princeton-nlp/SWE-bench_Verified,
config=default, split=test, 500 instances) via the HF
datasets-server rows API.
No instance IDs are hand-picked: selection is stratified by repo
(round-robin over hash-ordered instances) and the tuning/held-out
split is a deterministic sha256 hash with seed "exp-req-16/v1".

Outputs:
- docs/research/exp-req-16-manifest.json (30 tuning tasks only)
- docs/research/exp-req-16-heldout-sealed.json (10 held-out;
  do not open until the final read — selection-overfit guard)
"""

import hashlib
import json
import urllib.request
from collections import defaultdict

SEED = "exp-req-16/v1"
TARGET = 40
HELD_OUT = 10


def key(instance_id: str) -> str:
    return hashlib.sha256(f"{SEED}:{instance_id}".encode()).hexdigest()


def fetch_all():
    rows = []
    offset = 0
    while True:
        url = (
            "https://datasets-server.huggingface.co/rows"
            f"?dataset=princeton-nlp%2FSWE-bench_Verified&config=default&split=test"
            f"&offset={offset}&length=100"
        )
        with urllib.request.urlopen(url, timeout=60) as resp:
            page = json.load(resp)
        batch = page.get("rows", [])
        if not batch:
            break
        for entry in batch:
            r = entry["row"]
            rows.append(
                {
                    "instance_id": r["instance_id"],
                    "repo": r["repo"],
                    "base_commit": r["base_commit"],
                    "version": r.get("version"),
                }
            )
        offset += len(batch)
        print(f"fetched {offset} rows")
    return rows


def main():
    rows = fetch_all()
    print(f"total instances: {len(rows)}")
    by_repo: dict[str, list] = defaultdict(list)
    for r in rows:
        by_repo[r["repo"]].append(r)
    for repo in by_repo:
        by_repo[repo].sort(key=lambda r: key(r["instance_id"]))

    # Round-robin across repos (alphabetical) until TARGET reached.
    selected = []
    repos = sorted(by_repo)
    idx = {repo: 0 for repo in repos}
    while len(selected) < TARGET:
        for repo in repos:
            if len(selected) >= TARGET:
                break
            if idx[repo] < len(by_repo[repo]):
                selected.append(by_repo[repo][idx[repo]])
                idx[repo] += 1
    print(f"selected {len(selected)}: " +
          ", ".join(f"{repo}={sum(1 for r in selected if r['repo'] == repo)}"
                    for repo in repos if any(r['repo'] == repo for r in selected)))

    # Split: lowest-hash 10 -> held-out, rest tuning (deterministic).
    ordered = sorted(selected, key=lambda r: key(r["instance_id"]))
    held_out, tuning = ordered[:HELD_OUT], ordered[HELD_OUT:]
    assert len(tuning) == 30 and len(held_out) == 10

    tuning_out = {
        "experiment": "EXP REQ 16",
        "frozen": "2026-12-22",
        "seed": SEED,
        "source": "princeton-nlp/SWE-bench_Verified config=default split=test (500)",
        "selection": "stratified by repo, round-robin over sha256(seed:instance_id)",
        "split": "10 lowest-hash -> held-out (sealed file); 30 -> tuning",
        "tuning": tuning,
    }
    held_out_out = {
        "experiment": "EXP REQ 16",
        "SEALED": "Do not open until the final read (selection-overfit guard, component 1).",
        "frozen": "2026-12-22",
        "seed": SEED,
        "held_out": held_out,
    }
    with open("docs/research/exp-req-16-manifest.json", "w") as f:
        json.dump(tuning_out, f, indent=1)
    with open("docs/research/exp-req-16-heldout-sealed.json", "w") as f:
        json.dump(held_out_out, f, indent=1)
    print("wrote tuning manifest (30) and sealed held-out (10)")


if __name__ == "__main__":
    main()
