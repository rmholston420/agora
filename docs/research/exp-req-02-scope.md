# EXP REQ 02 — 4-arm ablation scoping (2026-12-22)

Status: **design present, not fire-ready.** The adjudication
(`ops/research/adjudications/debate-02/02-adjudication.md`) already
contains the decisive design; what is missing is operationalization.
Do not burn GPU until the unknowns below are resolved and
pre-registered.

## Row

Appendix A row 02 (motion 02, D3): verdict "D3 protocol PASS; motion
not adopted (correctly)"; experiment required: "4-arm ablation".
Feasibility triage: medium cost; "Two falsifiable designs already
merged in the adjudication."

## What exists (from the adjudication)

- 4 arms: single-agent / independent-briefs / debate-from-start /
  sealed-via-platform-change.
- ≥10 pre-registered motions, compute-matched (±10% tokens).
- 4 primary metrics: **MES** (minority-evidence survival), **SC**
  (stance convergence), **CR** (cost ratio), **DER**
  (discipline-effect ratio).
- Compliance gate: discipline-convention arm data discarded if
  <80% independence.
- Decision rule: adopt (b) iff MES ≥20% AND SC ≥15% AND CR<1.5;
  reject if any fails; DER<0.3 → prioritize platform change.

## Unknowns (blockers)

1. **Metric definitions.** MES, SC, CR, DER are named, not
   operationalized. What counts as minority evidence surviving? What
   is stance convergence measured over (per-motion verdict? claim
   grades?) and against what baseline? CR relative to which arm?
   DER's numerator/denominator are undefined.
2. **The sealed arm needs a platform change.** "Sealed-via-platform-
   change" (posts hidden until round end) is not built; ADR-0080-class
   visibility discipline was discussed, not shipped. Either build it
   or drop the arm and re-scope the decision rule (DER becomes
   unmeasurable without a sealed arm).
3. **Motion set.** No pre-registered list of ≥10 motions exists;
   re-using closed motions risks adjudicator familiarity bias, new
   motions cost a full debate each (~2.8 h each on :8090).
4. **Compute-matching mechanism.** No harness enforces ±10% token
   matching across arms; the a-1 k-sizing work showed structural
   cost asymmetry (±10% band not met by design). How arms are
   token-budgeted must be specified before firing.
5. **Independence scoring.** The <80% compliance gate needs a scorer
   (human? model? transcript heuristic?) and a threshold
   definition — the in-room self-measurement on motion 02 itself was
   qualitative (three briefs, no shared citations).

## Cheaper path

If the sealed arm is dropped, the ablation collapses to 3 arms
(single / independent / debate) with MES/SC/CR only, and DER is
replaced by the qualitative compliance evidence already banked from
motion 02's own transcript. That version is ~1 day of GPU and needs
only unknowns 1, 3, 4, 5 resolved. The 4-arm version with a sealed
arm is a platform build first, burn second.

## ETA

Scoping: done (this note). Operationalization design doc: ~1 h
(docs only). 3-arm burn: ~1 day exclusive :8090. 4-arm burn:
platform build first (unknown), then multi-day.
