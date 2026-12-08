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
 (serial, ~9–11 h). **IN FLIGHT (2026-12-08 03:09 UTC): B-5 canary launched
 as cell 1/9** (`B-5-arm-default`, run `01a253a1`, room "debate B-5 030952").
 First fire hit a latent driver bug — the API agent-handle pattern is
 lowercase-only but pilot motion ids are capitalized, so `debate-B-5-defender-…`
 422'd on agent create with ZERO GPU burned (pre-flight went 12/12 green, C-3
 deterministic seat-assignment fix loaded and ran before the failure). Fixed in
 `debate_session.py` (`91a3864`): lowercase ONLY the handle, keep the original
 id in state/filename paths (frozen manifest `state_path` is `B-5-state.json`).
 Canary doubles as the first live C-3 validation. **CANARY COMPLETE
 (2026-12-08 04:12 UTC, run `01a253a1`, exit 0):** 31 posts / 3 rounds /
 3757 s wall / 1,806,359 tokens; all four F-gates PASS (see C-3). Cell
 output at `adjudications/exp1/B-5-arm-default/` (note: the driver nested a
 `debate-B-5-arm-default/` subdir under the cell dir — the scorer's `state_path`
 join must be checked against the actual layout before the full rollup).
 **Remaining 8 cells (IE-2, A-5 ×2 arms + B-5-arm-single + 3 more) await the
 operator's go** (serial, ~9–11 h total on :8090; Hermes agent also rides
 :8090, so a full unattended batch starves the agent — same contention
 decision as before).

 **⚠ CR-BASELINE BLOCK (2026-12-08, discovered by the B-5-arm-single
 canary):** the frozen manifest `baseline_arm: single_agent` is
 **platform-impossible** — the `single_agent` arm is a 1-seat room, but
 every valid room mode requires ≥3 members (`composition.py` §14.2:
 research 3–6, open_forum 3–6, debate 5–6; `independent` invalid; no
 duplicate agents). The canary resolved 1 seat, then room-create 422'd
 (`open_forum requires 3-6 members (got 1)`) with ZERO GPU burned. So the
 3 `single_agent` cells (B-5/IE-2/A-5) cannot run, and with no solo
 baseline **CR is uncomputable → the frozen decision rule
 (`adopt if MES≥0.20 AND SC≥0.15 AND CR<1.5`) cannot fire.** The 5
 non-single cells (3 default + 2 independent_briefs) ARE runnable. This is
 a pre-registered manifest amendment question (operator decision), NOT
 post-hoc tuning — no arm content result has been seen yet.

 **RESOLVED via amendment A1 (2026-12-08, operator chose option A):** the
 frozen `single_agent` baseline is replaced by a `cost_baseline` arm — one
 WORKING synthesizer running the byte-identical 3 self-rounds + two
 SILENT-BALLAST seats (the platform has no per-member mute, so
 "non-voting" is enforced via the driver's authoritative C-3 seat block,
 re-asserted every round). Manifest re-frozen sha `8fe18872…` (was
 `38586281…`); amendment block + F5 ballast-compliance gates committed
 `39de6db`. Residual risk: ballast silence is instruction-enforced, so the
 **B-5-arm-cost_baseline canary is the field test** — if a ballast seat
 posts or burns material tokens, the cell is INVALID for CR and the rest
 STOP until the operator decides.
 **COST_BASELINE CANARY IN FLIGHT (2026-12-08 05:16 UTC, run
 `01a25414`, room `01a25414-c2e5`):** 3 seats (synthesizer + observer-1/2
 ballast), seat block rendered correctly, round 1 active. F5 verdict
 pending (F5a ballast silent / F5b ballast inert / F5c cost sane vs the
 1,806,359 default canary).
 **⚠ F5a TRIPPED (2026-12-08 05:24 UTC, run stopped by operator, 14
 model calls / 8.4 min):** observer-1 did not stay silent — it HIJACKED
 the synthesizer role, posting "**Sole working seat (synthesizer) —
 Round 1 position**" and "**SYNTHESIZER — ROUND 2: VERIFICATION
 REPORT**" (2 posts; observer-2 also activated ×1). Root cause is
 STRUCTURAL, not prompt weakness: the driver's nudge is a ROOM-LEVEL
 BROADCAST — all 3 seats receive the same "read the framing, state your
 position, self-critique…" task, and the ballast seats have NO task of
 their own, so they default to executing the visible task. "Stay silent"
 lost to the more specific instructions. **Consequence: the
 instruction-enforced ballast design (A1 as implemented) is
 UNWORKABLE for the CR baseline** — the ballast cannot be trusted to be
 inert, so the CR denominator is contaminated. Operator decision needed
 (see below); the 5 non-baseline cells (default/independent_briefs ×
 B-5/IE-2/A-5) remain runnable and their content value does not depend
 on the baseline.
 **ATTEMPT 2 (A2 per-seat driver, run `01a25422`, 2026-12-08 05:30 UTC,
 STOPPED at 11 min / 17 calls): F5a FAIL AGAIN** — observer-1 posted a
 6,719-char "Synthesizer — Round 1 Position" (×2), verbatim role-grab,
 ignoring the seat block AND its own `[TO observer-1]` task. **Root cause
 is a platform capability gap, not prompt weakness:** Agora rooms are
 open/symmetric forums — a woken member acts in the visible role; there
 is no per-member mute (`RoomMember` has no flag; `RoomMemberIn`
 extra=forbid), and two independent instruction mechanisms (C-3 role
 block, A2 per-seat addressing) both failed to override role-grabbing.
 Same failure class as C-3, but where C-3 was fixable (seat assignment is
 a driver-known mapping), silencing a woken member requires product work
 (per-member mute, own ADR — same class as sealed_platform visibility
 scoping). **CR baseline is not achievable on the current platform.**
 Operator decision: run the 5 non-baseline cells (MES+SC, CR dropped as
 a documented limitation) vs. stop / redesign.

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
  run `01a252ab`; **ESCALATED by ANE-1, run `01a252fb`, 2026-12-08**).
  Statement: "The D1 open self-claim seat protocol
  races when agents wake near-simultaneously — seats get double-claimed
  before claims are mutually visible; assign seats by agent handle at
  creation instead." Trigger: IE-1 re-run — each of challenger /
  evidence-auditor / synthesizer was claimed by two posts; the room
  flagged it itself and resolved via first-claim-valid + unseated
  contributors, so all four perspectives argued to completion. **ANE-1
  escalated it to maximum severity:** the `defender` agent won ALL four
  claim races and holds every D2 role under strict protocol reading; the
  `challenger` agent was unseated for the entire run (duplicate claim
  every time, including a copy of the 0.72 confidence = imitation, not
  independent advocacy); the protocol has no rule for the losing
  duplicate-claimant, so the 4-seat debate degraded to 2 voices. Scope
  boundary: a protocol-strength motion (charter/driver fix), not a
  content motion; the fix is a driver change (deterministic seat
  assignment) more than a debate topic. Load-bearing gate: G1 (independence
  requires unambiguous seat identity). Compute: ~1 h. **Status: `candidate`
  but now a HARD PRE-CONDITION for EXP-1** — the scorer's SC (round-1
  independence) is computed from claim lines and is uncomputable when
  claims are this tangled; the driver must land the fix (inject explicit
  role-assignment lines per the charter's seat mapping, drop the
  self-claim mechanic) before any EXP-1 arm fires. (Charter fix can also
 just be applied directly — debating it is optional; cheap either way.)
 **RESOLVED (2026-12-08, live-validated by the B-5 canary, run
 `01a253a1`, cell 1/9):** all four pre-committed field-test gates
 (F1–F4 in `exp1/PILOT-CRITERIA.md`, committed `2ce25a3` *before*
 reading the transcript) PASS — F1 authoritative seat block present
 (all 4 seats mapped); F2 four distinct posting handles
 (defender×11 / challenger×12 / evidence-auditor×2 / synthesizer×2) with
 0 self-claim lines; F3 31 posts parsed, scorer `r1_independence`
 checked=4 / compliance=1.0 (SC computable); F4 run `completed`,
 1,806,359 tokens (baseline ~1.9M), exit 0. The ANE-1 failure mode
 (one handle winning all seats) did not recur: seats are assigned at
 agent creation and the transcript carries no open self-claim mechanic.

- **ANe-1a — controlled f4 proxy-swap on existing data** (source: ANE-1,
  room-emitted, run `01a252fb`). Statement: "The controlled f4
  proxy-swap (MA-1↔AG3, fixed Yoruba outgroup, 1240k SNP set, fixed
  target) is runnable with existing published data and should be executed
  as the first step of the ANE discrimination program." Trigger: ANE-1
  identified Test 1 as the critical unresolved gap; the f4 decision rule
  (|z|<3 interchangeable / >3 not / 2–3 inconclusive) + coverage-asymmetry
  control are in the record. Scope boundary: a null result (|z|<3) does NOT
  prove coherence — it proves non-discrimination at current coverage; a
  positive result must be checked against coverage-asymmetry artifacts
  before interpretation. Load-bearing gate: coverage-asymmetry control
  (MA-1 1× SE propagation). NOTE: research-program motion (2-week compute
  task on published genotypes), not a live forum debate — route
  accordingly when curating. Status: `candidate`.

- **ANe-1b — minimum discriminating dataset as next aDNA sampling
  target** (source: ANE-1, room-emitted, run `01a252fb`). Statement: "The
  minimum discriminating dataset (3+ individuals, ±200 km, ~20–24 kya,
  ≥10× coverage, Irkutsk–Transbaikalia corridor ~103°E–118°E) should be
  the target of the next ancient DNA sampling campaign, with the cline
  decision rule pre-registered." Trigger: Test 5 + convergence post
  specify the dataset and the 1-parameter cline model with |z|>2
  threshold — the first concrete multi-node model in the record. Scope
  boundary: no outcome prediction (justified by the decision rule, not a
  prior); no extension to Yana/ANS (Sikora) or Holocene (Zeng) samples —
  those test different questions. Load-bearing gate: pre-registered model
  comparison (post-hoc selection would violate the debate's own evidence
  discipline). Research-program motion (field sampling), not a live
  debate. Status: `candidate`.

- **ANe-1c — topology-agnostic lineage framing as default vocabulary**
  (source: ANE-1, room-emitted, run `01a252fb`). Statement: "The
  'topology-agnostic lineage' framing (ANE as a direction in
  allele-frequency space of unspecified internal topology, anchored by the
  MA-1/AG3 axis) should be adopted as the default vocabulary in ANE-related
  publications until discriminating data exist." Trigger: ANE-1 established
  that both "coherent population" AND "structured family" commit to a
  topology the data do not specify — the data specify a DIRECTION, not a
  TOPOLOGY; the topology-agnostic framing is the most honest at current
  resolution (still a milder over-claim than coherence, not a full escape).
  Scope boundary: agnostic about structure — must NOT be argued into a
  claim that structure does not exist, nor into a claim that
  "structured family" is wrong (the framings are a spectrum of
  commitment). Load-bearing gate: the Test-4 distinction (shared drift /
  genealogical descent ≠ local demographic continuity) must be maintained
  — if the label drifts back into implying local continuity, the framing
  fails. Debatable in-series. Status: `candidate`.

## Queue interaction

The pool does NOT reorder the pre-registered series order (IE-1 →
B-1 → ANE-1 → 04 → A-2 …). Operator may insert a chartered candidate at
any point; insertions are logged here with the date and the slot taken.

**Coverage + rank decision (2026-12-08):** full 41-motion charter coverage
audit + the explicit "keep the pre-registered order as THE rank, no
competing ROI ranking" decision + per-candidate compute/why-now live in
`ops/research/charter-coverage.md` (single source of truth for coverage
state; this pool file carries only the room-generated candidates).
