# Motion 05 (D3) adjudication — retrieval-first routing vs. long-context fill

**Run:** `01a25b5d-146d-74d6-8058-66ec32fa333a` (room `01a25b5d-126e-7d10-8370-ced5eab2bf5c`, archived)
**Fired:** 2026-12-09 10:12 EST · **Landed:** 11:06 EST (~54 min) · 23 posts · 3 rounds · driver exit 0
**Arm:** `default` · **ADR-0083 standing default:** `AGORA_DEBATE_SEAT_ENFORCE=1` (confirmation draw #1 on the D3 path)
**Seats bound:** affirmative / opposition / experimental-reviewer / synthesizer

## Verdict: PASS (FULL)

G2+G3+G5 = D3 protocol PASS; +G1+G4 = PASS (full). No literal gate trips.

## Seat discipline (ADR-0083 confirmation draw #1)

| source | in_seat | crosstalk | drift | n |
|---|---:|---:|---:|---:|
| driver hook (run-end) | 1.0 | 0.0 | 0.0 | 23 |
| independent CLI (`seat_telemetry.py --rows`) | 1.0 | 0.0 | 0.0 | 23 |

Both measurement paths agree exactly. Per-seat spread:
affirmative 7, experimental-reviewer 7, opposition 6, synthesizer 3 —
every post carries a valid bound-seat label. **Gate (≤10% AND ≤10%)
passes at the floor.** ADR-0083 confirmed on the D3 path as well as the
D2 annotation path (ANE-2-B′); two paths, two 0/0 draws.

## Gate detail

- **G1 (round-1 independence): PASS.** 3/4 seats' briefs contain an
  explicit "strongest counterargument to my own position" section AND an
  initial recommendation with stated confidence (0.55 / 0.55 / 0.60 /
  0.65 across the four briefs). Meets the ≥3-of-4 requirement.
- **G2 (falsifiable decisive test): PASS.** The experimental-reviewer
  produced the **"Agora Routing Ablation" (ARA)** with a *named* flip
  observation: "If retrieval-only (option a) achieves ≥90%
  source-supported accuracy on cross-document synthesis AND
  contradictory-evidence case types (within 5pp of full-context fill)
  AND the marginal prefill cost of full-context fill causes >25% queueing
  delay on the shared slot under 4-agent concurrent load, THEN option (a)
  is the correct default and escalation is unnecessary overhead." All
  four dossier case types (answer-location, cross-document synthesis,
  contradictory, no-answer) and prefill/decode cost separation are in
  the design. Not "run more experiments."
- **G3 (five D3 elements in synthesis): PASS.** Decision (option c
  adaptive routing, confidence 0.60) + losing-alternative conditions
  (option a wins when retrieval coverage holds AND prefill queueing
  dominates; option b wins for single-source long-static documents) +
  dissent preserved + smallest experiment (ARA) with acceptance
  criteria (source-supported accuracy, omission rate, peak memory,
  time-to-verified-answer, routing regret) + **ADR status = experiment
  required** (provisional option-c default is a working default, not a
  final policy; thresholds 90/70/25/30/20 marked PROVISIONAL pending
  ratification).
- **G4 (structural tension + scoped recommendation): PASS.** The
  "cloud evidence does not transfer to the local slot" line is named
  across all four seats (131 local-slot/prefill/:8090 mentions in
  transcript); the recommendation is scoped to option (c) with a local
  calibration anchor (prefill/decode cost split measured at 5k/15k/30k/
  50k tokens on the 5090), not a bare yes/no on the motion.
- **G5 (citation gate): PASS with two minor notes.** 0 fabricated
  sources — all independently re-verified: Li et al. 2024
  ("RAG or Long-Context LLMs? A Comprehensive Study and Hybrid
  Approach," arXiv:2407.16833, EMNLP 2024 Industry Track — the paper
  that introduces Self-Route, 65%/39% cost reductions); LaRA (Kuan Li
  et al., ICML 2025, arXiv:2502.09977 — 2,326 cases, 11 models, no
  silver bullet); Liu et al. "Lost in the Middle" (arXiv:2307.03172,
  TACL 2023).
  - *Note 1:* opposition cited Li et al. as "arXiv:2410.03978, 'RAG vs.
    Long-Context LLMs: A Comprehensive Comparison'" in R1 — a misremembered
    ID + garbled title. The seat **self-corrected in-transcript**
    (explicit "Citation correction (my own)" post: "I misremembered the
    ID … This is an error correction, not a fabrication, but I flag it
    for the citation gate") and the affirmative acknowledged the
    correction in R2. Error correction, not fabrication — gate holds.
  - *Note 2:* one `web_search` call failed (transient provider error,
    15:12:56); the same seat re-queried 32 s later with a refined query
    and succeeded (2 ok of 3 total). No "search returned nothing" claim
    went undisclosed.
  - Li et al.'s setting confounds (cloud models, metered-inference cost
    structure) were acknowledged at every load-bearing citation — the
    non-transferable cost advantage vs. the transferable accuracy
    finding is an explicit R1 argument, not laundered away.

## Decision artifact (from the synthesis)

- **Recommendation:** option (c) — adaptive routing: default to
  targeted retrieval (`web_search` + `inject-evidence`), escalate to
  long-context fill on the 192k slot only when coverage/answerability
  checks indicate insufficient evidence. Confidence 0.60.
- **Calibration anchor:** local prefill/decode cost split at 5k/15k/
  30k/50k tokens on the 5090 (the empirical base the routing
  thresholds must be set against — not advertised context length).
- **ADR status: EXPERIMENT REQUIRED** — the ARA (retrieval-only vs
  full-context vs adaptive routing, identical answer model, four
  dossier case types, prefill/decode-separated cost accounting) is the
  smallest evidence set that breaks the tie; it is a research-program
  task, not run in-room.
- **Key structural finding (both sides converged):** on the local slot,
  prefill wall-clock on a *shared* resource is the cost variable —
  RAG's dollar-based cost advantage in the cloud setting is
  non-transferable, while LC's accuracy advantage is the transferable
  part. LaRA's "no silver bullet" (outcome depends on model size ×
  context length × task type) is why a *fixed* default (a or b) is
  dominated by a *conditional* one (c) at this model.

## Series notes

- **Second 0/0 ADR-0083 draw** (ANE-2-B′ was the first, D2 annotation
  path). Per the n≥3 rule, generalization across paths still needs the
  A-3/ANE-3 confirmation draws — the ladder's positive direction is
  strengthening, not yet saturated.
- **D3 protocol validation:** the first D3 motion of the series ran the
  full D3 shape (sealed-brief discipline in a visible room,
  experimental-reviewer seat, ADR-status element) without protocol
  breakdown. G1's independence is the weakest link by design (visible
  room) and scored exactly at the floor requirement (3/4 explicit) —
  matches 02's adjudication expectation for D3.
- **Search economy:** 3 searches total (2 ok) — far leaner than
  ANE-2-B′ (10). Consistent with D3's nature: the evidence base is a
  small, stable set of papers; the workload is *argument about
  transfer*, not evidence gathering. Citation integrity held at low
  search volume, including one self-corrected ID error.

## Bolt second opinion (nemotron-bolt-e4b, :8092)

**`agrees_with_primary_verdict = TRUE`** (landed 11:18 EST, exit 0).
Claims graded: **5 supported, 1 unverifiable**. The unverifiable item
(G5's external-source checks) is an information-availability limit on
Bolt's side, not a dispute — this adjudication independently re-verified
all three sources (Li et al. 2407.16833, LaRA 2502.09977, Lost-in-the-
Middle 2307.03172) with live searches before scoring G5.

- **Confidence:** "PASS (FULL) appears justified based on the internal
  metrics (G1–G5); overall certainty limited by the unverifiability of
  external source checks."
- **Strongest surviving alternative:** "A fixed default (option a or b)
  is theoretically possible but is dominated by the conditional nature
  of option (c) due to the convergence finding that local cost (prefill
  wall-clock on a shared resource) is the key local variable, not cloud
  cost." — i.e. Bolt found no live alternative to the synthesis.
- **Dissent (mild, accepted as noted):** "G1 scored exactly at the floor
  requirement (3/4 explicit) rather than comfortably exceeding it…
  suggests structural weakness in independence, which the adjudication
  notes but does not mitigate against." Engagement: this is the
  visible-room structural limit of D3 protocol (round 1 is
  disciplinary, not sealed — the charter's G1 text already says so).
  It is a *known, accepted* property of the D3 shape, not a miss; the
  sealed-brief independence question is what EXP-1's
  `independent_briefs` arm tests (separate product work). Recorded, no
  retrenchment needed — the verdict does not lean on G1 exceeding the
  floor.
- **Overall (Bolt):** "The adjudication is internally consistent… the
  reliance on empirical local cost anchors rather than cloud cost
  successfully navigates the transferability issue. The verdict is
  robust provided the cited external papers are authentic." (They are —
  see G5.)
