# EXP REQ 08 Leg 1 trigger-freeze verification — 2026-12-24

Re-ran `ops/research/exp-req-02/burn1_telemetry.py` against the banked burn1
metrics (20 runs, n=20) and compared to
`docs/research/exp-req-08-leg1-trigger-freeze-2026-12-24.md`.

| Freeze claim | Telemetry re-run | Verdict |
|---|---|---|
| Median posts 12.0 | 12.0 | OK |
| Median tokens 600,748 | 600,748 | OK |
| Range 8–18 posts / 354,984–1,059,600 tokens | 8–18 / 354,984–1,059,600 | OK |
| Ceilings all 5,000,000, never hit | 20/20 at 5,000,000 | OK |
| 19 failed / 1 completed | 19 failed / 1 completed | OK |

Correction to the freeze note: it says "All runs terminated on the
short-run activation cap (12 activations)". The telemetry shows 19 failed
and 1 completed (`14-independent_briefs`); the completion is the one
exception, and `post_count` medians (12.0) are the trigger statistic, not
the activation count. The freeze values themselves (12 / 600,000) are
unchanged and verified.

Leg 2 `leg2_preflight.py` check 3 greps for the literal `post_count ≥ 12`
and `600,000` in the freeze doc — both present; preflight GREEN on that
check in the 2026-12-24 runs.
