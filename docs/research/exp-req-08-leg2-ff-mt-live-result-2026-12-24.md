# EXP REQ 08 Leg 2 — free_form + model_trigger live result (2026-12-24)

Fire `proc_6028231744c2`: preflight 9/9 GREEN, `--arms
free_form,model_trigger --draws 1`, exit 0, ~2.3 h wall (free_form
decide calls dominate). 50 records in
`ops/research/exp_req_08/runs/leg2-ff-mt-20261224.json`. Answer-level
metrics vs corrected gold (`gold_materialize.py`); abstention not
scored (all 25 frozen queries answerable).

| Arm | Rounds | Retrieved/q | Cites/q | Stale cited | Stale flagged | Pairs both-sides | Deriv indep | Abstain |
|---|---|---|---|---|---|---|---|---|
| one_shot (draw 0) | 1.00 | 4.8 | 1.72 | 2 | 2 | 0/25 | 16 | 13 |
| mechanical (draw 0) | 1.00* | 14.0 | 4.24 | 9 | 4 | 1/25 | 25 | 10 |
| free_form | 5.00 | 9.5 | 3.04 | 4 | 2 | 1/25 | 22 | 11 |
| model_trigger | 2.56 | 12.0 | 3.68 | 14 | 7 | 1/25 | 13 | 10 |

\* mechanical rounds not recorded in draw-0 records (field added
after that fire); retrieval ladder is fixed 5→10→15.

## Readings (n=1/draw, directional)

- Contradiction both-sides: every iterative arm gets exactly 1/25;
  one-shot 0/25. Iteration helps at the margin, not decisively —
  retrieval-level coverage (mechanical 2/25 pairs) does not
  transfer cleanly to answer-level citation.
- free_form never stopped: mean rounds 5.00 = the hard cap on every
  query. The reformulate-or-STOP decide prompt never emitted STOP
  (or the first non-empty line was always a reformulation). The
  arm as fired is "always 5 rounds", not model-decided stopping.
- model_trigger expanded to mean 2.56 rounds and paid the worst
  stale exposure (14 cited, 7 flagged) — model CONTINUE decisions
  track corpus density, not staleness.
- Stale flagging is weak everywhere: flagged/cited 2/2, 4/9, 2/4,
  7/14. Flagging rate, not retrieval, is the binding constraint.

## Next

Replication draws 1–2 all 4 arms (`--draw-offset 1 --draws 2`),
launched after this scoring. free_form decide prompt needs a STOP
bias fix before any further interpretation of its rounds.
