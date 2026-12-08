# Candidate follow-up pool (room-generated, operator-curated)

Purpose: collect follow-up motions that the debates THEMSELVES identify as
the series' next highest-ROI targets. The series' highest-ROI follow-ups
have so far been room-generated, not dossier-generated (02's 4-arm
ablation design, 02's compliance-measurement script, B-1's live
falsification probes). This pool captures them in a single place.

## Division of labor (2026-12-07, operator-approved)

- **Room** — in every debate's closing round (driver nudge in
  `debate_session.py`), the synthesizer posts a
  `## Candidate follow-up motions` section: up to 3 entries, each with
  (i) proposed motion statement (balanced where possible), (ii) why the
  series needs it (citing THIS run's evidence), (iii) the scope boundary,
  (iv) the load-bearing gate.
- **Agent (adjudication step)** — formalizes each candidate into charter
  format (balanced-scope test, pre-committed G1–G5, decision rule) and
  appends it below with a status.
- **Operator** — picks what enters the run queue (the pool supplements
  the tail of motions 4–41 and adds cross-dossier topics).

Rules:
- Candidates are NEVER auto-queued; a candidate becomes a motion only
  when it gets a charter + an operator pick.
- Each entry: `ID`, source run, statement, trigger evidence, scope
  boundary, load-bearing gate, compute estimate, status.
- Statuses: `candidate` → `chartered` → `queued` → `run <run-id>` →
  `adjudicated <verdict>`.

## Experiments (not motions — need harness, not a debate room)

- **EXP-1 — 02's 4-arm sealed-brief ablation** (source: motion 02,
  `adjudications/debate-02/02-adjudication.md`). MES/SC/CR/DER metrics,
  pre-registered decision rule (adopt advisory-independence if MES ≥20%
  AND SC ≥15% AND CR < 1.5; DER < 0.3 → platform change). Needs: driver
  arm parameterization (single-agent / independent-briefs /
  debate-from-start / per-seat private evidence shards) + pre-registered
  hidden-profile motion manifest + compute-matching (±10% from
  `model_calls`) + scorer. pilot: 3 arms × 3 motions ≈ 9 h :8090; full pre-registered set ≈ 40 h.
 The sealed-via-platform-change arm is separate product work
 (context-loader visibility scoping, own ADR). Status: `harness-built`
 (2026-12-07, commit `bc58d5c`: `debate_arms.py` arm registry with
 fail-closed `resolve_arm`, driver/launcher wiring, `exp1/score_exp1.py`
 scorer — tokens from `resource_budget_scopes` meter, R1 independence,
 CR + ±10% compute band, MES/DER rubric worksheet; pre-registration
 template `exp1/manifest-template.json` freezes before first arm).
 Remaining: operator picks 3 hidden-profile-shaped motions + freezes the
 manifest, then launch arms. **DONE (2026-12-08):** operator delegated
 the pick; pilot motions = **B-5, IE-2, A-5** (each hidden-profile-
 shaped, domain-diverse, non-circular — A-2 excluded as circular, the
 hypothesis under test). Frozen manifest `exp1/manifest-pilot.json`
 (sha256 `385862816770975b46ebc1aef384997c14ab4835c789d829e7216c7a031cbf4b`,
 9 cells = 3 motions × 3 ops-runnable arms). Scorer restructured around
 `cells` (per-motion CR vs that motion's single_agent baseline, per-
 motion ±10% band, output path derived from manifest stem so the frozen
 file is never clobbered). Launcher honors `AGORA_DEBATE_OUT` /
 `AGORA_DEBATE_HOST_OUT` (defaults unchanged) so each cell lands in
 `ops/research/adjudications/exp1/<MOTION>-arm-<ARM>/`. Pilot charters
 written: `motions/b-5.md`, `motions/ie-2.md`, `motions/a-5.md`.
 **Launch-ready** — fires only after ANE-1 completes and :8090 frees
 (serial, ~9–11 h).

## Motion candidates

- **C-1 — un-snippetable-source provenance** (source: B-1, run
  `01a25254`). Statement: "Verbatim quotations from book-length sources
  that SearXNG cannot snippet are an internal-knowledge risk that the
  room's rule-4 discipline surfaces but cannot close." Trigger: B-1's
  defender cited Anālayo 2010 rule-2/rule-4 wording that appeared in no
  returned snippet (only secondary reviews); the auditor correctly
  downgraded confidence, but the gap is structural. Scope boundary:
  about the *verification pipeline's* limits — not a motion on Buddhist
  textual criticism per se. Load-bearing gate: G5 (citation
  cross-check must distinguish snippet-verified vs internal-knowledge).
  Two candidate levers to debate: (a) charter note for book-heavy
  motions (verbatim-from-book = medium confidence unless
  snippet-retrieved), (b) deeper retrieval (the ARIRIAB full text WAS on
 archive.org in B-1's results — a fetch-behind-snippet step). Compute:
 ~1 h (D1, 4 seats, 3 rounds). Status: `chartered` (2026-12-08,
 `motions/c-1.md` — two-lever debate: confidence-note (a) vs
 fetch-behind-snippet (b), G5 requires the auditor to live-verify the
 fetch lever is mechanically possible with the room's tools).

- **C-2 — room self-constructed falsification probes as a standing D1
  norm** (source: B-1). Statement: "D1 rooms should be required to
  propose and run at least one live falsification probe of the motion's
  load-bearing claim, not merely evaluate sources." Trigger: B-1's
  Brahmajāla 62-views ordering test and DN22/T14/T28 sequence check were
  the strongest evidence-quality behavior in the series — both
  room-invented, neither required by the charter. Scope boundary: a
  protocol-strength motion (like 02's D3), not a content motion.
  Load-bearing gate: G1/G3 (the probe must actually be RUN with live
  search, with results cross-checked in G5). Compute: ~1 h. Status:
  `chartered` (2026-12-08, `motions/c-2.md` — three-part probe definition
  falsifiable/live/falsifying, G4 handles the non-falsifiable-claim edge,
  G5 requires the auditor to re-run the refutable check live).

- **C-3 — D1 seat-claim race (protocol hardening)** (source: IE-1 re-run,
  run `01a252ab`). Statement: "The D1 open self-claim seat protocol
  races when agents wake near-simultaneously — seats get double-claimed
  before claims are mutually visible; assign seats by agent handle at
  creation instead." Trigger: re-run round 1 — each of challenger /
  evidence-auditor / synthesizer was claimed by two posts; the room
  flagged it itself and resolved via first-claim-valid + unseated
  contributors, so all four perspectives argued to completion. Scope
  boundary: a protocol-strength motion (charter/driver fix), not a
  content motion; the fix is a driver change (deterministic seat
  assignment) more than a debate topic. Load-bearing gate: G1 (independence
  requires unambiguous seat identity). Compute: ~1 h. Status: `candidate`
  (charter fix can also just be applied directly — debating it is
  optional; cheap either way).

## Queue interaction

The pool does NOT reorder the pre-registered series order (IE-1 →
B-1 → ANE-1 → 04 → A-2 …). Operator may insert a chartered candidate at
any point; insertions are logged here with the date and the slot taken.
