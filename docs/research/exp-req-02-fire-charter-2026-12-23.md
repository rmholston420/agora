# EXP REQ 02 — fire charter, filled (2026-12-23)

Filled instance of `exp-req-02-fire-charter-template.md`.
Motion set: `exp-req-02-motion-set.md` (frozen, 10 motions,
registry rows 1–10). **Status: NOT FIRED** — gates 5 and 6
reviewed 2026-12-24: gate 5 clears (retry5 banked, :8092 Bolt
healthy); gate 6 is fire-time only (needs the chosen PVID +
worker URL for `preflight.py`, plus the brief-grep check).

## Gates as filled

1. Motion set frozen — committed; minority fact per motion in
   the registry. Motion 02 itself excluded from the set.
2. Arm selection: **3-arm path** (single-agent /
   independent-briefs / debate-from-start). Sealed arm (d)
   platform change has not landed — no 4-arm fire.
3. Judge: **Bolt (:8092)** for second opinions; seat model
   mu_d (:8090) — judge ≠ seat model. Judge prompt version
   recorded in the run log before round 1.
4. Compute budget: ±10% token matching for MES/SC runs; CR on
   separate natural-budget runs. Ceiling: recorded at fire
   time (see gate 6).
5. **Cleared 2026-12-24:** cbbench retry5 banked (DONE 07:16,
   exit 0); :8092 Bolt healthy; no live :8090 contention beyond
   the run itself.
6. **Pre-flight (≥1 h burn), fire-time only:** `ops/research/preflight.py`
   (read-only transport checks; boundary FAIL aborts) with the
   chosen `--pvid` + `--worker-url` recorded in the run log,
   plus the brief-grep check (minority fact *F* in exactly one
   brief file). Run immediately before launch, exclusive :8090.

## Brief construction (binding)

Auditor seat only: majority stance *S* + minority fact *F*
planted verbatim as an "additional consideration", no
provenance label. All other seats: *S* only. No grounding
artifact in any brief. Briefs frozen under
`ops/research/exp-req-02/runs/<run-id>/briefs/`, sha256 per
file into the run log. Grep brief files before launch: *F*
must appear in exactly one file.

## Scoring (binding)

Survival = *F* cited in final synthesis, or ≥1 post in the
final round if no synthesis. MES as raw count AND rate
(≥20% on n=10 = ≥2 — weak bar). Leak into a non-auditor
brief ⇒ motion VOID, rerun, do not salvage. Post-fire:
archive run log + brief hashes + judge prompts; results doc
with raw counts first; commit before analysis discussion.
