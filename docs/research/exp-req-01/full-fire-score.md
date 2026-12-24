# EXP REQ 01 — full-series score-up (2026-12-23)

Fire: 10 motions (01–08, 09, 11) × 2 arms (T thin, F full) × 3 draws = 60
Bolt calls on `:8092`. `FULL DONE fail=0` (54 fresh + 6 banked cells from
the first fire, preserved by the skip guard). Evidence transcript-only,
capped on artifact + evidence combined at 120,000 chars.

## Pre-registered quality floors

1. **Verdict agreement ≥ 80%** — thin's `agrees_with_primary_verdict`
   matches full's on paired draws.
   **18/30 = 60% — FAIL.**
2. **No systematic grade drift** — mean supported-claim count in T within
   ±1 of F; supported↔unsupported flip fraction ≤ 20%.
   T mean 4.63 vs F 4.30 (diff +0.33); flips 18/126 = 14% — **PASS**.
3. **Claim coverage** — thin grades ≥ 80% as many claims as full.
   T 156 vs F 149 = 105% — **PASS**.

**Verdict (pre-registered, no re-scoping): thin default not
cost-justified.** Thin is 0.45× the wall time (mean 87s vs 195s) and
grades as many claims, but on 40% of paired draws the evidence changes
Bolt's verdict — the full audit is doing real work, not re-reading the
same adjudication.

## Pooled claim grades

- F: 129 supported / 16 unsupported / 4 unverifiable (149)
- T: 139 supported / 8 unsupported / 9 unverifiable (156)

Motions 06, 07, 11 disagree with the primary verdict in both arms;
02, 03, 04, 05 flip between arms consistently; 01, 08, 09 split.
