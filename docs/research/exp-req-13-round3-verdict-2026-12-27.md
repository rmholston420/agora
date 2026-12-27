# EXP REQ 13 round-3 live verdict — 2026-12-27

Fire: `python3 -m exp_req_13.variants --live` on :8090 (mu_d), 40/40 cells
(2 tasks × 4 conditions × 5 arms), 160 navigation events, final anchor
`stale_rate 0.28125 (45/160), sufficient: true`. Preflight 9/9 GREEN.
Judge: `ops/research/exp_req_13/runs/grid-round3-20261227/judge_report.json`.
Build: `0ff2070` (exact-unknown arm, M2/flip re-anchor, stale-generating semantic).

## Result — all arms localize; all three motion tests fail

| Arm | Tasks | Localization | TTFF-unknown (s) | TTFF-all (s) | Stale | Patch success | Index cost |
|-----|------:|-------------:|-----------------:|-------------:|------:|--------------:|----------:|
| exact | 32 | 1.000 | 0.000 | 32.05 | 23 | 0.250 | 0.0 |
| exact-unknown | 8 | 1.000 | 19.17 | 19.17 | 6 | 0.000 | 0.0 |
| semantic | 31 | 1.000 | 22.77 | 22.77 | 0 | 0.161 | 0.0 |
| fused | 27 | 1.000 | 26.91 | 26.91 | 16 | 0.296 | 0.0 |

- **M3 (structural) — NOT CONFIRMED.** Round-3 freeze required (a) exact-unknown
  zero stale in every condition and (b) semantic + fused positive stale in
  `stale-index+generated` only. Both prongs failed: exact-unknown accrued 6
  stale reads across all four conditions (baseline 1, renamed 2, uncommitted 1,
  stale-index+generated 2); semantic accrued 0 stale in every condition,
  including the stale-index+generated cells where the prompt directed the agent
  to INDEX.md and the index planted pre-rename candidates. Fused did accrue
  positive stale in the stale condition (5/7), but that alone cannot confirm.
- **M2 (unknown-id TTFF) — NOT CONFIRMED.** Fused TTFF-unknown (26.91 s) is
  1.40× *slower* than exact-unknown (19.17 s); the freeze required fused ≤ 0.5×.
- **M5 (cost savings) — WITHIN SAVINGS, vacuous.** Index cost is 0.0 for every
  arm, as in round 2 — no index read accrued cost, so the savings test carries
  no information.
- **Flip — hold (a) for known-id; routing rule unresolved.** Fused patch
  success 0.296 (freeze ≥ 0.95), TTFF-unknown 26.91 s (> 0.6 × 19.17 s), and
  stale 16 do not meet the flip bar.

## Reading

Round 3 fixed the *measurement* defects of round 2 (exact now has a real
unknown-id baseline; semantic had a genuine chance to accrue stale reads) and
the answer is still negative on every motion: on this harness, fused is slower
than unknown-id exact and stale-prone, and semantic never touches the planted
stale index. The stale-generation prompt did not generate stale reads — that is
a finding about the prompt/plant, not a judge artifact (the judge counted
semantic stale 0 in all conditions, including cells where fused, same
condition, accrued 5). Do not re-fire round 4 without a mechanism that makes
semantic actually read the index first (e.g. workspace without grep fallback,
or index-only discovery). The known-id exact arm remains the fastest
unknown-subset-free baseline by construction (TTFF-unknown 0.0 — it was given
the path).

Next GPU queue: EXP REQ 10 P2 `--raw-out` pilot (#12), EXP REQ 08 Leg 2 (#13),
EXP REQ 16 ρ-enrichment pilot (#14), cpubench r4 fire (#15) — each needs its
≥1 h pre-flight and an exclusive :8090 slot.
