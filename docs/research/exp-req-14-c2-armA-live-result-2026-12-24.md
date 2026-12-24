# EXP REQ 14 C2 — arm A live fire result, 2026-12-24

`drive.py --live --arm A` (repo-root cwd), preflight 12/12 GREEN.
Run: `ops/research/exp_req_14/runs/armA-20261224.json`, exit 0,
~5 min, `dry_run: false`, workspace `/tmp/c2-armA` (seeded with
`test_acceptance.py` only; coder built `expense_tracker.py`).

Checkpoints were genuinely incremental — each feature's coder
session passed its own test while later features still failed:

1. F1 passed (F2–F5 failing)
2. F1+F2 passed
3. F1–F3 passed
4. F1–F4 passed
5. **F1–F5 all passed** (verified independently: `pytest -q` → 5 passed)

`death_checkpoint: null` per the frozen definition (no fully-passing
checkpoint was followed by a regression); `recovered: false`
(no death to recover from). Caveat: `tokens_spent: 1324` is the
chars/4 fallback — the `hermes -z` output carried no usage block,
so the 250k budget guard was effectively uncharged. Token accounting
needs a usage-bearing output path before arm B / any budget claim.
