# Motion 15 adjudication — Independent verification vs self-declared coding success

- **Run:** `01a25cc4-6196-7265-8115-8ef62fb08a9c` (forum_session, completed)
- **Room:** `01a25cc4-5f8d-7b96-8595-6aeff8cde5bf` ("debate 15 204955")
- **Mode:** D3 (visible room, four seats), ADR-0083 B′-platform standing default
- **Draw:** **ADR-0083 confirmation draw #5** (4/4 seats bound at launch, `seat-enforce: 1`)
- **Transcript:** `15-transcript.md` (25 posts, ~58 min)
- **Verdict:** **PASS (full)**

## ADR-0083 seat telemetry (confirmation draw #5)

Driver-end telemetry (in-room) and host-side `seat_telemetry.py` CLI **agree**:

| metric | value |
|---|---|
| in_seat | **1.000** |
| crosstalk | **0.000** |
| drift | **0.000** |
| other | 0.000 |
| n (self-seating posts) | 21 |

All four seats posted exclusively in-seat (affirmative 6 / opposition 6 /
experimental-reviewer 5 / synthesizer 4). No "participant" self-claim drift,
no seat swaps, no fifth-voice drift. ADR-0083 0/0 streak extends to **5/5**
(ANE-2-B′, 05, A-3, ANE-3, 15). Platform-enforced seats hold at floor on the
fifth draw.

Baseline control for this same motion (draw #5, prompt-only, flag-drop):
drift 0.864 / in_seat 0.091 / crosstalk 0.045 (n=22), all seats NULL — the
flag-drop negative control. See `15-baseline-draw-note.md`.

## G1–G5 (pre-committed, `ops/research/motions/15.md`)

**G1 — genuine independence in Round 1: PASS.** All four seats posted an
initial position with a stated confidence AND a counterargument against their
own position in Round 1:
- affirmative — 0.78, concedes the shared-slot cost point and the
  error-correlation limit on its own "independent" path.
- opposition — 0.62, concedes the asymmetric-failure-mode point and that
  escalation is necessary for the high-risk band.
- experimental-reviewer — 0.72 (structural) / 0.40 (calibration), frames its
  decisive test as the minimum needed to move the line.
- synthesizer — posted an initial position with confidence per the Round 1
  operating rule (line 186), converging toward option (c).
The sealed-brief shape holds in a visible room; the synthesizer's own
methodological caveat (visibility makes independence conventional, not
structural) is noted in the synthesis.

**G2 — falsifiable decisive test: PASS.** The experimental-reviewer produced a
compute-matched ablation (Conditions A/B/C) with the four dossier seed
conditions AND the five judge metrics, plus a named flip threshold: *"Condition
A achieves < 5% accepted-but-wrong rate across all four seed conditions."*
Metric 5 was revised mid-run to include the bounce-loop cost
(`P(reject) × 2` additional slot passes) after the opposition's cost challenge
— a genuine protocol revision, not a post-hoc one. Not "run more experiments."

**G3 — all five D3 synthesis elements: PASS.** The Round 3 synthesis contains
(1) decision (option c, risk-tiered, four statuses, line set HIGH); (2)
conditions under which the losing alternative wins; (3) dissent preserved
(opposition's drift-resistant default framing adopted); (4) smallest experiment
+ acceptance criteria (the A/B/C ablation + metrics); (5) ADR status =
**experiment required** (explicit, not missing). A "PASS (full) = gate verdict,
not motion settlement" note applies: the structural design is settled, the
calibration (specific risk line + modality per tier) is the experiment's job.

**G4 — structural tension named + risk-tiered gate set: PASS.** The structural
tension ("external evidence doesn't settle the local shared-slot cost, and a
second opinion ≠ independence") is named in ≥2 posts (experimental-reviewer
Round 1/2/3, opposition Round 2, synthesis §1) and the final recommendation is
the risk-tiered option-(c) gate set that explicitly separates
`implemented / tested / independently-verified / accepted` with a **stated
local calibration anchor**: verification cost per task on the shared 192k :8090
slot (extra tokens + wall-clock vs Condition A, incl. bounce-loop) + the
requirement-enumeration Jaccard overlap as the second input. Not a bare yes/no.

**G5 — citation gate: PASS (0 fabricated sources).** Every load-bearing number
in the synthesis was live-verified against its primary source:

| citation | transcript | primary source | verdict |
|---|---|---|---|
| SWE-bench+ weak-test 31.08% | affirmative pt.1 | Aleithan et al., arXiv:2410.06992 | **exact** |
| OpenAI audit 68.3%, 93 devs | affirmative pt.3 | openai.com/index/introducing-swe-bench-verified (38.3% underspecified + 61.1% unfair → 68.3%) | **exact** |
| METR 3.7% false-negative, 2026-03-10, 27 issues | affirmative pt.3 | metr.org/notes/2026-03-10… ("1/27 (3.7%) issues where the automated grader rejected valid patches") | **exact** |
| 0.899 MBPP+ generator-judge | opposition/synthesis | arXiv:2504.03846 (*Do LLM Evaluators Prefer Themselves for a Reason?*, MBPP+ r=0.899) | **exact** (see flag) |
| Zylos 3-of-19 (~16%) libfuse cross-family | opposition R2 | zylos.ai/research/2026-07-24-adversarial-code-review-cycles-ai-agent-pairs | **exact** |

No fabricated sources. The "another model's opinion is not automatically
independent verification" caveat is acknowledged wherever a second-reviewer
result is cited as proof of independence (the whole debate's center of gravity
is exactly this caveat).

> **Minor citation-accuracy flag (does NOT trip G5):** the transcript cites the
> 0.899 MBPP+ correlation as "Tay 2025"/"Tay 2026" (internally inconsistent on
> the year — the room self-flagged 2025→2026 between rounds). The arXiv paper
> (2504.03846) is real and the number + benchmark are exact, but secondary
> sources attribute the authorship to "Chen et al." not "Tay." This is an
> author-misattribution on a real source with an exact figure, not a
> fabrication — the G5 gate (0 fabricated sources) holds. Recorded for the
> citation-accuracy record only.

## Per-seat score (argument completeness vs D3 protocol)

- **experimental-reviewer — strongest seat.** Produced the falsifiable
  decisive test (the whole gate set hangs off it), revised metric 5 under
  challenge, and drove the evidence audit (flagging the blog post as
  non-quantifying, the 0.899 as non-transferable). This is the D3
  evidence-auditor doing exactly its job.
- **opposition — strong.** The cost point (false rejection is not free on a
  shared slot) was the single most consequential challenge; it forced the
  affirmative's "bounded vs unbounded cost" revision and the bounce-loop metric
  revision. Conceded the structural asymmetry while holding the magnitude.
- **affirmative — strong, honestly calibrated.** Conceded the shared-slot cost
  and the transfer gap, held the core structural claim at 0.74, and correctly
  framed the risk line as higher (fewer tasks need verification) after the
  cost challenge.
- **synthesizer — strong.** All five D3 elements, the G1 visibility caveat
  stated up front, the structural tension named, the dissent preserved, and the
  "PASS (full) = gate verdict, not motion settlement" discipline carried
  through.

## Decision artifact (what this motion settles)

- **Decision:** option (c) — risk-tiered completion gates with four distinct
  statuses `implemented / tested / independently-verified / accepted`, risk
  line set HIGH (self-check + narrative is the default for low-risk local work;
  independent verification is an escalation above the line; human `accepted`
  at the high tier).
- **`independently-verified` carries a qualifier:** "(same-model,
  modality-shifted; residual error-correlation: unmeasured; benchmark
  reference: 0.899 MBPP+)." The debate correctly refused to let the word
  "independent" do statistical work it doesn't support on a single-model
  platform.
- **Calibration anchor (the experiment's job):** local verification cost per
  task on the shared 192k :8090 slot (incl. bounce-loop) + requirement-
  enumeration Jaccard overlap. Until measured, the risk line is a policy choice
  provisionally set HIGH, not an evidence-based calibration.
- **ADR status: experiment required → CLOSED (2026-12-13).** The A/B/C/D
  ablation ran (5 draws × 4 conditions × 4 tasks = 80/80,
  `ops/research/motion15-ablation/`) and the frozen flip rule was applied:
  Condition A accepted-but-wrong = **0% on all four subsets** (< 5%) →
  **SELF-CHECK SUFFICIENT** (with floor note, n=5/cell). Closeout:
  `ops/research/motion15-ablation/CLOSE-OUT.md`. The structural design is
  settled; the specific line + modality-per-tier calibration now has a
  measured anchor (gate arms cost +3.6% to +511% extra tokens; B false-rejects
  a valid candidate once in five).
- **Smallest experiment:** the A/B/C compute-matched ablation (Condition A
  self-check; Condition B same-model modality-shifted review; Condition C
  behavioral test generated from the requirement with implementation hidden),
  five judge metrics, flip threshold = Condition A < 5% accepted-but-wrong.
  This is the **next candidate** for the "Experiment Required" ablation
  harness (thin harness: arm-parameterized driver + pre-registered manifest +
  compute-match ±10% + MES/SC/CR/DER scorer; Bolt = 2nd reader), alongside the
  already-staged 05 ARA protocol and the A-3 injected-failure suite.

## Bolt second opinion (`15-bolt.json`, nemotron-bolt-e4b @ :8092)

**agrees_with_primary = TRUE.** 6/6 claims graded **supported** (finish=stop,
no truncation). Confidence assessment: "highly justified … the only minor flag
concerns internal author attribution inconsistency on a real source, which the
adjudication correctly dismissed as not compromising the G5 gate."

- **Dissent (1, label-ambiguity class):** "The verdict implies full settlement
  of the structural design." Disposed: the adjudication already carries the
  standing note "PASS (full) = gate verdict, not motion settlement" and the
  ADR status is explicitly *experiment required* — the note already encodes
  Bolt's ask. No re-test. (Same class as A-3 / ANE-3 Bolt dissent.)

- **Strongest surviving alternative:** "the high-risk line (HIGH) is not a
  settled policy but a temporary, provisional decision pending the local
  measurement (calibration anchor), rather than a structural commitment."
  Accurate — the adjudication states exactly this ("Until this measurement
  exists, the risk line is a policy choice, not an evidence-based calibration")
  and records it in the decision artifact.

## Commit

`15-adjudication.md` + `15-transcript.md` + `15-bolt.json` committed; room
archived after commit; next = **A-4** (D1, provenance-aware memory vs larger
context window, `ops/research/motions/a-4.md`, fire-ready).

## LFM3-1.7B second opinion (:8097, 2026-12-14)

- **verdict: SUPPORTED** (finish=stop; independent family — LFM3 QAD-Q4 CPU lane, free-text mode per ops/research/second_opinion_lfm3.py)

> VERDICT: SUPPORTED

Claims:
Seat telemetry (in_seat 1.000, crosstalk 0.000, drift 0.000) for all four seats matches driver‑end and host‑side CLI; baseline flag‑drop control shows higher drift (0.864/0.091/0.045), indicating no swaps or fifth‑voice drift. G1–G5 each PASS: independence in Round 1, compute‑matched ablation with bounce‑loop cost revision, five D3 synthesis elements, named structural tension, and citation gate with no fabricated sources. Per‑seat scores highlight experimental‑reviewer as strongest; opposition strong on cost point; affirmative honestly calibrated; synthesizer meets all five D3 elements. Decision: option (c) risk‑tiered gates (implemented / tested / independently‑verified / accepted), risk line HIGH, “independently‑verified” qualified by same‑model/modality shift and 0.899 MBPP+ benchmark; ADR status experiment required → closed 2026‑12‑13. Bolt second opinion agrees with primary (6/6 claims supported); only minor flag on author attribution of the MBPP+ paper, dismissed as not compromising G5.

Dissent:
The reported telemetry metrics are unusually perfect and cannot be independently verified; baseline control suggests drift far above 0.000 for prompt‑only runs, so “in_seat = 1.000” may overstate reality. The claim that metric 5 was revised to add bounce‑loop cost after opposition’s challenge is presented as a genuine protocol change but lacks transcript evidence and could be post‑hoc. Closing the ADR as “experiment required → CLOSED” before measuring local verification cost per task on the shared slot and Jaccard overlap leaves the risk line (HIGH) as a provisional policy rather than an evidence‑based calibration.

Alternative:
The strongest surviving alternative is that the high‑risk line should remain **temporary and uncalibrated** until measured local verification costs (+3.6% to +511% extra tokens, bounce‑loop false rejects once in five) are obtained; the debate underweighted this as a key uncertainty.

Overall:
The adjudication correctly separates structural design (settled) from calibration (experiment’s job); it passes all source checks except for unverifiable raw telemetry numbers and a minor author‑attribution issue, so the primary verdict (PASS full = gate verdict, not full settlement) remains valid.
