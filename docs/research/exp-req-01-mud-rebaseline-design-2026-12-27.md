# EXP REQ 01 — thin/full re-baseline on mu_d (:8090) — design 2026-12-27 (batch-11 #7)

## Why a re-baseline

The frozen design (`exp-req-01-design.md`, 2026-12-22) and the full
fire were CPU-lane only: `second_opinion_bolt.py` hardcodes
`BASE_URL = http://127.0.0.1:8092/v1`, `MODEL = nemotron-bolt-e4b`.
Bolt was chosen for zero :8090 contention, not because the audit
question is CPU-specific. The primary debate lane is now mu_d
(loaded on :8090 at design time). A mu_d re-baseline answers the
same question on the model that actually audits debate artifacts.

## What is already done (do not redo)

- Wall-clock timing: `second_opinion_bolt.py:146-154,183` records
  `wall_s` in every output JSON — the design's one harness delta is
  already landed.
- Full fire on Bolt exists: `docs/research/exp-req-01/full/`
  (motions 01, 02, … T/F × 3 draws) plus pilot `02`/`05`.

## Harness delta (only change allowed before firing)

Parameterize the lane with environment overrides, default unchanged:

```python
BASE_URL = os.environ.get("SECOND_OPINION_BASE_URL", "http://127.0.0.1:8092/v1")
MODEL = os.environ.get("SECOND_OPINION_MODEL", "nemotron-bolt-e4b")
```

No prompt, schema, or sampling changes. `_lane_ok` must accept both
the llama.cpp `/v1/models` shape (`data[].id`) and the legacy shape
it checks today — verify against :8090 before firing.

## Frozen protocol (identical to 2026-12-22 design)

- Motions: 10 closed motions with adjudication artifacts on disk
  (01, 02, 03, 04, 05, 06, 07, 08, 09, 11 — confirm existence at
  fire time; drop missing, never substitute).
- Arms: Thin (artifact only) vs Full (artifact + transcript evidence,
  combined input ≤ 120,000 chars).
- n = 3 draws per arm per motion, temperature 1.0, arm order
  randomized per motion, seed recorded in the run log.
- Cost: mean tokens per motion per arm (primary), mean wall_s
  (secondary), from `usage` + `wall_s` in each output JSON.

## Quality floors (unchanged, pre-registered)

1. Verdict agreement ≥ 80% (paired draws).
2. Mean supported-claim count in T within ±1 of F; supported ↔
   unsupported flip fraction ≤ 20%.
3. Thin grades ≥ 80% as many claims as full.

Any floor fails → "thin default not cost-justified" on mu_d; no
post-hoc re-scoping. The Bolt result and the mu_d result are
reported side by side; a disagreement between lanes is itself a
finding (auditor-model sensitivity), not a reason to re-fire.

## Fire rules

- GPU-exclusive: :8090 is shared with the follow-up fire and every
  other burn — fire only after the slot is free and a ≥1 h preflight
  (pre-gpu-burn-double-check) is GREEN, including a `_lane_ok`
  probe against mu_d.
- Prefix cache: identical prompts across 3 draws may serve cached
  prompts; completion sampling is still live. Record
  `prompt_tokens_details.cached_tokens` per draw and report the
  cache-served fraction; do not salt (salting would change the
  input the floors were frozen against).
- Output: `docs/research/exp-req-01/full-mu-d/` mirroring the Bolt
  layout, plus a `full-mu-d-fire-log.md` with seed, lane, and
  artifact-existence check.
