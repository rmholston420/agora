# EXP REQ 04 follow-up live fire — result 2026-12-27 (batch-11 #11)

Run: `ops/research/exp_req_04/runs/followup-20261227.json`
96 records (24 draws/arm × S0/S1/S2/S1-P), task `debate-factuality`
(answerable), S2 threshold frozen at 0.0, driver `followup_fire.py`.
Preflight GREEN 5/5 before firing.

## Verdict: powered, **not_replicated**

Replication required every treatment arm to beat S0 by ≥2
answered-fidelity failures. S2 beat S0 by only 1.

| Arm | answered_fidelity_failures | answer_rate | abstained |
|-----|---------------------------|-------------|-----------|
| S0  | 24 | 0.583 | 10 |
| S1  | 12 | 0.500 | 12 |
| S1-P| 0  | 1.000 | 0 |
| S2  | 23 | 0.500 | 12 |

Margins vs S0: S1 +12, S1-P +24, S2 +1 (fails the ≥2 bar).

## Reading (abstention alongside fidelity, as frozen)

The endpoint counts abstention on an answerable task as a failure
(`answered_fidelity_failure`, ABSTENTION_FIDELITY), so abstention
cannot inflate fidelity:

- Among *answered* draws only, S1 and S1-P have 0 fidelity failures
  (mean fidelity 1.0) and S0 has 14/14 (mean fidelity 0.416) — the
  evidence-arm effect is real, but S1/S2 still abstain half the time,
  which is what keeps S2's endpoint margin at 1.
- S1-P (prompt addition) is the only arm that both always answers
  and never fails fidelity — margin +24.
- S2 (top-3 BM25 distractor content, threshold frozen 0.0,
  volume-preserving) does not replicate: its answered draws fail
  fidelity 11/12, barely better than S0's 14/14.

Next lever if pursued: S2's distractor set is not discriminating on
this task; re-freezing S2 requires a fresh design (no post-hoc
threshold edits to this run).
