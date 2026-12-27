# EXP REQ 08 replication — full 25-query verdict (2026-12-27)

Completion fire (batch 6 #11) scored and merged with the 2026-12-25
prefix. Count assertions all passed before any rate was quoted:
prefix 72 records (queries 0–7 × 3 draws × 3 arms), completion 153
records (queries 8–24 × 3 draws × 3 arms), unique
`(query_index, draw, arm)` triples, zero overlap, `gate_pass` true
for every record, S/V probe gate `sv-probe-2026-12-25.json`.

## Merged final_good rates (n=75/arm)

| Arm | Pooled | Prefix 0–7 | Completion 8–24 |
|-----|--------|-----------|-----------------|
| independent_panel | 0.1467 (11/75) | 0.0833 (2/24) | 0.1765 (9/51) |
| private_revision | 0.0800 (6/75) | 0.0000 (0/24) | 0.1176 (6/51) |
| selective_debate | 0.1333 (10/75) | 0.0417 (1/24) | 0.1765 (9/51) |

Mean `debate_rounds`: independent_panel 0.000 (by design),
private_revision 0.000, selective_debate 0.392 pooled
(prefix 0.125, completion 0.392).

## Verdict

- **Replication does not confirm a selective-debate advantage.**
  Pooled, `selective_debate` (0.1333) is statistically
  indistinguishable from `independent_panel` (0.1467) at n=75/arm,
  and the two arms tie exactly on the completion window (0.1765).
- `private_revision` is the weakest arm on both windows — debate
  (selective) recovers the panel-level rate, private revision
  does not. The effect, if any, is debate vs private revision,
  not debate vs independent panel.
- All three arms sit well below a usable quality bar: the best
  pooled rate is 0.1467. `final_good` requires cited,
  non-derivative, non-stale output, so this is a quality ceiling
  on the mu_d panel, not a gate artifact (gate passed everywhere).
- No abstention confound applies: `final_good` is a strict
  quality predicate, not a fidelity-on-answered subset.

## Sources

- `ops/research/exp_req_08/runs/replication-2026-12-25.json` (72)
- `ops/research/exp_req_08/runs/replication-completion-20261227.json` (153)
- Scoring rules: skill `agora-development`, `references/exp-req-08-replication-scoring.md`
