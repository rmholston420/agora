# EXP REQ 08 Leg 2 — consolidated verdict (2026-12-25)

All four arms fired live on mu_d (`:8090`) against the frozen 25-query
set, draw 0. Source files: `ops/research/exp_req_08/runs/leg2-20261224.json`
(one_shot, mechanical) and `ops/research/exp_req_08/runs/leg2-ff-mt-20261224.json`
(free_form, model_trigger). Numbers below are computed directly from
those files by summing the per-draw fields; per-arm detail is in
`docs/research/exp-req-08-leg2-live-result-2026-12-24.md` and
`docs/research/exp-req-08-leg2-ff-mt-live-result-2026-12-24.md`.

## Results (n = 25 per arm)

| Arm | Mean rounds | Abstained | Answer-level contradiction pairs | Stale-flagged queries | Stale cites |
|---|---:|---:|---:|---:|---:|
| one_shot | 1.00 | 13 | 0/25 | 2 | 2 |
| mechanical | 1.00* | 10 | 1/25 | 4 | 9 |
| free_form | 5.00 | 11 | 1/25 | 2 | 4 |
| model_trigger | 2.56 | 10 | 1/25 | 7 | 14 |

\* Mechanical is a fixed single-round retrieval; the 1.00 is nominal.

Retrieval-level contradiction coverage (pairs present in the retrieved
sets, not necessarily surfaced in the answer) is 2/25 for mechanical —
retrieval coverage does not reach the answer.

## Verdict

1. **Contradiction surfacing is not differentiated by iteration policy.**
   Every iterative arm surfaces exactly 1/25 answer-level contradiction
   pairs; one_shot surfaces 0. Extra retrieval rounds (free_form 5.00
   vs model_trigger 2.56) buy nothing on this metric.
2. **Stale detection is the differentiator.** model_trigger flags stale
   material on 7 queries (14 cites) vs free_form 2 (4) — model
   CONTINUE decisions track corpus density, not staleness.
3. **Abstention is flat (~40–52%) across arms** and is driven by the
   query/evidence fit, not by the stopping rule.

## Implication

Leg 2 does not support paying for fixed 5-round free-form retrieval
over model-triggered stopping: same contradiction yield, worse stale
exposure. The next lever is not round count but a staleness-aware
stopping/flagging rule (cf. ADR-0093 appraisal `critical_flags`).
No re-fire is warranted on this evidence; a follow-on arm would need
a staleness-aware policy, not another round budget.
