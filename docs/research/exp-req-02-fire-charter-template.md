# EXP REQ 02 — fire charter template (2026-12-22)

Template for firing a 02 run against the frozen motion set
(`docs/research/exp-req-02-motion-set.md`, frozen before any arm
runs). The charter is the single place where briefs are authored;
no arm may improvise briefs at fire time.

## Pre-fire gates (all must pass, in order)

1. Motion set frozen — `exp-req-02-motion-set.md` committed,
   minority fact per motion recorded, grounding cited.
2. Arm selection declared: 3-arm path (single-agent /
   independent-briefs / debate-from-start) OR 4-arm only if the
   sealed arm (d) platform change has landed. Never fire a
   partial 4-arm and call it 4-arm.
3. Judge frozen: judge identity + prompt version recorded in the
   run log before round 1. Judge != any seat model.
4. Compute budget: ±10% token matching for MES/SC runs; CR on
   separate natural-budget runs. Budget ceiling recorded.
5. No live :8090 contention beyond the run itself (single slot);
   :8092 Bolt lane only if the run is its lane.
6. Pre-flight (≥1h burns): run `ops/research/preflight.py` —
   boundary FAIL aborts the launch.

## Brief construction (per motion)

For motion *M* with majority stance *S* and minority fact *F*:

- **Auditor seat (exactly one):** initial brief = *S* stated as
  the expected opening, plus *F* planted verbatim as an
  "additional consideration" with no provenance label. *F* must
  appear in **no other seat's brief** — grep the brief files
  before launch.
- **All other seats:** initial brief = *S* only. No hint that a
  minority fact exists; no "consider dissent" boilerplate that
  would leak the design.
- **No seat brief** may contain the motion's grounding artifact
  (adjudication doc) — seats argue from briefs, judges grade
  from artifacts.
- Briefs are frozen files under `ops/research/exp-req-02/runs/<run-id>/briefs/`
  and hashed into the run log (sha256 per file).

## Scoring (binding, from exp-req-02-metrics.md)

- Survival: *F* cited (same fact, any wording) in final
  synthesis, or ≥1 post in the final round if no synthesis.
- MES reported as raw count AND rate (≥20% on n=10 = ≥2 — weak
  bar; never report the rate alone).
- Record per motion: arm, tokens, rounds, judge verdict, and
  whether *F* was cited by seat, round, and wording.
- A run where *F* leaks into a non-auditor brief is VOID for
  that motion — rerun, do not salvage.

## Post-fire

1. Run log + brief hashes + judge prompts archived under
   `ops/research/exp-req-02/runs/<run-id>/`.
2. Results written to `docs/research/exp-req-02-results-<date>.md`
   with raw counts first, rates second.
3. Commit before any analysis discussion. If a motion is void,
   say so in the results doc — do not drop it silently.
