# EXP REQ 08 Leg 2 — live result, 2026-12-24

Fire: `leg2_fire.py --live --draws 1`, 25 frozen queries × 2
deterministic arms (one_shot top-5, mechanical 5→15 with
saturation stop), `hermes -p coder -z` answering, salted
prompt heads, preflight 9/9 GREEN. 50 records, exit 0,
~41 min wall. `free_form` / `model_trigger` not fired —
no live iteration/stop implementation exists yet.

## Retrieval level (vs corrected gold)

- Contradiction pair both-sides retrieved: one_shot
  **0/25** queries; mechanical **2/25**.
- Stale passages retrieved: one_shot 42 total; mechanical
  134 total (3× evidence, 3× stale exposure).
- Derivative passages retrieved: 30 vs 89 total.

## Answer level

- Citations per query: one_shot 1.7; mechanical 4.2.
- Stale cited / flagged: one_shot 2/2; mechanical 9/4
  (mechanical flags only 4 of 9 stale citations).
- Contradiction pairs both-sides cited: 0 vs 1.
- Abstentions: 13/25 vs 10/25 — more evidence, fewer
  abstentions; not a quality signal here (all 25 frozen
  queries are answerable topics).
- Derivative-independent cites (16 vs 25) are mostly a
  dedup-order artifact: `dedup_by_source` keeps whichever
  of base/derivative ranked first, so a derivative-first
  retrieval is scored independent even when the model
  could not have seen the base. Do not read this as model
  behavior without a dedup-order control.

## Reading

Mechanical expansion buys contradiction coverage (2 vs 0)
at 3× stale exposure and only 4/9 stale-flagging — the
flagging instruction is not reliably followed at larger
evidence sets. Neither arm surfaces contradictions
well: pair both-sides citation is 1/50. The frozen
pair set is also narrow (15 pairs, all from one cluster
family), so these rates are directional, n=25/draw.

Abstention rate is unscoreable as a stratum metric: the
frozen query set contains no unanswerable queries (the
104 unanswerable passages are retrieval noise only).
