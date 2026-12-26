# EXP REQ 04 Phase 0 fixed-parser re-fire — verdict (2026-12-26)

Re-fire artifact: `ops/research/exp_req_04/runs/phase0-20261226-refire.json`
(12 draws/arm × 4 arms; fire-time scores with the fixed inline-
`[p-XXXX]` prose-citation parser). Aggregated CPU-only from the
stored records; no re-fire was run for this note.

Per-task mean correctness (0–2) and fidelity-failure counts:

| arm | debate-factuality | surface-code | asteroid | fid_fail |
|-----|-------------------|--------------|----------|----------|
| P0/S0 | 1.00 | 2.00 | 2.00 | 2 (all debate-factuality) |
| P0/S1 | 1.00 | 2.00 | 2.00 | 0 |
| P1/S0 | 1.50 | 2.00 | 2.00 | 3 (all debate-factuality) |
| P1/S1 | 1.00 | 2.00 | 2.00 | 0 |

## Comparison with the directional post-hoc rescore

The Dec 24 post-hoc rescore (loose joined-text upper bound) read
debate-factuality 1.50 / 1.00 / 2.00 / 0.50 and surface-code
1.00 / 0.50 / 2.00 / 2.00. The re-fire agrees on asteroid (2.0
everywhere) and on surface-code recovering to 2.0 in all arms —
the rescore's 0.50 for P0/S1 was itself a parse artifact. On
debate-factuality the re-fire compresses the spread (1.0–1.5):
the P1/S1 over-abstention signal (0.50 in the rescore) does not
replicate as a unique worst arm (1.0, tied with both P0 arms).
With 4 draws/task the residual differences are within noise;
the persona/structure question on debate-factuality is **not
resolved** by this re-fire.

## New signal

Fidelity failures are concentrated in the S0 arms on
debate-factuality only (P0/S0: 2, P1/S0: 3, S1 arms: 0) —
salthood/structure, not persona, drives the fidelity failures.
This is the one arm-level pattern the re-fire adds; it warrants
a targeted S0/S1 fidelity probe before any persona claim is
banked.

## Status

Phase 0 numbers in `exp-req-04-phase0-live-result-2026-12-24.md`
remain superseded. Phase 1.5 remains the next EXP REQ 04 gate;
no Phase 0 claim should cite the Dec 24 fire.
