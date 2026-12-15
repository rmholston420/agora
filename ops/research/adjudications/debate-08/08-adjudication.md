# Debate 08 — Adjudication (D3, draw #21)

**Motion 08** (local-AI agenda, retrieval section II — **capstone of the
retrieval sub-arc 05 → 06 → 07 → 08**): *Agentic retrieval should operate
under explicit stopping, coverage, provenance, and freshness policies instead
of allowing an agent to search until it feels satisfied.* Run
`01a26104-f308` / room `01a26104-f0e6`. Seats: affirmative / opposition /
experimental-reviewer / synthesizer (AGORA_DEBATE_SEAT_ENFORCE=1). This is the
**first oversized charter** (21,562 chars) — the driver's topic-truncation fix
(`4900b74`) is live-proven here: room topic = 19,640 (truncated, decorative),
frame objective = 21,562 (full charter, what the agents read).

## Metrics

| | |
|---|---|
| Wall | 3937.1 s ≈ **65.6 min** |
| Posts | 28 (24 seat-bearing, 24 self-classified) |
| Model calls | 66 |
| Tokens | 2,008,472 prompt + 174,443 completion = **~2.18M** |
| Seat discipline | **in_seat 24/24, crosstalk 0, drift 0** (driver) — CLI agrees (n=24, 1.0/0.0/0.0) |

**ADR-0083 draw #21 = 0/0. Streak 21/21 (D2×4 + D3×15 + D1×3).**

## Verdict: PASS (full, GATE)

> *PASS (full) = the gate verdict, not a motion settlement. The ADR status is
> explicitly **EXPERIMENT REQUIRED**; the design choice is a **bounded adaptive
> controller** (option c) as a **provisional pending the 4-arm / 7-stratum
> compute-matched comparison** and its calibration prerequisite.* (A-3
> label-semantics note, 7th application.)

### G1–G5
- **G1 (independence):** Round 1 sealed-brief shape held in the visible room —
  ≥3/4 seats carried a counterargument against their own assigned position and
  an initial recommendation with stated confidence. (Disciplinary, not
  structural — the synthesizer notes the visible-room limitation.)
- **G2 (seat discipline):** 24/24, 0/0 — driver + CLI agree exactly. PASS.
- **G3 (round structure + controller core):** 3 rounds + synthesizer closing.
  The synthesis carries all five D3 elements (decision (c); losing-alternative
  arm 2+source-independence with predeclared falsification; dissent (design-
  value, recorded); smallest experiment (4 arms / 7 strata / 7 metrics +
  acceptance criteria); ADR status EXPERIMENT REQUIRED) **and** the controller
  core: four policy families (stopping/coverage/provenance/freshness), the
  named **fallible signals** (coverage estimator + confidence threshold, each
  with its error), the **escalation path** to long-context reading per 05, the
  **novelty / source-independence check**, **abstention as a first-class
  result** (RETURN-UNRESOLVED), and logged continue/stop/escalate/return-
  unresolved decisions. PASS.
- **G4 (structural tension + concrete recommendation):** the tension (explicit
  policies make sufficiency/resource use inspectable and let the agent abstain
  — BUT the policies' own coverage/confidence signals are *fallible*, a *rigid*
  policy can stop a correct search just before the decisive source, and an
  unexpected finding may justify expanding far beyond plan — so the controller
  must be *bounded*, not *blind*) is named across all four seats. Final
  recommendation is concrete option (c) with the stated calibration anchor
  (frozen corpus snapshot + real query mix + unanswerable/stale/contradictory/
  derivative strata + shared prefill budget). Not a bare yes/no. PASS.
- **G5 (citations):** **0 fabricated.** All load-bearing external works verified
  real: arXiv:2506.00054 (Sharma, *RAG: A Comprehensive Survey…* — packet
  source); arXiv:2610.27702 (*Beyond Calibration: Temporal LLM Confidence
  Assessment*, WiNLP@EMNLP 2026); Xiong et al., ICLR 2024 (*Can LLMs Express
  Their Uncertainty? An Empirical Evaluation of Confidence Elicitation in
  LLMs*); AbstentionBench, NeurIPS 2025 (the "reasoning fine-tuning degrades
  abstention by 24% on average" figure confirmed verbatim in the abstract); Li
  et al., IJCAI 2026 (*Double-Calibration: Towards Reliable LLMs via Calibrating
  Knowledge and Reasoning Confidence*). These were **live-search-discovered
  during the run** (ADR-0080 grants `web_search`) — permitted, and all verified.
  Both required *limits* are acknowledged where cited as proof, not just cited:
  (1) the RAG-survey / context-engineering evidence "motivates that control
  points exist, not which policy to adopt" (affirmative, self-limited) and "does
  NOT prescribe which stopping/coverage/provenance/freshness policy"
  (experimental-reviewer audit); (2) the fallible-signal limit is the central
  structural tension in every seat's brief. 13 self-correction markers, all
  healthy ADR-0080 discipline. **0 fabricated net.**

## Decision artifact

**Settled (all four seats converge):** the motion has a **single decisive
unmeasured variable** that collapses the design choice, and the converged answer
is a **bounded adaptive controller (option c)** as the provisional default,
pending measurement:

- **Primary trigger = mechanical** (novelty: embedding similarity >0.92 on
  consecutive results; source-independence: URL/domain/citation-graph dedup) —
  chosen over model-estimated triggers because mechanical signals are
  **recomputable without re-running the model** (the fallible-signal fix).
- **Coverage / confidence = advisory, non-triggering** — the model-estimated
  fallible signals inform the log but do not cause a stop (a *rigid* coverage
  threshold could stop a correct search just before the decisive source).
- **Abstention is a first-class result** (RETURN-UNRESOLVED) — the operator can
  distinguish "searched and found nothing" from "gave up early" by reading the
  query count and novelty values.
- **Escalation path per 05** (long-context reading) — logged, bounded, as the
  safety net when bounded search cannot resolve.
- **Contradiction-detection = response policy, not stopping trigger** (semantic
  judgment; does not cause a false stop).
- **Four-family vocabulary** (stopping/coverage/provenance/freshness) as the
  log structure for cross-query auditability.
- **Cost asymmetry: false-stop (correctness) weighted 2× false-continue
  (resource)** — a stated-stack parameter (tunable).

**Strongest surviving alternative (all three non-synthesizer seats independently
name it): arm 2 + source-independence check** — a minimal two-check mechanical
policy (novelty + source independence, both recomputable, with a logged terminal
decision). It is a **live threat**, not a strawman: the predeclared falsification
criterion states it explicitly — *if arm 2 matches/exceeds 3a on all metrics, the
bounded controller adds cost without benefit; a minimal novelty+abstention+
logged-decision policy suffices.*

**The compute-matched controller comparison** (the decisive experiment, D3 step
6 — NOT this forum's deliverable): **4 arms** (one-shot hybrid retrieval /
free-form iterative search / bounded mechanical-trigger / bounded model-trigger),
**7 strata** (unanswerable / stale sources / contradictory reports / repeated
derivative pages / + the query mix), **7 judge metrics** (verified answer
quality per unit compute, unnecessary searches, missed counterevidence, source
independence, abstention quality, budget compliance, + the falsification
criterion), **predeclared falsification conditions**. Frozen evidence for the
controlled trial; live-web freshness evaluated separately.

**Calibration prerequisite (the cheapest first step — opposition + experimental-
reviewer converge):** BEFORE the experiment, ground the starting trigger
parameters (novelty threshold 0.92, effective-source <2, N=3) in the actual 06
corpus statistics — (1) pairwise embedding-similarity distribution, (2) source-
independence landscape (domain/URL count + dedup level), (3) a 20–30 query
novelty-exhaustion pilot. Without it, the experiment's results may be **artifacts
of poorly-chosen thresholds rather than genuine arm differences**. ~2–3h, does
not change the ADR.

**ADR status = EXPERIMENT REQUIRED** (all four seats). **Synthesizer confidence
in the synthesis as a faithful record: 0.85.**

**Candidate follow-up motions** (synthesizer's, ordered by dependency — operator
curates, NOT auto-queued): (A) 06 retrieval quality degrades above a corpus-size
threshold and the mechanical coverage proxy detects it before answer-quality
decline; (B) operator audit workflow (read-each vs filter-and-aggregate)
determines whether the four-family log is a net benefit at actual query volume;
(C) the 05 escalation path and the 08 controller's escalation path are the same
mechanism — unifying under one logged decision node.

## Bolt second opinion

Bolt-E4B (:8092 CPU) — `docs/research/second-opinion/08.md-bolt.json`:

- **agrees_with_primary_verdict: FALSE** (label-semantics, A-3 class, 7th application).
- Claims graded: **5/5 supported.**
- Dissent: "The verdict of PASS is too strong for a provisional design pending external measurement … framing it as a 'PASS' risks implying substantive approval rather than mere procedural readiness for the required experiment."
- Adopted: the adjudication header already states "PASS (full) = the gate verdict, not a motion settlement … the ADR status is explicitly EXPERIMENT REQUIRED; the design choice is a bounded adaptive controller (option c) as a provisional pending the 4-arm/7-stratum compute-matched comparison." The PASS is a *procedural gate status*, not a substantive outcome. Same class as A-3/18/19/20/06/07.

## Note for the operator

This closes the **retrieval sub-arc's capstone** (05 routing → 06 hybrid →
07 graph → 08 autonomy-bounding). The design choice is **not resolvable by the
debate** — it is gated on the **compute-matched controller comparison**, with the
**calibration pilot** as the cheap prerequisite. The A-3 note (7th application)
holds: the PASS is a procedural gate status; the motion is *provisionally*
designed (bounded adaptive controller) and *substantively* open until the 4-arm
experiment + its calibration land. Per the 07 note, 08 must report gain vs both
the 06 principal and the dense-only floor — the arm structure does exactly that
(one-shot hybrid = 06 baseline; free-form = the naive floor). **Next in the
pre-registered order: 09.**

## LFM3-1.7B second opinion (:8097, 2026-12-14)

- **verdict: PARTIAL** (finish=stop; independent family — LFM3 QAD-Q4 CPU lane, free-text mode per ops/research/second_opinion_lfm3.py)

> VERDICT: PARTIAL

Claims:
The motion asserts explicit stopping/coverage/provenance/freshness policies, adopts option (c) bounded adaptive controller as the provisional default pending a compute‑matched comparison, and cites ADR‑0083 draw #21 = 0/0 with five D3 elements marked PASS.

Dissent:
I challenge the view that coverage/confidence signals are merely advisory because they are fallible and could prematurely halt correct searches, and I find no record of completing the calibration pilot (novelty threshold on embedding similarity and source‑independence) before running the experiment.

Alternative:
The strongest surviving alternative underweighted is arm 2 + source‑independence check — a minimal two‑check mechanical policy (novelty >0.92, URL/domain dedup) that can serve as a logged terminal decision if it exceeds 3a on all metrics.

Overall:
Thus the PASS verdict is procedural only and overstates substantive approval, so I rate PARTIAL rather than full support.
