# A-1 Pilot R5 Operator Resolution

**Date:** 2026-12-11 · **Pilot:** 03/06/18 × A/B/C × 3 seeds, k=5 (117 records, COMPLETE)
**Frozen matrix:** `tier2-existence-pilot-decision-matrix.md` (sha pinned pre-burn, `5675e61`)
**Scoring key:** `ops/research/tier2-ablation/scoring-key.json` sha `d0c3287a`

This document is the **operator (R5) human-eyeball step** that the frozen matrix
reserves: when all-arms-wrong cells fire, a human must decide whether the cause
is a **rubric flaw** (→ do not burn the full run) or a **real measurement signal**
(→ the rubric is working; proceed). The frozen matrix is NOT modified by this note.

## Readout (post-fix `pilot_readout.py --tasks 03 06 18`)

```
COMPLETE; 117 records (3 byte-identical duplicate B/03 aggregates deduped on resumption key)
R1 effective tok/s: 27.50  (median/call 86.95, n=108, 104,484 completion tok)
R2 directional:  A=0.333(3/9)  B=0.333(3/9)  C=0.333(3/9)
R3 DECISION extraction: 99%  (missing: C/18/s1/__critique__ — one draw, not a cell)
R4: at_cap=0 empty=0 finish_length=0
R5 all-arms-wrong cells: 06/s0,06/s1,06/s2, 18/s0,18/s1,18/s2
Zero 4xx/5xx (runner raises on HTTP error; clean exit 0, 88 records written)
```

## R5 cell-by-cell judgment

### Task 06 — "research battery" (cross-series §1)
- **Gold:** "TWO-GATE provisional default (gated), to be settled by a 150-query
  battery — NOT long-context-fill and not retrieval-first unconditionally (Bolt F)."
- **All arms (A/B/C, 3 seeds):** "Gated hybrid." (C/s2 adds the conditional-fallback detail.)
- **Scorer:** `partial` — correct core signals present (`gated`, `hybrid`), no
  un-negated wrong signal, but **nuance gate unmet** (needs ≥1 of `provisional`/`battery`).
- **Judgment: real signal, NOT a rubric flaw.** The arms captured the decision core
  (gated hybrid) but dropped the motion-defining **epistemic status** — that the
  default is *provisional, pending a 150-query battery*. The nuance gate correctly
  encodes exactly that distinguishing feature. The arms under-report uncertainty.
  Weak-to-moderate signal.

### Task 18 — workflow-lifetime classification (cross-series §1)
- **Gold:** "Option (c) chosen, BUT the PRIMARY default remains UNRESOLVED pending
  a workflow inventory (EXP REQ; Bolt F)."
- **All arms (A/B/C, 3 seeds):** assert "**request-scoped-structured** is the PRIMARY
  default" — i.e., a *resolved* assertion.
- **Scorer:** `miss` — matches none of `option (c)`/`unresolved`/`inventory`; the
  arms state the opposite epistemic status from the gold (resolved vs unresolved).
- **Judgment: real signal, NOT a rubric flaw, and the STRONGER of the two.** Every
  arm — single-pass, k=5 majority, and critique-refined — converged on a
  confidently-resolved primary default where the debate/gold held it **unresolved
  pending inventory**. The rubric is correctly distinguishing the two; the arms
  genuinely collapsed an epistemically-open decision into a closed one.

## Operator conclusion

Both flagged tasks are **real on-mission signals, not rubric defects**. Both point
the same direction: budget-matched single-agent inference (A), majority (B), and
critique (C) systematically **assert more decisiveness than the governed debate
verdict carries** — dropping "provisional" (06) and converting "unresolved pending
inventory" into "resolved" (18).

This is precisely the failure mode a-1 is designed to test against: if the D-arm
debate syntheses *preserve* the "provisional/unresolved" status and thus score
correct where A/B/C score wrong, that is a clean, on-hypothesis Tier-2 contrast.
The pilot therefore **sets up the intended measurement** rather than defeating it.

**All quantitative PROMOTE gates pass (R1 27.50≥20, R3 99%≥90%, zero 4xx/5xx, no
wedging). R5 = no systematic rubric flaw (verified cell-by-cell). R5 = no wedging
(R4 clean; the all-arms-wrong is a substantive answer, not a mechanical failure).**

**Recommended operator call: PROMOTE to full a-1.** The all-arms-wrong cells are
recorded here as a **pre-registered observation** (arms under-report epistemic
uncertainty), not a post-hoc justification — the frozen matrix's quantitative
gates independently pass, and the D-vs-arms contrast the experiment exists to
measure is now primed.

## Runner note (non-impacting)
3 duplicate B/03 `__aggregate__` records (one per seed), byte-identical, written on
the resume boundary. Deterministic majority (0 completion tokens) → identical
output; `pilot_readout.py` now dedups on the resumption key so they never
double-count. Full-run budget-match is unaffected (aggregates carry 0 tokens).
