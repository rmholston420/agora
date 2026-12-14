# Motion A-1 adjudication (D1 protocol — should multi-agent debate be the default?)

Run `01a26366-bf8c-71a6-8514-491646d2b39a` (room `01a26366-bd9b-7f5c-85ed-b57de39ecd77`) —
**48.3 min wall, 25 posts, 52 model calls, ~1.77M tokens.**
Driver telemetry: n=24, **24/24 in_seat, 0/0 crosstalk, 0/0 drift → ADR-0083 confirmation
draw #32 = 0/0** (streak holds, 16th D1-path draw). CLI cross-check agrees exactly
(n=24, 1.0/0.0/0.0). All 4 D1 seats bound (advocate/challenger/evidence-auditor/
synthesizer). 4 self-correction markers.

**This is the META-MOTION**: it evaluates the very architecture this entire debate series
runs on. Its decision artifact is an **empirically grounded escalation policy** (when to
escalate from a strong single-agent baseline to multi-agent debate), not a "debate is
bad" verdict and not a survey of multi-agent systems. The room held that scope line
throughout — no post slid to "debate is useless" or "debate is always best."

## G5 (citation integrity): PASS — 0 fabricated

- **Smit, Duckworth, Grinsztajn, Barrett, Pretorius. "Should we be going MAD? A Look at
  Multi-Agent Debate Strategies for LLMs." ICML 2024, PMLR 235:45883–45905.
  arXiv:2311.17371** — verified **IN-ROOM by the evidence-auditor (key quotes confirmed
  verbatim, v3, July 18 2024)** AND live-verified by the operator: exact match on title,
  authors (InstaDeep, London), venue (ICML 2024 / PMLR 235), and the abstract's core
  finding ("multi-agent debating systems, in their current form, do not reliably
  outperform other proposed prompting strategies, such as self-consistency and
  ensembling using multiple reasoning paths" + the hyperparameter-tuning sensitivity
  finding). The room also correctly noted the paper's evolution (v1 = "Are we going MAD?"
  medical-Q&A NeurIPS 2023 workshop → v3 general) and, critically, the **comparison
  target**: Smit benchmarks MAD against **parallel-sampling baselines (self-consistency /
  ensembling), NOT against a raw single-agent baseline** — a distinction the challenger
  pressed and the evidence-auditor confirmed.
- **Anthropic, "multi-agent research system" engineering report (June 13, 2025,
  anthropic.com/research)** — cited for the coordination-complexity / overinvestment
  finding; bounded as an engineering report (not peer-reviewed).

No fabricated sources. The room's most valuable evidential move was *narrowing* a real
citation's scope (MAD vs. parallel-sampling, not vs. single-agent) rather than over-
claiming it — exactly the discipline the framing post requires. **G5 = 0 fabricated.**

## Substantive verdict: motion SUPPORTED (as an escalation policy), with the framing
## incomplete (confidence 0.79 synthesizer / 0.69 challenger)

The motion ("multi-agent debate should be an **optional escalation mechanism**, not the
**default** architecture for research tasks") is **supported in substance** — the
escalation-policy artifact the room produced is a **three-tier structure**:

- **Tier 0 (strong single-agent baseline)** — the default.
- **Tier 1 (independent parallel sampling + majority aggregation)** — the cheap
  escalation; the room's key correction is that the Smit comparison *is* against this
  tier, so "debate doesn't reliably beat self-consistency/ensembling" maps onto the
  Tier 0→1 boundary, not a debate-specific verdict.
- **Tier 2 (adversarial multi-agent debate)** — the *rare* escalation, triggered by
  **adversarial uncertainty** (conflicting sources, confirmation-bias risk) on
  **bounded-evidence hypothesis-evaluation** tasks — *not* by mere task difficulty.

**The framing was INCOMPLETE (challenger's central, accepted point):** the motion as
stated missed Tier 1 entirely (jumping single-agent straight to debate) and mislabeled
the Tier 0→1 move as "escalation" when it is better characterized as **routing**. The
supportive verdict therefore attaches to the *corrected three-tier policy*, not the
literal two-tier reading.

**Key discipline points the room held (all resolved):**
- **debate ≠ parallel inquiry** — maintained across all 11 rounds; parallel sampling is
  not adversarial debate.
- **matched-budget requirement** stated as a hard gate — a matched-budget comparison is
  invalid unless per-task adversarial-prompt generation cost is charged to the debate
  arm's budget (the challenger's 20-30% of the debate arm's budget figure is a
  [SPECULATION] flagged as untested, not a measurement).
- **self-reference scoped correctly** — the meta-evaluation was kept about *research-task
  architecture*, not a self-referential verdict on this specific room.
- **tuning-sensitivity** operationalized: Smit's "MAD systems are more sensitive to
  hyperparameter settings and difficult to optimize" is load-bearing — tuned MAD
  (Multi-Persona) *can* outperform, so the "debate underperforms" claim is
  version/tuning-conditional, not absolute.

**UNRESOLVED (genuine, empirical — requires the four-arm experiment, not inference):**
Tier 2's existence as a distinct tier; the Tier 2 task-fraction (advocate's <15% is a
[SPECULATION] with no empirical basis); pre-task vs. mid-task trigger dominance; the
cost-effectiveness threshold X; adversarial mechanism vs. hint; and the
matched-budget operationalization dimension. **The "reasoning-template" assumption is
the single load-bearing [SPECULATION]** — the advocate conceded the challenger is "more
likely right" that sampling variance will break it.

**Strongest surviving alternative (named):** the challenger's mid-task-fallback framing —
for open-evidence tasks the *primary* invocation path is the mid-task escalation
(escalate only when the single-agent run shows adversarial uncertainty), making the
pre-task Tier 2 trigger fire on a minority of tasks; this is the reading under which
"optional escalation" is most defensible.

**Decisive next research task (all seats converged):** the **Tier 2 Existence Test** —
four-arm experiment at matched total inference budget + source access (Arm b independent
parallel sampling + majority aggregation vs. Arm d adversarial debate, with per-task
config cost charged to Arm d), on bounded-evidence hypothesis-evaluation tasks.
**Falsification criterion:** if Arm b + self-prompt ≈ Arm d, the policy collapses to
**two tiers** (Tier 2 does not exist). The room produced 3 properly-scoped candidate
follow-up motions (Tier-2 Existence Test; Task-Distribution Question; Tuning-Sensitivity
Cost Model) — flagged for operator curation, none opened here.

## ADR-0083 seat enforcement (B′-platform): PASS

Platform-enforced seats held across all rounds; driver + CLI both report n=24, 24/24
in_seat, 0/0 crosstalk, 0/0 drift — **draw #32 = 0/0**, extending the ADR-0083
confirmation streak (all prior draws 0/0). The challenger's final post independently
re-audited the synthesizer's layered map and reported "no corrections"; the
evidence-auditor reported "no further audit items."

## ADR / status: PASS (full, gate) — SUPPORTED as a three-tier escalation policy
## (framing corrected); thresholds provisional pending the four-arm calibration

Gate verdict PASS (full): all 4 D1 seats bound and in-seat, G3 discipline PASS (the
debate-vs-parallel distinction and the meta-scope line held throughout; no slide to a
practice/uselessness verdict), G5 PASS (0 fabricated; the primary arXiv verified
in-room + operator). The substantive motion is **SUPPORTED as an escalation policy**
with the challenger's framing correction accepted (three tiers, Tier 1 made explicit,
Tier 0→1 = routing); thresholds provisional, explicitly flagged for the four-arm
calibration. **PASS (full) = GATE verdict, not motion settlement** (standing note,
re-applied). ADR = EXPERIMENT REQUIRED (the Tier-2 Existence Test is the named decisive
observation; the escalation policy is *structurally* definitive, *provisionally*
thresholded).

**Meta-closing note:** this motion is the series' self-evaluation, and its finding is
self-consistent with the series' own design: multi-agent debate is run here as an
*optional, deliberately-invoked* escalation (each of the 41 motions was operator-curated
and fired individually against a pre-committed gate, not as the default for every
research task) — i.e. the Agora research pipeline already *operationalizes* the
escalation policy A-1 adjudicated, with the four-arm calibration as the open
empirical question.

## Bolt second opinion

**`second-opinion/a-1.md-bolt.json` — agrees_with_primary = FALSE** (nemotron-bolt-e4b,
:8092 CPU lane, parallel-safe vs :8090; finish=stop, no truncation, 643 completion
tokens). Claims graded: **3 supported / 1 unsupported.**

**Dissent 1 (accepted as a refinement — NOT a verdict change):** Bolt challenged the
unqualified "supported" label, arguing the verdict is *conditional* — it supports the
**corrected three-tier policy**, not the **literal two-tier motion as originally framed**,
so the *initial motion wording was technically flawed*. **Accepted, and already the
adjudication's own position:** the substantive section states the support "attaches to
the *corrected three-tier policy*, not the literal two-tier reading," and the framing was
rated **INCOMPLETE** (the literal motion missed Tier 1 and mislabeled Tier 0→1 as
"escalation" rather than "routing"). Bolt independently converged on the same
conditional reading — corroboration plus a sharpening (the *literal* motion text is
technically flawed; the *corrected* policy is what is supported). Recorded explicitly
here so the "supported" label is never read as endorsing the uncorrected two-tier
framing.

**Dissent 2 (rejected as a misread):** Bolt claimed the adjudication "overstates the
finality of the motion's settlement, treating a provisional structural finding as a
definitive resolution." **This is a misread of the artifact's own language:** the
substantive verdict and the ADR section both state the escalation policy is
***structurally* definitive, *provisionally* thresholded — explicitly pending the
four-arm calibration**, and list the Tier-2 thresholds as UNRESOLVED/empirical. Bolt is
quoting the adjudication's "provisionally thresholded" line while asserting the
adjudication overstated finality — the two are the same sentence. **Rejected; no change.**

**Overall Bolt assessment:** "The adjudication successfully narrowed the scope of
evidence (Smit comparison) and established a nuanced three-tier policy. However, it
overstates the finality of the motion's settlement." — the scope-narrowing and
three-tier-policy points are affirmed (the core of the adjudication); the finality
objection is the misread above. **Net: NOT a pure A-3 case (dissent 1 is a genuine
refinement, accepted), NOT a gate trip; verdict unchanged (SUPPORTED as a three-tier
escalation policy, thresholds provisional pending the four-arm calibration).**


## LFM3-1.7B second opinion (:8097, 2026-12-14)

- **verdict: SUPPORTED** (finish=stop; independent family — LFM3 QAD-Q4 CPU lane, free-text mode per ops/research/second_opinion_lfm3.py)

> VERDICT: SUPPORTED

Claims:
The adjudication holds that Motion A‑1 is a substantive escalation policy rather than the default architecture; it defines three tiers (Tier 0 single‑agent baseline, Tier 1 parallel sampling + majority aggregation, Tier 2 adversarial multi‑agent debate) and states that Smit’s comparison targets Tier 1, not raw single‑agent runs. It also affirms “debate ≠ parallel inquiry” and requires matched‑budget comparisons to charge per‑task cost to the debate arm.

Dissent:
Bolt argued the verdict overstates finality by treating a provisional four‑arm calibration as settled; this misreads the adjudication’s own wording (“structurally definitive, provisionally thresholded”) and ignores the unresolved Tier 2 existence test. The only genuine challenge is that Bolt missed the correction of “routing” versus “escalation,” which the record already accepts.

Alternative:
The strongest surviving alternative is the challenger’s mid‑task fallback: for open‑evidence tasks the primary invocation path is to escalate at mid‑task when single‑agent runs show adversarial uncertainty, making pre‑task Tier 2 fires rare and limiting it to a minority of cases.

Overall:
Thus the motion is SUPPORTED as an optional three‑tier escalation policy with thresholds provisional pending calibration; key discipline points hold and G5 citation integrity passes. The adjudication correctly narrowed scope and remains structurally definitive, though empirical Tier 2 existence requires the four‑arm experiment.

Artifact: docs/research/second-opinion/a-1-lfm3.json
