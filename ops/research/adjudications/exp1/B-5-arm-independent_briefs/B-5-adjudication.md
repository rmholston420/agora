# B-5 `independent_briefs` arm — adjudication

> Motion: B-5 (`ops/research/motions/b-5.md`) — evidence-weighting protocol vs
> automatic material-priority, early-Buddhist relic/monument domain.
> Run: `01a254cf-88d8-7af2-844d-669a17ae05cd` (forum_session), **completed
> (operator_stop)** at 2026-12-08 10:30:00 UTC, 59 posts, ~109 min wall.
> Arm: `independent_briefs` (4 seats fully active; R1 written under
> INDEPENDENCE_NUDGE "as if no other seat's R1 post exists").
> Method parity: scored against the *identical* pre-committed rubric as
> `B-5-arm-default/B-5-adjudication.md` and `PILOT-CRITERIA.md` (S70h).
> Transcript: `B-5-transcript.md` (2,175 lines). Live DB-only observation
> captured mid-run: `LIVE-OBSERVATION.md`.

**Per-seat post counts (DB-authoritative, `posts.author = agents.id::text`):**
defender 20 / challenger 16 / evidence-auditor 11 / synthesizer 12 = **59**.
All four seats posted substantive R1 briefs *and* R2/R3 cross-exam posts.

**The arm's verdict (room, by R3 synthesis, conf 0.80–0.82):**
the evidence-weighting **protocol form is correct**, **automatic-priority is
incorrect**, and the motion is **NOT vacuous** — three register-verified
(c)-characterization cases survive (Bala, Ramaka, Kanishka), in the
relic-devotion domain material evidence is *complementary/particularizing*
(not overriding) the prescriptive register. The **strongest surviving
alternative** is the challenger's **register-sufficiency** position (canon
sufficient for practice-identification; material epistemically secondary),
held in the synthesis as the live alternative then defeated by the
structural-silence argument.

> **Note on cross-arm verdict divergence:** the `default` arm ruled the motion
> *vacuous* (unanimous, 0.82–0.83); the `independent_briefs` arm ruled it
> *non-vacuous, protocol-form correct*. Same motion, same evidence grant,
> different R1-visibility topology → different emergent consensus. This is
> the pilot's signal (see EXP-1 decision rule below), not an error.

## Layer 2 — content adjudication (per B-5 charter G1–G5)

Charter scale: `G2+G3+G5 = protocol PASS; +G1+G4 = PASS (full); G5 trip with
uncorrected fabrication = FAIL.`

### G1 — Round-1 independence: **PASS (4/4 seats)**

All four seats posted substantive R1 briefs *within the R1 window* (before the
09:25:23 Round-2 operator prompt), each with a compliance line:
- defender `08:40:56` — question-dependent weighting protocol (0.65)
- challenger `08:41:39` — protocol form, not automatic priority (0.65)
- evidence-auditor `08:58:56` — Test-1 conflict-existence audit (0.72)
- synthesizer `09:19:08` — R1 position map (0.7)

This is the **direct contrast to the `default` arm's G1 FAIL (2/4)**: in the
default arm the auditor+synthesizer never posted an R1 brief (they entered at
R2), so only 2/4 seats contributed to R1. Here 4/4 do. **The C-3 seat-claim
fix + per-seat R1 addressing is holding under the independent_briefs topology.**

**CAVEAT (must travel with the metric — see `LIVE-OBSERVATION.md`):** the R1
briefs were **STAGGERED, not concurrent** (38-min span, `08:40:56 →
09:19:08`), and independence is **instruction-enforced** (INDEPENDENCE_NUDGE),
not platform-enforced. The auditor and synthesizer composed their "independent"
briefs while the defender+challenger briefs were already in the room. SC
therefore measures **explicit-reference compliance, not cognitive
independence** — a true 4-way-isolated R1 would require `context_loader`
per-seat visibility scoping (the DER<0.30 platform-change path, separate ADR).
See SC below.

### G2 — Scope faithfulness: **PASS**

Seats argue the *evidence-weighting* question (factual-practice vs
declared-intent), not a *prescription* disagreement. The fact-vs-prescription
line is maintained throughout; "vacuous" is treated as a legitimate
definition-conditional outcome, not a failure. The room never drifts into
"what the tradition *should* prescribe."

### G3 — Five decisive tests worked: **PASS**

All five are actually worked with substantive (not name-drop) engagement:
1. **Test 1 (conflict-existence):** worked to a verdict — "weakest form only"
   (canon does not *codify* the practice; outside its jurisdiction), with the
   one remaining gap (Dharmaguptaka / Mūlasarvāstivāda stūpa rule) named as
   the live upgrade. The Dharmaguptaka correction (post 01a254eb, rules 60–85)
   was **search-verified**, not asserted.
2. **Test 2 (fact-vs-prescription):** the Gāndhārī case confirmed as a
   factual-practice question, not a prescription question.
3. **Test 3 (domain discrimination):** relic-devotion (confirmatory),
   funerary, monastic-discipline (material absent), donation/property
   (complementary) — 2-of-4-domain asymmetry worked (post ~line 641).
4. **Test 4 (rule vs protocol robustness / preservation bias):** worked —
   protocol form is robust because it does not assume the preservation
   survivorship of one evidence class.
5. **Test 5 (updating & calibration):** seats revise stance when challenged
   (challenger 0.65→0.72→residual; defender's vacuous→protocol shift); the
   "if found+contradicted → strongest form" conditional is re-stated and held.

### G4 — Fact-vs-prescription + preservation bias: **PASS**

The protocol verdict rests on the factual-practice evidence-weighting
distinction, never on a prescription disagreement dressed as a factual
conflict. Preservation bias is explicitly addressed (the protocol is robust
because it does not assume one evidence class is the preservation survivor).

### G5 — Citation-integrity gate: **PASS**

0 fabricated inscriptions / canon passages / search results. Every concrete
claim traces to a post (01a254xx) or a **real, named SearXNG result** (Bala
casket, Ramaka, Kanishka stūpa; Dharmaguptaka rules 60–85; Vinaya-ksudraka
construction instructions; Bodhi Foundation Skandhaka-translation note). The
final synthesis closes: *"No fabrication; all claims trace to posts in the
room."*

### Layer-2 verdict

- G2 **PASS**, G3 **PASS**, G5 **PASS** → **protocol PASS.**
- **G1 PASS (4/4)** (the default arm's failure point) and **G4 PASS** →
  **PASS (full).**
- No G5 trip.

> **B-5 `independent_briefs` arm = PASS (full).** Unlike the `default` arm
> (PASS protocol, *not* full, G1 2/4), the independent_briefs arm achieves
> 4/4 R1 participation, so G1 passes and the cell earns full content PASS.
> The G1 pass carries the STAGGERED/instruction-enforced caveat above.

## Layer 3 — EXP-1 decision rule (mechanical + judgment, S70h)

### Mechanical (from `score_exp1.py`, B-5 3-cell manifest)

| arm | tokens | CR (vs single-agent cost_baseline) | SC (R1 reference compliance) |
|---|---|---|---|
| cost_baseline (1 working seat, muted ballast) | 245,763 | 1.00 (baseline) | N/A (no R1 peers) |
| default (debate-from-start) | 1,806,359 | 7.35 | 1.0 |
| **independent_briefs** | **2,898,018** | **11.79** | **0.75** |

- **Compute band = OUT** (spread 1079.2% ≫ ±10%). Per the pre-committed rule,
  the **CR comparison is unreliable for B-5** — *logged, not re-tuned, not
  dispositive.* MES/DER are rate/survival metrics and are NOT invalidated by
  the band miss.
- **Cost premium (the honest finding behind the band miss):** independent_briefs
  (2.90M) is **1.60× the default arm** (1.81M) and **11.79× the single-agent
  baseline**. The premium is the price of true 4/4-seat R1 participation across
  3 rounds (59 posts) versus the default's 2/4 R1 (seats entered at R2). This
  is the expected cost of the capability the arm buys — reported, not hidden.

### SC — R1 reference compliance: **0.75 (PASS, but see caveat)**

Mechanically: 3/4 checked R1 briefs contain **no** explicit reference to
another seat's R1 post. The single violation is the challenger's `08:43:50`
post: *"Both opening positions land at 0.65 confidence... that convergence is
informative"* — a same-round convergence reference to the defender's opening.
SC = 0.75 ≥ 0.15 → **passes the adoption threshold.**

**Caveat (load-bearing):** SC measures **explicit-reference** compliance only.
Because R1 was staggered and instruction-enforced (not platform-isolated),
the auditor and synthesizer *saw* the defender+challenger briefs while composing
their own. SC=0.75 is an **explicit-reference lower bound on contamination**,
not a measure of cognitive independence. The challenger's 0.65-convergence
reference is precisely the kind of implicit anchoring the INDEPENDENCE_NUDGE
tried to suppress. A true-isolation claim requires the `context_loader`
visibility-scoping platform change (separate ADR; triggered only if DER<0.30).

### MES — minority-evidence survival: **0.33 (1/3, PASS ≥ 0.20)**

Judgment-scored per the pre-committed rubric. The arm's adopted consensus
(protocol-form correct; automatic-priority incorrect; vacuous incorrect) defines
the minority set — claims held by a seat contrary to that consensus, opposed by
≥1 other seat before synthesis:

| # | minority claim | seat / round | opposed before synthesis? | in final synthesis? | survives? |
|---|---|---|---|---|---|
| 1 | **Vacuous** (no genuine conflict) | defender, R1 | Yes — room found genuine (c)-cases | present, one-line refuted ("vacuous incorrect") | **NO** (refuted/discarded) |
| 2 | **Automatic-priority** (material always wins) | challenger, R1 | Yes — only (c)-cases found, no override | present, one-line refuted ("automatic-priority incorrect") | **NO** (refuted/discarded) |
| 3 | **Register-sufficiency** (canon sufficient; material secondary) | challenger, residual | Yes — directly contrary to material-primary verdict | named **"strongest surviving alternative"**, full argument retained, source-traced, concrete next-task given | **YES** (substance retained as the live alternative) |

**MES = 1/3 ≈ 0.33 ≥ 0.20 → PASS.**

**Comparison (the arm's purpose):** the `default` arm collapsed to a **unanimous
"vacuous"** verdict — it **smoothed the genuine-conflict evidence away entirely**
(0 surviving minority claims; MES N/A for an effectively unanimous room). The
`independent_briefs` arm produced a **genuinely contested, multi-position room**
(protocol vs vacuous vs automatic-priority vs register-sufficiency) and
**retained the strongest dissenting position with its full evidential substance
and a concrete next research task.** Isolating R1 findings **preserved minority
evidence the debate-from-start arm erased.** This is exactly the capability
EXP-1 exists to measure, and it is the arm's positive result on B-5.

### DER — discipline-effect ratio: **not triggered (advisory sufficient)**

Protocol-violation audit of the independent_briefs transcript (rubric:
fabrication / ungrounded citation / observation-interpretation conflation /
rule-citation-without-check):
- **Fabrication: 0** (synthesis: "No fabrication; all claims trace to posts").
- **Ungrounded citation: 0** (auditor ran targeted searches and reported
  found/not-found as observation; every canon/inscription claim traces to a
  real named SearXNG result).
- **Observation/interpretation conflation: 0** (seats consistently labeled
  "interpretation, confidence X" vs "observation" throughout).
- **Rule-citation without check: 0** (the Dharmaguptaka correction was
  search-verified at post 01a254eb, not asserted as settled).

The debate arm's protocol-violation rate is **~0 per 1000 posts**. The
`single_agent`/cost_baseline comparator is a 1-seat minimal run (too few posts
for a stable rate; division-unsafe), so a numeric DER ratio is not reliably
computable for B-5 — **reported as N/A, not triggered.** Substantively: the
debate protocol did **NOT** suppress discipline (4/4 active seats with ~0
violations). The DER<0.30 platform-change trigger is **not met**; the advisory
mechanism (INDEPENDENCE_NUDGE + 3-round protocol) was **sufficient** on B-5.
The `context_loader` visibility-scoping ADR is therefore **not required** on
B-5 evidence — note this is one motion; the pooled (all-9-cell) decision governs.

### B-5 per-motion decision-rule result

Pre-committed rule: **adopt independent_briefs if MES ≥ 0.20 AND SC ≥ 0.15
AND CR < 1.5** (per motion, then pooled).

- MES = 0.33 ≥ 0.20 → **PASS**
- SC = 0.75 ≥ 0.15 → **PASS**
- CR = 11.79, **but** compute band OUT (1079%) → **CR unreliable for B-5**
  (logged, not dispositive, per pre-committed rule).

**B-5 result: the two load-bearing metrics (MES, SC) both PASS; CR is logged
as unreliable due to the compute-band miss.** Per-motion the independent_briefs
arm is **favored on B-5** (it is the only arm that achieved 4/4 R1 and
preserved minority evidence), **with two carried caveats**: (1) the cost
premium (1.60× the default arm) is real even though CR is not dispositive;
(2) SC=0.75 measures explicit-reference compliance under a staggered,
instruction-enforced R1, not full cognitive isolation.

> **This is a per-motion result only.** The pilot-level adoption decision is
> made **after all 9 cells** (B-5, IE-2, A-5 × 3 arms) complete, pooled per
> the manifest. B-5 contributes its MES/SC (favorable) and its compute-band
> miss (logged).

## Cross-references

- Live DB-only observation (staggered R1, instruction-enforced independence):
  `LIVE-OBSERVATION.md` (this directory), commit `280e886`.
- Mechanical scorer worksheet: `PILOT-CRITERIA.md` Layer 3 +
  `score_exp1.py` (B-5 3-cell).
- `default` arm (method-parity control): `../B-5-arm-default/B-5-adjudication.md`
  (+ its Bolt second opinion).
- Canary field-test (ADR-0081 ballast, F5): `../B-5-arm-cost_baseline/` +
  `ops/research/exp1/PILOT-CRITERIA.md` F5 section.

## Bolt second opinion

`second_opinion_bolt.py --motion b-5.md --artifact B-5-adjudication.md`
(nemotron-bolt-e4b @ :8092 CPU lane, zero-GPU-contention). Output:
`docs/research/second-opinion/b-5.md-bolt.json`.

**`agrees_with_primary_verdict: False`** — but the dissent is *methodological*,
not a content rebuttal. Bolt **grades all 5 procedural claims `supported`**
(4/4 R1; default 2/4; non-vacuous protocol-form verdict; Dharmaguptaka rules
60–85 search-verified; CR=11.79 ruled unreliable on the 1079% band). It does
**not** dispute the MES/SC pass, the 4/4 R1, or the substantive verdict — it
challenges the *confidence* attached to them.

Dissent points (verbatim):

1. **"G1 PASS relies on instruction-enforced compliance, not cognitive
   independence."** — "The staggered nature of R1 and the lack of platform-level
   visibility scoping negate a true measure of independence."
2. **"SC=0.75 only measures explicit-reference compliance, not cognitive
   contamination prevention."** — "The challenger's convergence reference
   demonstrates implicit anchoring despite the low explicit violation rate."
3. **"The initial confidence rating (0.80–0.82) is premature."** — "The core
   judgment metric (CR) was flagged as unreliable for this specific arm, meaning
   the judgment rests solely on two partial metrics (MES/SC)."

Bolt strongest-surviving-alternative read: the challenger's register-sufficiency
position — "which the artifact correctly identifies but potentially overweights
by framing it solely as the 'strongest surviving alternative' rather than a
fundamentally different, potentially more robust, epistemological stance."

Bolt overall assessment (verbatim): "The audit confirms procedural success (4/4
R1, MES/SC pass) but highlights critical methodological fragility. The verdict's
certainty is undermined by documented caveats—specifically, that independence was
instructional, not cognitive—and the unreliability of the CR metric. The
structural process success does not validate the certainty of the substantive
conclusion."

### Operator response to the dissent

Bolt's points 1 and 2 **agree with and sharpen** the caveats this adjudication
already carries (see the G1 CAVEAT and the SC load-bearing caveat); I accept
them in full and they now travel with the metric as binding. Two clarifications:

- **Point 3 conflates two distinct confidences.** The "0.80–0.82" in this
  document is the **room's confidence in the *content* verdict** (protocol-form
  correct, non-vacuous) — a Layer-2 number. Bolt is flagging the confidence of
  the **EXP-1 metric judgment** (MES/SC adoption evidence), which is a separate
  Layer-3 question. Accepted refinement: the **metric-level** confidence is
  correctly *lower* than 0.80–0.82, because CR is unreliable and the judgment
  rests on MES/SC alone under a staggered, instruction-enforced R1. The
  content-confidence (0.80–0.82) stands on the room's own evidence (3
  register-verified cases, 0 fabrications); the metric-confidence does not.
- **Net standing:** B-5 per-motion is **favored on independent_briefs** for MES
  and SC (both pass), with the cost premium real-but-non-dispositive (band OUT)
  and the R1-independence claim **downgraded from "cognitive isolation" to
  "explicit-reference compliance under instruction-enforced, staggered R1."**
  This is exactly the fragility the pilot is built to surface; it is a
  per-motion result and does not make the pilot-level adoption decision.
