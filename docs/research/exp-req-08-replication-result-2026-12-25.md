# EXP REQ 08 replication result — 2026-12-25

Fire: `python3 -m exp_req_08.replication_fire --live --draws 3 --max-queries 8`
— first 8 frozen Leg 2 queries, 3 arms × 3 draws = **72 records**, S/V
gate PASS (`gate_pass: true`, V−S = +0.417). Scored by
`exp_req_08/score_replication.py` (`replication-2026-12-25-report.json`).

| arm | n | good rate | wrong→correct | correct→wrong | destructive | net | debate rounds (mean) |
|---|---|---|---|---|---|---|---|
| independent_panel (B2) | 24 | **0.083** (2/24) | — | — | — | — | — |
| private_revision (B4) | 24 | 0.000 (0/24) | 0 | 6 | 6 | −6 | — |
| selective_debate (B6) | 24 | 0.042 (1/24) | 0 | 5 | 5 | −5 | 0.125 (3 of 24 records debated) |

Decomposition is per-member (3-member panel; a record's
`correct_to_wrong` ranges 0–2). `independent_panel` carries no
decomposition by construction — no round-0 to flip from.

## Reading

- **Revision is destructive on this corpus.** No arm ever corrected a
  wrong member; revision only flipped correct members to wrong
  (private_revision −6 net, selective_debate −5 net). The independent
  panel is the best arm — matching the "consensus without
  verification" literature: unrouted revision degrades good answers.
- **The debate trigger almost never fired** — 3 of 24 selective_debate
  records entered a debate round, so B6 is mostly measuring
  "panel + occasional debate". The S/V gate authorized debate entry,
  but the trigger itself is the binding constraint.
- **Absolute good rates are low everywhere** (≤ 8.3%). These are the
  first 8 queries (all Du-2023/debate-factuality phrasings, a narrow
  slice of the 25-query set), and `final_good` requires a cited,
  non-derivative answer — a strict bar. Directional, not a census.

## Caveats

- The fire JSON stores scored summaries only (`final_good`,
  `decomposition`, `debate_rounds`) — final answer text is not
  persisted, so no post-hoc raw-answer audit is possible.
- n = 24/arm, 3 draws; treat per-arm differences as directional.
- Gate is corpus/model-specific (frozen Leg 2 propositions, mu_d).

## Next

- Do not promote debate/revision into Agora defaults on this result —
  it points the other way. The claim-routed fire (B7) is gated on this
  verdict and would be null on the frozen corpus anyway (171 papers,
  0 conflicting single-polarity passages). If debate is pursued
  again, fix the trigger first (it fired 12.5% of the time) and re-probe.
