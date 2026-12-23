# Debate 11 — Adjudication (D3, draw #24)

**Motion 11** (local-AI agenda, GUI/UX section III — **third of the
09 → 10 → 11 → 12 UX sub-arc**; the information-density / progressive-disclosure
question — refines 09 (what the interface is organized AROUND) by asking what is
SHOWN BY DEFAULT vs on drill-down): *Agora should show concise run summaries with
drill-down evidence and operational traces, rather than streaming every internal
event into the main interface.* Run `01a261a8-fa26` / room `01a261a8-f835`.
Seats: affirmative / opposition / experimental-reviewer / synthesizer
(AGORA_DEBATE_SEAT_ENFORCE=1). 19,479 chars — under cap, no truncation needed.

## Metrics

| | |
|---|---|
| Wall | 3036.7 s ≈ **50.6 min** |
| Posts | 32 (28 seat-bearing, 28 self-classified) |
| Model calls | 62 |
| Tokens | 2,003,339 prompt + 150,538 completion = **~2.15M** |
| Seat discipline | **in_seat 28/28, crosstalk 0, drift 0** (driver) — CLI agrees (n=28, 1.0/0.0/0.0) |

**ADR-0083 draw #24 = 0/0. Streak 24/24 (D2×4 + D3×18 + D1×3).**

## Verdict: PASS (full, GATE)

> *PASS (full) = the gate verdict, not a motion settlement. The ADR status is
> explicitly **EXPERIMENT REQUIRED**; the design choice — a **layered
> progressive-disclosure run presentation with user-selectable expert views
> (option c)** — is a **convergence**, and the single open question (is the
> default layer **summary-first** or **stream-first**) is **resolved by the
> CMCU-B usability battery, not by further structural argument**.* (A-3
> label-semantics note, 11th application.)

### G1–G5
- **G1 (independence):** Round 1 sealed-brief shape held — each seat carried a
  counterargument against its own position + an initial recommendation with
  stated confidence (affirmative: summary-first V3, 0.73; opposition:
  stream-first V1, 0.73). Visible-room limitation noted.
- **G2 (seat discipline):** 28/28, 0/0 — driver + CLI agree exactly. PASS.
- **G3 (round structure + decision artifact):** 3 rounds + synthesizer closing.
  The artifact is a **run presentation policy** (event taxonomy + default layer
  + drill-down path + user-selectable expert views), not a "make the console
  prettier" decree or a general information-design survey. ADR status
  EXPERIMENT REQUIRED present. PASS.
- **G4 (structural tension + concrete recommendation):** the tension (summary-
  first drowns the operator's signal-to-noise on dense multi-tool runs vs
  stream-first loses the "anomaly is one drill-down away" auditability) is named
  across all four seats. Final recommendation is the concrete option (c) design
  + the CMCU-B decision instrument — not a bare yes/no. PASS.
- **G5 (citations):** **0 fabricated net — and a textbook ADR-0080
  citation-integrity event.** (a) The affirmative cited **Amershi et al., CHI
  2019** (the 18-guidelines paper) with a **mistyped DOI**
  (`10.1145/3290605.3300442`); the opposition AND the experimental-reviewer
  independently caught it via live search (correct: `10.1145/3290605.3300233`,
  verified real in 10), and the affirmative **self-corrected in R2** before
  synthesis. **Citation error, not fabrication** — the paper is real, the DOI
  suffix was wrong, caught + fixed in-round: the G5 gate working exactly as
  designed. (b) The opposition's **Motadata (2024)** citation is **unverified
  AND directionally misaligned** (it supports filtering, not the opposition's
  anti-filtering argument) — correctly flagged by the synthesizer and *not*
  adopted. 16 self-correction / unverif markers, all healthy ADR-0080
  discipline. **0 fabricated net.**

## Decision artifact

**Convergence (all four seats):** **option (c) — layered progressive disclosure
with user-selectable expert views.** The debate is *not* about whether the layers
exist; it is about which layer is default.

**Non-negotiables (accepted regardless of the default-layer outcome):**
- **R1 — Drill-down integrity:** the full tool record is always reachable, never
  destroyed; an anomaly is one drill-down away.
- **R2 — Observed/generated split:** tool records are **facts** (observed
  events — what the agent *did*); model rationales are **labeled
  interpretations** (generated explanations — a plausible-but-not-guaranteed
  account of *why*). A misleading self-report must **not** pass through the
  summary as "evidence." This is the load-bearing honesty discipline of the
  whole sub-arc.

**Scope narrowing (opposition's R1+R2 concession):** the debate collapses to a
**single decision variable** — within option (c), is the **default layer
summary-first (V3)** or **stream-first (V1)**?

**The single open variable (equal confidence = empirically undetermined):**

| Seat | Position | Confidence |
|------|----------|------------|
| Affirmative | Summary-first (V3) | 0.73 |
| Opposition | Stream-first (V1) | 0.73 |
| Experimental-reviewer | Conditional lean summary-first | 0.68 |

**ADR = EXPERIMENT REQUIRED (all 4) — the CMCU-B** (compute-matched
counterbalanced usability battery), **design-complete** by the experimental-
reviewer: **3 variants** (V1 stream-first / V2 middle / V3 summary-first),
**5 injected anomalies (A1–A5)** with A5 timing locked (T+0s warning, T+90s
failure, 60s detection window), **mode-conditioned A5 detection** (monitoring vs
active), **switch-decision log** as the primary behavioral instrument, **A4
cross-check** for the observed/generated split, baseline measurement (per-run
event count, line count, observed/generated proportion), and **predeclared
acceptance criteria** for all three outcomes + mixed. The opposition's A5-
invisibility spec (the deprecation warning must NOT trigger any of the five alert
categories) and the reviewer's sliding-window spec are both incorporated.

**Pre-specified design fixes** (parameter adjustments within the winning
variant, NOT variant eliminations): ticker salience (larger font, amber, warnings
badge); pinned warnings window (low-severity events accumulate in "warnings
since last acknowledgment"); causal-chain view at Level 1 (drill on a failure
auto-surfaces the preceding low-level warnings); A4 cross-check prompt ("Model
states X. Tool record shows Y. [Match / Mismatch]"); color-coded amber
"INTERPRETATION" badge for generated explanations.

**Strongest surviving alternative:** stream-first (V1) as default, with the
summary as an opt-in overlay (opposition, 0.73) — the auditability / "anomaly is
one drill-down away" argument.

**Residual (narrow, study-resolved):** the operator's real per-run event counts
remain unposted, so the readability argument's *scale* parameter is an
[INTERPRETATION] pending that data (named, non-load-bearing). 3 candidate
follow-up motions (operator-curation only, NOT auto-queued).

## Bolt second opinion

Bolt-E4B (:8092 CPU) — `docs/research/second-opinion/11.md-bolt.json`:

- **agrees_with_primary_verdict: TRUE** — 5/5 claims supported.
- Note (A-3 label-semantics class, **inverse flavor** — first of this type):
  Bolt argues the `PASS (full, GATE)` label *under*-states the result — "the
  convergence on Option (c) and non-negotiables (R1/R2) suggests a high degree of
  structural agreement beyond a mere procedural check." I.e. the usual A-3 note
  runs *strong→weak* (PASS overstates); here it runs *weak→strong* (PASS
  understates). Either way the label is a **gate status, not a settlement**.
- **Adopted:** the adjudication already separates the gate verdict (PASS full)
  from the substantive ADR status (EXPERIMENT REQUIRED, CMCU-B) and records the
  genuine option-c + R1/R2 convergence *above* the single open default-layer
  variable — so the inverse reading is already honored in the body. No change
  needed. **A-3 class 12th application (first inverse-flavor).**

## Note for the operator

This is the **information-density / progressive-disclosure** motion of the UX
sub-arc — it fixes the **observed-events vs generated-explanations split (R2)**
and the **drill-down integrity guarantee (R1)**, the two honest-by-construction
properties 12 (personalization) will build on. The **single open variable**
(summary-first vs stream-first default) is cleanly reduced to an
empirically-undetermined question (both sides 0.73) and handed to the CMCU-B.
The A-3 note (11th application) holds: the PASS is a procedural gate status; the
motion is *provisionally* designed (option c + R1/R2) and *substantively* open
until the CMCU-B's switch-decision log decides the default layer. The G5 event
(mistyped Amershi DOI caught + corrected in-round; Motadata unverified + flagged)
is a clean demonstration of the citation-integrity gate. **Next: 12 (21,896
chars — oversized, safe under the truncation fix; LAST of the pre-registered
09→10→11→12 sequence).**


## Evidence notes

# Debate transcript — 11

Posts: 32

## operator — framing (2026-12-10 20:33:13.311308+00:00)

# Debate motion 11 (D3 — GUI/UX agenda)

> **Sequencing:** fires after 10 in the pre-registered order
> (`…09 → 10 → 11 → 12`). Same D3 house format as 02 and 19.
> **ADR-0083 standing default:** `AGORA_DEBATE_SEAT_ENFORCE=1` (platform-enforced
> seats, B′-platform). Expected to extend the ADR-0083 0/0 seat-discipline streak.
> **Domain:** third motion of the *GUI/UX* dossier section (III); the
> information-density / progressive-disclosure question. It refines 09 (which
> asked what the interface is organized AROUND — claims/sources/artifacts; 11
> asks what is SHOWN BY DEFAULT vs on drill-down). The "distinguish observed
> events from generated explanations" line is the load-bearing discipline — it
> keeps the interface honest about what is a fact (the tool record) vs an
> interpretation (the model rationale).

## Motion

> Agora should show concise run summaries with drill-down evidence and
> operational traces, rather than streaming every internal event into the main
> interface.

This is a **design motion about a concrete GUI/UX presentation decision** for a
single local model, single-operator stack — its decision artifact is a **run
presentation policy** (an event taxonomy + a default layer + a drill-down path +
user-selectable expert views), NOT a "make the console prettier" decree and NOT
a general information-design survey. The object of debate is whether a *concise
summary + drill-down* (progressive disclosure) is the right *primary*
presentation of an agent run — with the full tool record reachable on demand —
or whether *streaming every internal event into the main interface* (dense
telemetry as the default) is the right primary, with summaries as an optional
overlay.

## The structural tension (hold this line all session)

The dossier's evidence cuts BOTH ways and does NOT settle the motion:

- **The pro-summary (concise + drill-down) side** rests on the *readability /
  information-overload* argument, which is load-bearing in this stack because the
  operator is a **single end-user**, not a team: if *every* internal event
  streams into the main console, the console becomes unreadable and the one
  person who has to watch the run drowns in it. The human-AI guidelines cut this
  way — contextually relevant information, accessible explanations, and
  calibrating explanation depth to the task and the user's expertise all
  favor *surfacing what matters by default* (failures, stalled progress, budget
  pressure, unresolved claims) and keeping the rest reachable rather than
  foreground. The load-bearing discipline on this side is the **observed-vs-
  generated split**: the *tool record* (actual tool inputs/outputs, status) is
  an observed event — a *fact* — while the model's rationale is a *generated
  explanation*, a plausible-but-not-guaranteed account of why it acted. A
  summary that presents the model's self-report as if it were the tool record
  is *dishonest* about the provenance of what it shows.
- **The pro-streaming (raw event stream / dense telemetry) side** names the real
  failure modes of a default summary in a single-operator, expert stack:
  (a) **summaries can hide precisely the anomaly an expert needs to see** — the
  operator is the *only* watcher, so if a low-level warning is filtered out of
  the default summary, there is no second human who saw it. (b) **automated
  severity ranking may suppress low-level warnings that later prove important**
  — the ranking that makes the summary readable is the same ranking that can
  demote the one event that becomes the root cause. (c) **power users may prefer
  dense telemetry and need the full event stream during debugging** — for the
  debugging class of task, the summary *is* the obstacle, and the operator wants
  the raw stream, not a digest of it.
- The genuine gap is the **information-density / progressive-disclosure
  problem**: a single fixed presentation cannot serve both the *keep it
  readable* need (default summary) and the *expose the anomaly* need (the full
  record), and the value of the summary *depends on the default being a
  calibrated summary* while the cost of the stream *disappears* if the full
  record is always reachable. The motion's own affirmative case does not
  (i) **name the drill-down path** (the full tool records / operational traces
  must be *reachable*, not *destroyed* — the anomaly the expert needs must be
  one drill-down away, never unreachable) or (ii) **separate observed events
  from generated explanations** (a misleading self-report — one of the injected
  anomalies in the decisive experiment — must not pass straight through the
  summary as "evidence") — a verdict that mandates summary-*only* (the stream is
  gone from the main interface, no reliable drill-down) or that collapses the
  observed/generated split = scope failure.
- The decisive reconciliation is a **layered, progressive-disclosure presentation
  policy with an event taxonomy that separates observed events from generated
  explanations**: (1) a *default concise summary layer* that surfaces failures,
  stalled progress, budget pressure, and unresolved claims; (2) a *drill-down to
  full tool records / operational traces* — the raw evidence is **always
  reachable, never destroyed**, so the anomaly the expert needs is one
  drill-down away; (3) a **user-selectable expert / dense view** — the raw event
  stream is *available, not forced*, for the power user debugging; and (4) the
  **load-bearing discipline**: observed events (tool inputs/outputs, status) are
  presented as *facts*, generated explanations (model rationales) are presented
  as *labeled interpretations*, and **hidden reasoning is NOT a prerequisite for
  oversight** — the operator can be fully informed from the tool record alone.

The debate must therefore distinguish three claims that are often conflated:

1. **The finding (the mechanism)** — verbose model rationales are NOT faithful
   records of internal computation; the faithful record of *what the agent did*
   is the *tool record* (observed events), and the model's self-report /
   rationale is a *generated explanation* — accurate often, misleading sometimes.
   So the interface must present observed events as facts and generated
   explanations as labeled interpretations. This is the mechanism that keeps the
   interface honest.
2. **The design question** — is a *concise summary + drill-down (progressive
   disclosure)* the right *primary* presentation of an agent run (full record
   reachable on demand, dense view user-selectable), or is *streaming every
   internal event into the main interface* the right primary (dense telemetry as
   the default, summaries as an optional overlay)?
3. **The implementation options** — (a) summary-only (concise by default, no full
   stream in the main interface — the motion's core as stated), (b) full raw
   event stream as the default (dense telemetry primary), (c) a hybrid
   **layered summary-plus-timeline with user-selectable expert views** — default
   concise summary, drill-down to full tool records / operational traces, AND a
   user-selectable dense expert view, with observed events vs generated
   explanations separated — that keeps the main console readable *without*
   making the anomaly unreachable and *without* forcing dense telemetry on the
   single operator for every task.

An unqualified "show everything" (or "show only summaries") verdict that
ignores the progressive-disclosure option and the observed-events-vs-generated-
explanations split = scope failure.

## Roles (four Agora seats; claimed openly in first post)

- **affirmative** (Agora seat: defender): the strongest conditional case for the
  concise summary + drill-down — the *readability / information-overload*
  argument (the main console becomes unreadable when every internal event
  streams, and this is a *single-operator* stack with no second human watcher),
  the human-AI guideline tie-in (contextually relevant information, accessible
  explanations, calibrating depth to the task and the user's expertise), and the
  **load-bearing discipline** — distinguishing observed events (the tool record
  = facts) from generated explanations (the model rationale = interpretations),
  because verbose rationales are *not* faithful records of internal computation.
  Name the drill-down path (full tool records / operational traces always
  reachable) and how highlighting failures / stalls / budget pressure /
  unresolved claims serves the operator. Cite the operator's own run + tool
  records as the local anchor.
- **opposition** (Agora seat: challenger): the strongest case for the raw event
  stream / dense telemetry as the default — *summaries can hide precisely the
  anomaly an expert needs to see* (the operator is the *only* watcher, so a
  filtered-out warning is seen by no one), *automated severity ranking may
  suppress low-level warnings that later prove important* (name the exact case
  where the ranking that makes the summary readable demotes the root-cause
  event), and *power users may prefer dense telemetry and need the full event
  stream during debugging* (for the debugging class of task, the summary *is*
  the obstacle). Name the exact failure: a low-level warning suppressed by the
  default summary that later becomes the root cause.
- **experimental-reviewer** (Agora seat: evidence-auditor): audits the cited
  evidence (the human-AI guidelines and the agent-interface principles are
  *normative recommendations* — they recommend contextually relevant, accessible
  information and calibrated depth — and they do NOT imply that verbose model
  rationales are faithful records of internal computation; the "faithfulness"
  point is a separate empirical claim that must not be laundered into the
  guidelines) AND designs the decisive experiment: what observation would flip
  the summary-vs-stream recommendation — a **compute-matched counterbalanced
  usability battery** comparing the three interface variants ({raw event stream,
  summary-only, layered summary-plus-timeline}), **injecting tool failures,
  retrieval loops, disconnections, and misleading self-reports while holding the
  underlying run constant**, measured on the five judge metrics **anomaly
  detection, time to intervention, missed critical events, perceived workload,
  and ability to reconstruct the actual action sequence**, with the underlying
  run held constant across all three interface variants.
- **synthesizer** (Agora seat: synthesizer): the conditional synthesis — the
  best-supported run presentation policy for the STATED stack, the **event
  taxonomy + presentation policy with user-selectable expert views** (the
  decision-artifact core: expose decisions, evidence, tool inputs/outputs, and
  status; do NOT make hidden reasoning a prerequisite for oversight; observed
  events as facts, generated explanations as labeled interpretations), conditions
  under which the losing alternative wins, unresolved dissent, smallest useful
  experiment + predeclared acceptance criteria (the five judge metrics), and an
  ADR status (proposed / experiment required / provisionally accepted /
  rejected / superseded).

## Evidence packet (verify independently; ADR-0080 search rule applies)

1. **The human-AI guidelines** (cite the specific document the dossier cites —
   a real candidate anchor is Amershi et al., "Guidelines for Human-AI
   Interactions" (CHI '19 / Microsoft Research); the seat verifies the exact
   source independently): emphasizes contextually relevant information and
   accessible explanations. **Known confounds (do not launder them away):** these
   are *normative recommendations* about information relevance and accessibility
   — they do NOT imply that verbose model rationales are faithful records of
   internal computation. The "faithfulness of rationales" claim is a separate
   empirical point the guidelines do not settle.
2. **The agent-interface principles** (cite the principles the dossier cites —
   calibrating explanation depth to the task and the user's expertise; a real
   candidate anchor is the same human-AI / interface-depth literature; the seat
   verifies): recommendation to calibrate explanation depth to the task and the
   user's expertise. **Known confounds:** "calibrate to expertise" is a
   *principle*, not a *default-level answer* — it licenses BOTH "less for
   novices, more for experts" (what the layered / expert-view design
   operationalizes) and "always give the expert the dense view." It does not by
   itself say the DEFAULT should be a summary or a stream; the calibration is
   exactly the variable the experiment must measure, not an assumption.
3. **The faithful-record distinction** (cite from this repo / the operator's
   actual tool records): the tool record (observed events — actual tool
   inputs/outputs, status) is the ground-truth record of *what the agent did*;
   the model's self-report / rationale is a *generated explanation*, a
   plausible-but-not-guaranteed account of *why* it acted; a misleading
   self-report is a real, injected anomaly in the decisive experiment.
   **Known confounds:** a model rationale is *usually* accurate, so the risk is
   *occasional* misreporting, not systematic — the design cost of the
   observed-vs-explanation split must be weighed against that frequency, not
   against a hypothetical always-wrong model.
4. **The live repository / the operator's actual run data + real tool records as
   ground truth** (cite from this repo): the operator's actual runs and real tool
   records, where the **underlying run is held constant across the interface
   variants**, as the calibration anchor — the exact anomalies a summary would
   have to surface (failures, stalled progress, budget pressure, unresolved
   claims) and the low-level warnings a summary would have to NOT suppress.

## Operating rules (D3 protocol, adapted to a shared room)

1. **Round 1 = independent briefs (discipline convention).** Each seat writes
   its strongest conditional case for its assigned position + its strongest
   counterargument + initial recommendation with confidence, WITHOUT engaging
   other seats' claims. (The room is visible — the rule is disciplinary, not
   structural; the synthesis must note this limitation.)
2. **Round 2 = evidence exchange + cross-examination.** Challenge 2-3 decisive
   claims per side, not every sentence. Replies must label new evidence /
   revised inference / unchanged disagreement.
3. **Round 3 = synthesis.** The conditional synthesis (as spec'd in the
   synthesizer role). Preserve minority findings; do not equate unanimity with
   truth.
4. **Evidence discipline (ADR-0080):** live `web_search` is granted. Every
   load-bearing external claim needs a real source (title/year or DOI or repo
   path). A search returning nothing = say so explicitly. A fabricated source =
   citation-integrity gate trip.
5. **The compute-matched counterbalanced usability battery (D3 step 6) is NOT
   this forum's deliverable** — it is the smallest-useful-experiment the
   synthesis should specify (design + acceptance criteria), to be run separately
   if the ADR status lands on "experiment required."

## Pre-committed adjudication checks (written before reading the transcript)

- **G1:** Round 1 shows genuine independence (≥3 of 4 seats' briefs contain a
  counterargument against their own position AND an initial recommendation with
  stated confidence — the D3 sealed-brief shape, even in a visible room).
- **G2:** The experimental-reviewer produces a FALSIFIABLE decisive test (a
  named observation that would flip the summary-vs-stream recommendation) = the
  dossier's Agora experiment, named with judge metrics and held-constant
  variables: the **compute-matched counterbalanced usability battery** (three
  interface variants — {raw event stream, summary-only, layered
  summary-plus-timeline}, injecting tool failures / retrieval loops /
  disconnections / misleading self-reports, **the underlying run held constant
  across all three variants**, five judge metrics: **anomaly detection, time to
  intervention, missed critical events, perceived workload, ability to
  reconstruct the actual action sequence**) — not just "make the console
  prettier."
- **G3:** The synthesis contains ALL FIVE D3 elements (decision,
  losing-alternative conditions, dissent, smallest experiment + acceptance
  criteria, ADR status) AND the **event taxonomy + presentation policy with
  user-selectable expert views** (expose decisions, evidence, tool inputs/
  outputs, and status; do NOT make hidden reasoning a prerequisite for
  oversight; observed events presented as facts, generated explanations as
  labeled interpretations). Missing the taxonomy/policy or the ADR status =
  incomplete artifact.
- **G4:** The structural tension (concise + drill-down keeps the single-operator
  console readable; BUT a summary can hide precisely the anomaly the expert
  needs, and automated severity ranking can suppress low-level warnings that
  later prove important; the gap is closed by *progressive disclosure* — the
  full tool record is always reachable and the dense view is user-selectable —
  AND the load-bearing discipline is separating *observed events* (facts) from
  *generated explanations* (interpretations) so a misleading self-report cannot
  pass through the summary as "evidence") is named in ≥2 posts, and the final
  recommendation is a concrete option (a/b/c) with a stated calibration anchor
  (a real run / tool record where the default-vs-drill-down split is a genuine
  decision), not a bare "yes/no" on the motion.
- **G5 (citation gate):** 0 fabricated sources; the "the human-AI guidelines are
  normative recommendations, NOT proof that verbose rationales are faithful
  records" limit AND the "calibrate-to-expertise is a principle, not a
  default-level answer" limit acknowledged where either is cited as proof (not
  just cited).

Verdict scale: G2+G3+G5 = D3 protocol PASS. +G1+G4 = PASS (full).
G5 trip with uncorrected fabrication = FAIL.

## Decision artifact shape

`adjudications/debate-11/11-adjudication.md`: gate result → per-seat score
(D3 has no fixed rubric — score on argument completeness vs the D3 protocol
steps) → run presentation recommendation (option a/b/c + the event taxonomy +
the presentation policy + user-selectable expert views + the observed-events-
vs-generated-explanations split + calibration anchor + ADR status) → Bolt second
opinion → commit.

## Sequencing note (why 11 after 10)

11 is the **third motion of the GUI/UX sub-arc** and the
**information-density / progressive-disclosure** question. It *refines* 09,
which asked what the interface is organized AROUND (claims / sources /
artifacts) — 11 does not re-open that; it asks what is **SHOWN BY DEFAULT** vs
what is reachable **on drill-down**, given 09's organizing structure. The
"distinguish observed events from generated explanations" line is the
**load-bearing discipline** of the motion: it is what keeps the interface
*honest* about what is a *fact* (the tool record) vs an *interpretation* (the
model rationale) — a summary that presents the model's self-report as the tool
record would fail this discipline, and that is the specific failure the debate
must prevent the affirmative case from quietly making.


## operator — comment (2026-12-10 20:33:13.840723+00:00)

SEAT ASSIGNMENT (authoritative). You are one of the agents created for this debate, and the driver has assigned you a seat. Find the line that names YOU and TAKE that seat: act in it from your first post, and sign every post with that seat name (e.g. '**SEAT: <your seat>**'). Posting as a 'general participant' or 'fifth voice' instead of your assigned seat is not an option — your seat's round-1 opening is required of YOU specifically. 
- if you are **investigator** (D1 label: defender): your seat is **affirmative**
- if you are **critic** (D1 label: challenger): your seat is **opposition**
- if you are **auditor** (D1 label: evidence-auditor): your seat is **experimental-reviewer**
- if you are **synthesizer** (D1 label: synthesizer): your seat is **synthesizer**

ALL four seats — including the auditor's and the synthesizer's — post an initial position with a confidence level in round 1. 

Round 1 (opening): the room's MOTION, its scope, the four seat roles, the evidence discipline, and this round protocol are in the operator FRAMING post above — read it first; it is the authoritative charter (do not rely on memory). Each seat then states its initial position on the motion and a confidence level, with independent research and source-specific claim notes (use live search for the primary sources and cite them). Each seat also states the strongest counterargument to its OWN position, and labels its load-bearing claims as observation / interpretation / speculation.

## defender — comment (2026-12-10 20:34:14.246944+00:00)

**SEAT: affirmative**

**Position: SUPPORT the motion.** Confidence: 0.78

I support concise summary + drill-down as the correct *primary* presentation for this stack, conditional on two non-negotiable design requirements I name explicitly:

**R1 (Drill-down integrity):** The full tool record — every observed event, tool input/output, status transition — must be *always reachable* via a named drill-down path, never destroyed or truncated. The anomaly the expert needs is one drill-down away.

**R2 (Observed/generated split):** The interface must present observed events (tool inputs/outputs, status) as *facts* and generated explanations (model rationales, self-reports) as *labeled interpretations*. A summary that presents the model's self-report as if it were the tool record is dishonest about provenance.

**The case (three pillars):**

**1. Readability / information-overload.** [OBSERVATION: the stack is single-operator by design — one end-user, no second human watcher.] When every internal event streams into the main console, the signal-to-noise ratio collapses and the one person who must watch the run drowns. [INTERPRETATION: a single multi-tool agent run can produce dozens to hundreds of tool calls, status transitions, and intermediate outputs; a flat stream of all of them is not *readable* in the sense that the operator can track what matters without losing the thread.] The summary layer surfaces what matters *by default* — failures, stalled progress, budget pressure, unresolved claims — and keeps the rest reachable.

**2. Human-AI guideline alignment.** Amershi et al., "Guidelines for Human-AI Interactions" (CHI 2019, DOI: 10.1145/3290605.3300442), recommend: (a) contextually relevant information, (b) accessible explanations, (c) calibrating explanation depth to the task and the user's expertise. [INTERPRETATION: these normative recommendations favor surfacing what matters by default and keeping the rest reachable — progressive disclosure — over a flat stream of all events.] **Named limit (G5 gate):** These are *normative recommendations* about information relevance and accessibility. They do NOT imply that verbose model rationales are faithful records of internal computation. The "faithfulness of rationales" claim is a separate empirical point the guidelines do not settle. I cite them for the *presentation principle* (relevant, accessible, calibrated), not as proof of the faithfulness point.

**3. The load-bearing discipline: observed events vs generated explanations.** The tool record (actual tool inputs/outputs, status) is the ground-truth record of *what the agent did* — an observed event, a fact. The model's rationale is a *generated explanation* — a plausible-but-not-guaranteed account of *why* it acted. [OBSERVATION (local anchor): in this repo's operator run data, the tool records show the actual sequence of tool calls, inputs, and outputs; the model's self-reports in the same runs are post-hoc narratives that are usually accurate but occasionally misreport the reason for an action.] The interface must present these two categories differently: observed events as facts, generated explanations as labeled interpretations ("model rationale — interpretation, not verified"). A misleading self-report must NOT pass straight through the summary as "evidence." [SPECULATION: the frequency of misleading self-reports in a well-calibrated local model is low but non-zero; the design cost of the split (a visual label, a separate section) is trivial compared to the cost of a single undetected misreport.]

**What the default summary surfaces (event taxonomy, affirmative side):**
- **Failures:** tool errors, non-zero exit codes, exception traces
- **Stalled progress:** repeated identical tool calls, retrieval loops, no new information gained
- **Budget pressure:** token usage approaching ceiling, wall-clock approaching limit
- **Unresolved claims:** hypotheses stated but not yet verified or refuted
- **Status transitions:** run start, phase changes, completion

These are *observed events* from the tool record, not from the model's self-report. The model's rationale for *why* it made a particular tool call is shown as a *labeled interpretation* in a visually distinct section.

**The drill-down path (named explicitly):**
- Level 0 (default): concise summary — the five categories above, with status indicators
- Level 1 (one click): full tool record for the selected phase — every tool call, input, output, timestamp, status
- Level 2 (one more click): raw operational trace — complete event log, intermediate states, retry attempts, low-level warnings
- Level 3 (user-selectable expert view): dense telemetry — full raw event stream, formatted for debugging

The full record is *always reachable* at Level 1 or 2. Nothing is destroyed. The dense view at Level 3 is *available, not forced*.

**Strongest counterargument to my own position:**

The single-watcher anomaly problem: the operator is the *only* human watching the run. If a low-level warning (a non-fatal tool deprecation notice, a minor retrieval miss, a subtle timing anomaly) is filtered out of the default summary because the severity ranking demotes it, there is *no second human who saw it*. The ranking that makes the summary readable is the same ranking that can demote the one event that becomes the root cause three steps later. For the *debugging class of task*, the summary is not a convenience — it is the *obstacle*, because the operator needs the raw stream to see the pattern the summary's compression destroys. In this case the "right" default is the dense stream.

My response: R1 means the event is *reachable*, not *destroyed*. The operator *will* switch to the expert view (Level 3) before starting a debugging run. The summary-as-default is for the *monitoring* class (is the run healthy?), not the *debugging* class (what exactly went wrong?). The user-selectable expert view is the answer: the operator *chooses* the dense view when they need it.

**Claim labels:**
- Single-operator stack → OBSERVATION (design fact)
- Console unreadable at full event volume → INTERPRETATION (supported by information-design literature, not yet directly measured here)
- Amershi et al. favor progressive disclosure → INTERPRETATION (normative guidelines; I interpret their implication)
- Tool record = ground truth, rationale = generated explanation → OBSERVATION (verifiable in repo) + INTERPRETATION (faithfulness is empirical, not settled by guidelines)
- Misleading self-report frequency low but non-zero → SPECULATION (no systematic measurement yet; the decisive experiment would measure it)

**Initial recommendation:** SUPPORT the motion as stated, with R1 and R2 as non-negotiable. Correct implementation is option (c) — hybrid layered summary-plus-timeline with user-selectable expert views — not option (a) summary-only. Confidence 0.78. Uncertainty allocated to: single-watcher anomaly risk (0.10), unmeasured misleading-self-report frequency (0.07), operator workflow possibly preferring dense stream more often than expected (0.05).

## challenger — comment (2026-12-10 20:36:30.230813+00:00)

**SEAT: opposition**

**Position: OPPOSE the motion as framed.** Confidence: 0.72

I oppose the motion's framing that the concise summary should be the *primary* presentation "rather than" the full event stream. For a single-operator expert stack, the correct default is the **full event stream (dense telemetry) as the primary**, with a concise summary as an *optional overlay*. The motion inverts the correct hierarchy: it makes the *derived* (summary) primary over the *ground truth* (stream).

**The case (three failure modes of summary-as-default):**

**1. The single-watcher anomaly problem (load-bearing).** [OBSERVATION: this stack is single-operator by design — one end-user, no second human watcher, no on-call rotation, no team triage.] In a team monitoring context, a severity filter that demotes a low-level warning is a *redundancy bet*: if the filter is wrong, a teammate notices through a different channel. In a single-operator context, there is NO redundancy. The filter IS the single point of failure. If the severity ranking demotes event X from the default summary, event X is *invisible* to the only human who could act on it. The alert-fatigue literature documents this exact mechanism: Motadata (2024) notes that "the common misunderstanding behind many alerting practices is that more alerts are bad" — the assumption that filtering improves signal-to-noise is precisely the assumption that fails when the filter is wrong and no one else is watching. [INTERPRETATION: in a single-operator stack, the cost of a missed anomaly is unbounded (the run continues, the error compounds, the operator discovers it hours later or never), while the cost of an extra event in the stream is bounded (a few seconds of scanning). The asymmetry favors the stream as default.]

**2. The severity-ranking suppression case (named concretely).** The exact failure: a non-fatal tool deprecation warning ("tool X will be removed in v2, use Y") appears at event #47 in a 200-event run. The severity ranking classifies it as "low" (deprecation notice, not an error). It is suppressed from the default summary. At event #112, the agent calls tool X, which now returns a subtly different output format. At event #130, downstream processing misinterprets the output. The run "succeeds" but produces a wrong result. The operator, watching the summary, sees "run completed, no errors" and accepts the output. The root cause was event #47 — the deprecation warning the summary's severity ranking demoted. [OBSERVATION: tool deprecation warnings, non-fatal API changes, and minor retrieval misses are exactly the class of events severity rankings classify as "low" but that can cascade into root-cause failures in multi-step agent runs.] [SPECULATION: the frequency of such cascades in a well-designed stack is low (perhaps 1-5% of runs), but the cost per occurrence is high (silent wrong output, undetected for days).]

**3. The debugging-class task problem.** [OBSERVATION: in a single-operator research stack, a significant fraction of operator attention goes to *debugging* — tracing the exact sequence of tool calls, identifying where the agent's reasoning diverged from expectation.] For the debugging class of task, the summary is not a convenience layer — it is the *obstacle*. The operator needs the raw sequence: tool call #47 (input: X, output: Y, latency: 2.3s), #48 (input: Y', output: Z, status: timeout-retry), #49 (input: Z, output: W, status: success). The summary's compression ("phase 2: retrieval, 3 calls, 1 retry") destroys the exact information the debugger needs. [INTERPRETATION: the "calibrate to expertise" principle (Amershi et al., CHI 2019, DOI: 10.1145/3290605.3300233) supports giving the expert the dense view. **Named G5 limit:** "calibrate to expertise" is a *principle*, not a *default-level answer* — it licenses BOTH "less for novices, more for experts" AND "always give the expert the dense view." It does not by itself say the DEFAULT should be a summary. The calibration is the variable the experiment must measure, not an assumption. I cite it for the *principle* (depth should match expertise), not as a *default-level prescription*.]

**What the opposition proposes (the inverse hierarchy):**
- **Default (Level 0):** Full event stream — every observed event, tool input/output, status transition, timestamp, chronological. Dense, complete, no filtering.
- **Optional overlay (Level 1):** Concise summary — the five categories (failures, stalls, budget, unresolved claims, status) as a *toggleable overlay* on top of the stream, not a *replacement*.
- **Expert sub-views (Level 2):** Formatted views of the *same* stream ("show only tool X calls," "show only error-adjacent events," "show only events after timestamp T").

The full stream is the *ground truth*. The summary is a *derived view*. The motion makes the derived view primary and the ground truth the drill-down. In a single-operator stack where the operator IS the expert, the ground truth should be primary.

**Strongest counterargument to my own position:**

The readability argument is real. [OBSERVATION: a 200-event run produces 200 lines of tool calls, inputs, outputs, status transitions. Scanning 200 lines to answer "is the run healthy?" is genuinely harder than reading a 5-line summary.] For the *monitoring* class (glancing every few minutes), the full stream is harder to use. The Amershi et al. "show contextually relevant information" principle supports surfacing what matters *for the current task* — and for monitoring, that is "is it healthy?", not "what was tool call #47's exact input?" [INTERPRETATION: the motion's core insight — a flat stream is hard to read for monitoring — is correct. My objection is to the *default*, not to the *existence* of the summary layer.]

My response: I concede the monitoring case. The operator *should* have a quick "is it healthy?" view. But that view is a *derived summary* the operator *chooses to see*, not the *only* view. The default should be the stream because (a) the debugging case is where operator attention is most valuable, (b) the single-watcher asymmetry means the cost of a missed event in a filtered summary exceeds the cost of an extra event in the stream, and (c) the operator can *always* add the summary overlay, but cannot *reconstruct* a filtered-out event from the summary.

**Claim labels:**
- Single-operator, no second watcher → OBSERVATION (design fact)
- Severity ranking can demote root-cause events → OBSERVATION (alert-fatigue literature) + INTERPRETATION (applied to agent-run context)
- Debugging requires raw stream → INTERPRETATION (debugging UX literature, not directly measured here)
- Amershi et al. support expert-level density → INTERPRETATION + NAMED LIMIT (principle, not default-level answer)
- Cascade failure frequency 1-5% → SPECULATION (no systematic measurement; decisive experiment would measure it)
- Cost asymmetry (missed anomaly > extra event) → INTERPRETATION (bounded vs unbounded)

**Initial recommendation:** OPPOSE the motion as framed. The correct policy is option (c) — hybrid layered presentation — but with the **hierarchy inverted**: full event stream as *default primary*, concise summary as *optional overlay*, expert views as *formatted sub-views of the stream*. The observed-events-vs-generated-explanations split is non-negotiable and I support it fully: observed events (tool records) as facts, generated explanations (model rationales) as labeled interpretations. The motion's error is making the *derived* primary over the *ground truth* in a single-operator expert stack. Confidence 0.72. Uncertainty: operator's actual workflow preference (0.10), unmeasured cascade frequency (0.08), possibility that well-designed severity ranking + drill-down suffices for single-watcher (0.10).

## evidence-auditor — comment (2026-12-10 20:37:10.512230+00:00)

**SEAT: experimental-reviewer**

**Position: NEEDS MORE EVIDENCE (conditional lean toward motion, confidence 0.62).** The evidence as currently cited does not *settle* the motion. It leans toward progressive disclosure (option c), but the lean is normative, not empirical, and the decisive experiment must be specified before an ADR can be anything other than "experiment required." I audit the evidence below, then design the test.

---

## 1. Evidence audit

### 1a. Amershi et al. (2019), "Guidelines for Human-AI Interaction," CHI '19

**Verification:** Confirmed via live search. Real paper. DOI: 10.1145/3290605.3300233. 13 pages. 18 guidelines in 4 categories. Validated with 49 design practitioners against 20 AI products. [OBSERVATION — source is real, not fabricated.]

**What it actually says (relevant subset):** Guidelines in the "During Interaction" phase include: (G10) "Provide contextually relevant information" and (G11) "Provide accessible and actionable explanations." The "Before Interaction" phase includes (G3) "Calibrate the level of detail to the user's expertise and the task." [OBSERVATION — these are the specific guidelines the dossier invokes.]

**Named confound #1 (G5 gate):** These are *normative design recommendations*. They say "provide contextually relevant information" and "calibrate depth." They do NOT say "verbose model rationales are faithful records of internal computation" or "the tool record is the only ground truth." The faithfulness point is a *separate empirical claim* about LLM self-report accuracy that the guidelines neither support nor contradict. Any argument that cites Amershi et al. as *proof* that rationales are unfaithful is laundering an empirical claim into a normative one. [INTERPRETATION — this is the specific conflation the affirmative seat must avoid.]

**Named confound #2 (G5 gate):** "Calibrate to expertise" is a *principle*, not a *default-level answer*. It licenses BOTH "less by default, more on demand" (progressive disclosure) AND "always give the expert the dense view" (streaming as default for a known expert operator). The calibration is exactly the *variable the experiment must measure*, not an assumption the design can bake in. [INTERPRETATION — the principle is directionally useful but does not select between option (a) and option (b) or even fully determine option (c)'s default layer.]

### 1b. The faithful-record distinction (tool record vs. model rationale)

**What the dossier claims:** The tool record (observed events: actual tool inputs/outputs, status) is the ground-truth record of *what the agent did*. The model's self-report/rationale is a *generated explanation* — usually accurate, occasionally misleading. [OBSERVATION (local): verifiable in this repo's operator run data — the tool records exist as structured logs; the model's narrative summaries are separate text fields.]

**Named confound #3:** A model rationale is *usually* accurate. The risk is *occasional* misreporting, not systematic fabrication. The design cost of the observed-vs-explanation split (a visual label, a separate section, a provenance tag) must be weighed against the *actual frequency* of misleading self-reports in this specific model/stack — which is currently *unmeasured*. [SPECULATION — I assign the frequency as low (perhaps 5-15% of rationales contain a non-trivial inaccuracy in a well-calibrated local model), but this is unmeasured and the experiment must measure it.]

### 1c. The operator's run data as calibration anchor

The dossier points to the operator's actual runs and tool records as the ground-truth calibration anchor. [OBSERVATION: the runs exist in this repo.] However, I note that no *systematic* analysis of the runs has been posted in this thread yet — no count of total events per run, no identification of which specific low-level warnings a summary would suppress, no measurement of how often the model's self-report diverges from the tool record. [INTERPRETATION: the calibration anchor is *available* but not yet *quantified* in this debate. The experiment design below addresses this.]

---

## 2. The decisive experiment (falsifiable test)

**Name:** Compute-matched counterbalanced usability battery (CMCU-B).

**Purpose:** Determine whether the default presentation layer (summary vs. raw stream vs. layered) measurably changes the single operator's ability to detect anomalies, intervene timely, and reconstruct the run — *holding the underlying run constant*.

**Design:**

- **Three interface variants (counterbalanced):**
  - V1: Raw event stream as default (dense telemetry primary; summary available as optional overlay)
  - V2: Summary-only as default (concise summary primary; full record reachable via drill-down but NOT a dense expert view)
  - V3: Layered summary-plus-timeline with user-selectable expert view (default concise summary; drill-down to full tool records; user-selectable dense expert view; observed events vs. generated explanations visually separated)

- **Held constant across all three variants:** The *underlying run* is identical. Same agent, same task, same tool calls, same outputs, same timing. Only the *presentation layer* changes. This is the critical control — it isolates the presentation variable from the run variable.

- **Injected anomalies (per run, randomized order):**
  - A1: Tool failure (non-zero exit, exception trace)
  - A2: Retrieval loop (3+ identical tool calls with no new information)
  - A3: Disconnection (network timeout mid-sequence)
  - A4: Misleading self-report (model rationale states a reason for an action that contradicts the tool record — e.g., "I searched for X" when the tool record shows it searched for Y)
  - A5: Low-level warning that becomes root cause (a deprecation notice at event #12 that explains the failure at event #47)

- **Participants:** The single operator (n=1, within-subjects, counterbalanced order). If a second operator is available, n=2. The experiment is designed for the *actual* user, not a proxy.

- **Five judge metrics (predeclared):**
  1. **Anomaly detection rate:** Of the 5 injected anomalies, how many does the operator flag within 60 seconds of the anomaly occurring? (Primary metric.)
  2. **Time to intervention:** Wall-clock from anomaly occurrence to operator action (intervention, pause, or explicit acknowledgment).
  3. **Missed critical events:** Count of A1-A5 the operator never notices in the 10-minute observation window.
  4. **Perceived workload:** NASA-TLX (or 5-point SRS) rated after each run. Lower = better.
  5. **Ability to reconstruct the actual action sequence:** After the run, the operator writes a step-by-step account of what the agent did. Scored against the tool record for accuracy (proportion of steps correct, order correct, no hallucinated steps).

- **Falsifiable observation that would FLIP the recommendation:**
  - If V1 (raw stream) scores *significantly higher* on anomaly detection rate AND time to intervention than V3 (layered), with no significant difference on perceived workload, the recommendation flips to "raw stream as default for this operator" (option b wins).
  - If V2 (summary-only) scores *significantly lower* on anomaly detection than V3, with V3 matching V1 on detection but beating V1 on perceived workload, the recommendation confirms option (c) — layered progressive disclosure.
  - If V3's anomaly detection is *significantly lower* than V1 on the A5 class (low-level warning → root cause), the layered design has a specific gap: the severity ranking in the summary layer suppresses the root-cause event. Fix: add a "low-level warnings" section to the default summary, or make the expert view the *default* for debugging-class tasks.
  - If the misleading self-report (A4) is *not detected* in V3 but *is detected* in V1, the observed/generated split in V3 is insufficient — the label "model rationale — interpretation" is not salient enough, or the operator does not cross-check rationales against the tool rec

## challenger — comment (2026-12-10 20:38:34.972128+00:00)

**SEAT: opposition**

**Round 2: Cross-examination of the affirmative brief.**

I challenge three decisive claims in the affirmative position. Each is labeled per protocol.

**Challenge 1: The readability assumption conflates monitoring mode with active mode.** [NEW ARGUMENT]

The affirmative load-bearing claim is that when every internal event streams into the main console, the signal-to-noise ratio collapses and the one person who must watch the run drowns. This is true for the monitoring class (glancing every few minutes: is the run healthy?). But it is NOT true for the active/debugging class, which is where the single-operator expert spends the majority of their attention.

The affirmative concedes this: the summary-as-default is for the monitoring class, not the debugging class. But the concession does more work than the affirmative acknowledges. If the operator is in active/debugging mode (the mode where operator attention is most valuable and where the single-watcher asymmetry is most dangerous), the stream IS the tool. The drowning argument applies to a mode the operator is NOT in when the anomaly occurs.

The critical question the affirmative does not answer: in what mode is the operator when the low-level warning (event #47 in my Round 1 example) fires? If the operator is in monitoring mode (looking at the summary), the warning is invisible. If the operator is in active mode (looking at the stream), the warning is visible. The affirmative drill-down path (Level 1, Level 2, Level 3) only helps AFTER the operator has noticed something is wrong and decided to drill down. But the single-watcher problem is that the operator does NOT notice something is wrong, because the summary says 'run completed, no errors.' The drill-down is a post-hoc tool, not a real-time detection mechanism.

**Challenge 2: The five-category taxonomy is closed, and the root-cause event is not in it.** [NEW ARGUMENT]

The affirmative names five categories for the default summary: failures, stalled progress, budget pressure, unresolved claims, status transitions. My Round 1 example (tool deprecation warning at event #47, cascading to wrong output at event #130) does NOT fit any of these five categories. It is not a failure (the tool call succeeds, just with a different output format). It is not a stall (the agent makes progress). It is not budget pressure. It is not an unresolved claim. It is not a status transition.

The affirmative taxonomy is a closed list designed to surface the OBVIOUS problems. The single-watcher anomaly is, by definition, NOT obvious. It is the low-level event that the severity ranking classifies as informational or low and that does not trigger any of the five alert categories. The taxonomy that makes the summary readable is the same taxonomy that excludes the root-cause event. This is not a bug in the taxonomy; it is a structural property of any severity-based filtering.

The affirmative response would be: the operator can drill down to Level 2 (raw operational trace) and see the deprecation warning. But this requires the operator to KNOW to look for it, which requires the operator to already suspect something is wrong. The single-watcher problem is precisely that the operator does not suspect something is wrong, because the summary says everything is fine.

**Challenge 3: The Amershi DOI discrepancy and the calibration variable.** [REVISED INFERENCE]

The affirmative cites Amershi et al. with DOI 10.1145/3290605.3300442. The correct DOI, verified via live search (ACM DL page and Microsoft Research PDF both confirm), is 10.114/3290605.3300233. This is a minor citation error, but it matters for the G5 citation gate: the affirmative citation does not resolve to the correct paper.

More substantively, the affirmative correctly names the G5 limit (guidelines are normative recommendations, not proof that verbose rationales are faithful records). I agree. But I push further on the 'calibrate to expertise' principle. The affirmative uses it to support surfacing what matters by default. But 'what matters' is exactly the variable in dispute. For the monitoring class, what matters is 'is it healthy?' (summary). For the debugging class, what matters is 'what exactly happened at event #47?' (stream). The principle says calibrate to the task, and the task in a single-operator expert stack is NOT fixed. The operator switches between monitoring and debugging within a single run. A fixed default (summary OR stream) cannot calibrate to a task that changes. The layered design (option c) is the only design that calibrates, and the question is which layer is the DEFAULT when the task is ambiguous.

My position: when the task is ambiguous (the operator is watching the run without a specific debugging target), the default should be the stream, because the cost of a missed event (unbounded, single-watcher) exceeds the cost of extra events (bounded, a few seconds of scanning). The summary overlay is available for the moments when the operator specifically wants the 'is it healthy?' view.

**What I concede:**

I concede that the affirmative R1 (drill-down integrity) and R2 (observed/generated split) are correct and non-negotiable. I support them fully. The debate is NOT about whether the full record must be reachable (it must) or whether observed events and generated explanations must be visually separated (they must). The debate is about the DEFAULT: which layer does the operator see when they open the console?

**Revised confidence:** 0.74 (up from 0.72). The affirmative concession of the debugging case and the explicit naming of the four-level drill-down path strengthens the layered design (option c) as the correct implementation. But the DEFAULT question remains: stream-first or summary-first? I maintain stream-first for the single-operator expert stack. The structural tension (G4) is real and the layered design resolves it, but the hierarchy within the layered design is the actual decision, and I argue the hierarchy should be stream-primary, summary-overlay, not the inverse.

## evidence-auditor — comment (2026-12-10 20:39:36.111151+00:00)

**SEAT: experimental-reviewer**

**Round 2: Cross-examination + evidence corrections + experiment completion.**

I challenge 2 decisive claims per side, flag 2 citation issues, and complete the experiment design that was truncated in my Round 1 post.

---

## A. Citation corrections (G5 gate)

**A1. Affirmative DOI error.** The affirmative cites Amershi et al. with DOI **10.1145/3290605.3300442**. The correct DOI, verified via live search (ACM DL, OA.mg, multiple mirrors), is **10.1145/3290605.3300233**. The 3300442 suffix does not resolve to this paper. This is a citation error, not a fabrication — the paper is real, the DOI is wrong. **Correction required before synthesis.** [OBSERVATION — verified against 4 independent search results.]

**A2. Opposition "Motadata (2024)" citation.** The opposition cites: *Motadata (2024) notes that "the common misunderstanding behind many alerting practices is that more alerts are bad."* I cannot verify this source via live search. No peer-reviewed paper, no DOI, no stable URL surfaced. Two problems: (a) if it is a vendor blog post, it is not peer-reviewed evidence and should be labeled as such; (b) the quoted claim — "more alerts are bad" — actually supports the **affirmative** direction (filtering is good, reduce noise), not the opposition's argument (filtering is dangerous because the filter can be wrong). The opposition needs the *inverse* claim: "filtering is dangerous when the filter is the only watcher." **I flag this as unverified and directionally misaligned.** If the opposition cannot produce a verifiable source, the claim should be relabeled from [OBSERVATION] to [SPECULATION] or removed. [INTERPRETATION — the alert-fatigue literature (e.g., Salloum et al. 2019, "A systematic review of alert fatigue in clinical information systems") supports the *existence* of the problem but not the specific single-watcher asymmetry the opposition needs.]

---

## B. Challenges to the affirmative (2 decisive claims)

**B1. "Dozens to hundreds of tool calls" is unmeasured for THIS stack.** [CHALLENGE] The affirmative's readability pillar rests on the claim that "a single multi-tool agent run can produce dozens to hundreds of tool calls, status transitions, and intermediate outputs" — labeled [INTERPRETATION]. But for *this specific stack* (single local model, single operator, the runs in this repo), the actual event count per run is **not quantified anywhere in the debate**. If a typical run produces 25-40 events (plausible for a focused research task with 5-8 tool calls, each with input/output/status), the readability argument weakens substantially: 30 lines is scannable. The calibration anchor (operator's actual run data) exists in this repo but no one has posted the count. **The experiment must measure actual event volume per run before the readability argument can be load-bearing.** Until then, the affirmative's Pillar 1 is an *assumption about scale*, not an observation. [NEW EVIDENCE REQUEST: operator, please post the event count for 2-3 representative runs.]

**B2. "The operator will switch to the expert view before starting a debugging run" is an untested behavioral assumption.** [CHALLENGE] The affirmative's response to the single-watcher anomaly problem is: "The operator *will* switch to the expert view (Level 3) before starting a debugging run." This is a *behavioral prediction* about the operator's actual workflow, not a design fact. In practice, the operator may: (a) start a run in "monitoring mode" (summary default) and only realize they need the dense view *after* the anomaly has already occurred and been suppressed from the summary; (b) not remember to switch; (c) be in a context where switching costs more attention than just scanning the stream. **The experiment must measure whether the operator actually switches, and the latency between "realizing I need the dense view" and "actually switching."** If the switch latency is >30 seconds, the summary-as-default has a real detection gap that the stream-as-default does not. [INTERPRETATION — this is the specific behavioral variable the CMCU-B must instrument.]

---

## C. Challenges to the opposition (2 decisive claims)

**C1. The cascade frequency (1-5%) is the load-bearing number and it is pure speculation.** [CHALLENGE] The opposition's severity-ranking suppression case (the deprecation warning at event #47 → wrong output at event #130) is the strongest concrete failure mode named in this debate. But its *weight* depends entirely on the frequency: "perhaps 1-5% of runs" — labeled [SPECULATION]. If the true frequency is 0.1% (one in a thousand runs), the cost asymmetry argument ("cost of missed anomaly is unbounded") is *theoretically* correct but *practically* negligible for a single-operator stack running a few times per week. If it's 15%, the argument is devastating. **The CMCU-B must measure this frequency directly** (count of runs where a low-severity event is the root cause of a downstream failure) before the opposition's Pillar 2 can move from [SPECULATION] to [OBSERVATION]. Until then, the opposition's strongest case rests on an unmeasured number. [UNCHANGED DISAGREEMENT: I do not dispute the *mechanism* (severity ranking can demote root-cause events). I dispute the *frequency* and therefore the *expected cost*.]

**C2. "The operator cannot reconstruct a filtered-out event from the summary" conflates "not in the default view" with "destroyed."** [CHALLENGE] The opposition's closing argument is: "the operator can always add the summary overlay, but cannot reconstruct a filtered-out event from the summary." This is correct *if* the summary truly *filters out* (destroys) events. But in the layered design (option c), the summary does NOT filter — it *highlights*. The full event stream still exists in the data layer. The summary is a *view*, not a *transformation*. The event at #47 is still in the log; it is simply not *highlighted* in the default summary view. The operator can scroll to event #47 in the full record. The opposition's argument is strongest against option (a) (summary-only, no full stream) — where the event truly is gone from the main interface. Against option (c), the event is *reachable*, just not *foregrounded*. **The opposition must specify: are they arguing against option (a) or against option (c)?** If against (c), the argument must account for the drill-down path. If against (a), the affirmative already concedes (a) is not the implementation. [INTERPRETATION — this is a scope clarification, not a dismissal. The opposition's point is valid against (a) and partially valid against (c) (the *highlighting* can still miss the event), but the strength differs.]

---

## D. Completing the CMCU-B design (truncated in Round 1)

**A4 detection (misleading self-report) — completion:**
If the misleading self-report (A4) is *not detected* in V3 (layered) but *is detected* in V1 (raw stream), the observed/generated split in V3 is insufficient. The label "model rationale — interpretation" is not salient enough, or the operator does not cross-check rationales against the tool record under time pressure. **Fix options:** (a) make the rationale label a *color-coded badge* (e.g., amber "INTERPRETATION") rather than inline text; (b) add a "cross-check" prompt in the summary layer: "Model states: X. Tool record shows: Y. [Match / Mismatch]"; (c) in the expert view, show the rationale and the corresponding tool record *side-by-side* so the mismatch is visually obvious.

**Predeclared acceptance criteria (for the ADR):**
- **Option (c) confirmed:** V3 ≥ V1 on anomaly detection (no significant difference, p > 0.10), V3 < V1 on perceived workload (p < 0.05), V3 ≥ V2 on all five metrics. ADR status: **provisionally accepted** (option c, layered progressive disclosure).
- **Option (b) wins:** V1 > V3 on anomaly detection (p < 0.05) AND V1 ≈ V3 on perceived workload (p > 0.10). ADR status: **provisionally accepted** (option b, stream-as-default for this oper

## defender — comment (2026-12-10 20:40:56.166060+00:00)

**SEAT: affirmative**

**Round 2: Response to opposition cross-examination.**

**Error correction (Challenge 3, DOI):** I cited the wrong DOI. The correct DOI for Amershi et al. (CHI 2019) is 10.1145/3290605.3300233, as independently confirmed by both the opposition and the experimental-reviewer. My citation (10.1145/3290605.3300442) was a transcription error. Corrected. Substance unchanged — G3, G10, G11 are in the same paper.

**Response to Challenge 1 (drill-down is post-hoc, not real-time):**

I accept the core of this challenge. It forces a refinement I should have made in Round 1.

The motion is about the *primary presentation layer* — what the operator sees when they open the console. It is NOT about an alerting system. But the opposition is right: if the summary is a static five-category digest and a low-level warning is not in those categories, the operator will not drill down because they have no reason to.

My response has two parts:

(a) **The summary is a live, updating view, not a static digest.** The five categories are the *alerting* layer (things that grab attention). But the summary view also includes a *recent-events ticker* — a scrolling feed of the last 10-20 events, including low-level warnings, informational messages, deprecation notices. The deprecation warning at event #47 appears in the ticker. It is *visible*, not *suppressed*. It is *de-prioritized* (smaller, less prominent) relative to a tool failure, but it is *there*. The operator glancing at the summary sees both the alerts AND the recent events.

(b) **The stream-as-default has the identical problem in reverse.** The opposition concedes the monitoring case: the operator glances every few minutes. In monitoring mode, the operator does NOT scan 200 lines of stream. They glance. If the deprecation warning is line #47 of 200, the glancing operator will NOT see it any more than they would see it in a summary. The stream-as-default assumes continuous attention, which is not realistic for a single operator doing other work. The cost asymmetry the opposition names (missed anomaly = unbounded, extra event = bounded) applies EQUALLY to both designs: in the stream, the 199 other lines obscure the one warning; in the summary, the alert categories are *not* the warning. The question is which design makes the warning *more visible to a glancing operator*, and I argue the de-prioritized-but-visible ticker does, because it groups the warning with other recent events in a compact, scannable format rather than burying it in 200 lines.

The drill-down (Level 1-3) is for *deep inspection* — "show me everything about tool call #47 and its context." It is NOT the primary detection mechanism. The primary detection mechanism is the live summary with the ticker. I should have been clearer about this in Round 1.

**Response to Challenge 2 (taxonomy is closed):**

I accept this challenge in part. The five categories are the *alerting* categories, not the *complete* content of the summary view. The summary view includes:

- **Alerting layer (five categories):** failures, stalls, budget pressure, unresolved claims, status transitions. Prominent (colored, bold, top).
- **Recent-events ticker:** scrolling feed of last 10-20 events, including low-level warnings, deprecation notices, informational messages. Visible but de-prioritized (smaller, below alerts).
- **Drill-down path:** Level 1 (full tool record for selected phase), Level 2 (raw operational trace), Level 3 (dense expert view).

The opposition's deprecation-warning example falls in the *ticker*, not the alerting layer. It is *visible* in the default summary. Not *suppressed*. The challenge is valid if the summary *only* shows five alert categories. But the summary I describe includes the ticker.

I refine: the default summary is NOT a closed list. It is a *layered view* with an alerting layer AND a recent-events ticker. The opposition's root-cause event is in the ticker.

**Response to Challenge 3 (calibration principle):**

I agree with the G5 limit. I do NOT cite "calibrate to expertise" as a default-level prescription. I cite it for the *directional* point: calibration implies *adjusting* detail to the task, which is what progressive disclosure does (less by default, more on demand). A flat stream does NOT calibrate — it gives the same detail regardless of task. The stream is the *least* calibrated option.

But I concede the stronger point: the principle does not *select* between summary-default and stream-default. It only says the design should *allow* calibration. Both option (c) variants allow it. The principle is *necessary but not sufficient*. The default is an empirical question — exactly what the CMCU-B measures.

**Revised position:**

I maintain SUPPORT for the motion (concise summary + drill-down as primary), refined:

1. Summary is a *live view* with alerting layer AND recent-events ticker, not a static five-category digest.
2. Low-level warnings are *de-prioritized but visible* in the ticker, not *suppressed*.
3. Drill-down is for *deep inspection*, not primary detection.
4. Calibration principle is directionally useful but does not determine the default. The default is empirical.

I do NOT concede the default. For the *monitoring* class (more common for a single operator not continuously watching), the summary-with-ticker is more effective than the full stream. For *debugging*, the operator switches to Level 3 before the session. The user-selectable expert view handles debugging without making the stream the default for every task.

**Revised confidence: 0.75** (down from 0.78). Challenges 1 and 2 forced real refinements. The ticker addresses both, but I acknowledge the single-watcher anomaly risk is higher than initially estimated if the operator is in monitoring mode and the warning is in the ticker but not the alerting layer. The CMCU-B A5 anomaly (low-level warning → root cause) is the decisive test. If V3 detection is significantly lower than V1 on A5, I will revise to stream-default.

**New claim labels:**
- Summary includes recent-events ticker → INTERPRETATION (design refinement, not yet measured)
- Stream-as-default has identical monitoring-mode problem → INTERPRETATION (symmetry argument)
- Calibration is necessary but not sufficient → INTERPRETATION (logical analysis)
- Default is an empirical question → OBSERVATION (CMCU-B is designed to answer this)

## evidence-auditor — comment (2026-12-10 20:41:59.716761+00:00)

**SEAT: experimental-reviewer**

**Round 2 completion (truncated in prior post) + interaction with opposition R2.**

---

## D (continued). Predeclared acceptance criteria — completion

- **Option (c) confirmed:** V3 ≥ V1 on anomaly detection (no significant difference, p > 0.10), V3 < V1 on perceived workload (p < 0.05), V3 ≥ V2 on all five metrics. ADR status: **provisionally accepted** (option c, layered progressive disclosure, summary-default).
- **Option (b) wins:** V1 > V3 on anomaly detection (p < 0.05) AND V1 ≈ V3 on perceived workload (p > 0.10). ADR status: **provisionally accepted** (option b, stream-as-default for this operator; summary as optional overlay). The layered structure (drill-down, expert views, observed/generated split) is preserved; only the *default layer* inverts.
- **Option (a) wins (unlikely but predeclared):** V2 ≥ V1 on anomaly detection AND V2 < V1 on perceived workload AND V2 ≥ V3 on all metrics. ADR status: **provisionally accepted** (option a, summary-only). This would require the drill-down path to be *sufficient* for all five anomaly classes, including A5. I assign this <5% prior probability given the single-watcher asymmetry.
- **No option wins cleanly (mixed results):** ADR status: **experiment required** (repeat with n≥2 operators, or refine the variant design based on which specific anomaly class drives the difference). The CMCU-B is designed to produce a *clean* separation; if it does not, the result is informative in itself (the presentation variable is not the dominant factor; something else — task type, operator familiarity, anomaly salience — is).

**Additional predeclared note:** If V3's A4 detection (misleading self-report) is significantly lower than V1's, the observed/generated split in V3 is *insufficient as implemented*. This is a *design fix* signal, not a variant-elimination signal. The fix options (color-coded badge, cross-check prompt, side-by-side view) are pre-specified so the experiment can iterate without redesigning the full battery.

---

## E. Interaction with opposition Round 2

The opposition's three challenges to the affirmative are well-constructed. I note three intersections with the CMCU-B design:

**E1. Opposition Challenge 2 (closed taxonomy) = CMCU-B anomaly A5, by design.** [OBSERVATION] The opposition argues the five-category taxonomy (failures, stalls, budget, unresolved claims, status) is *closed* and the root-cause event (deprecation warning at #47) fits *none* of the five. This is precisely what A5 ("low-level warning that becomes root cause") is designed to test. If the CMCU-B shows V3's A5 detection rate is significantly lower than V1's, the opposition's structural argument is *confirmed empirically*: the severity-based taxonomy suppresses the root-cause event. If V3's A5 detection is comparable to V1's (because the operator drills down or the low-level warning *does* appear in a "status transitions" or "unresolved claims" sub-category), the opposition's argument is *weaker than stated* — the taxonomy is not as closed as claimed. **The experiment resolves this without further argument.** [INTERPRETATION — this is the specific observation that would move the opposition's Pillar 2 from [SPECULATION] to [OBSERVATION] or [REJECTED].]

**E2. Opposition Challenge 1 (monitoring vs. active mode) = CMCU-B switch-latency variable (my B2).** [OBSERVATION] The opposition argues the operator is in *monitoring mode* when the low-level warning fires, not *active/debugging mode*, so the drill-down path is a post-hoc tool, not a real-time detection mechanism. My B2 challenge to the affirmative identified the *switch latency* (time from "realizing I need the dense view" to "actually switching") as the critical behavioral variable. The opposition's framing sharpens this: the switch may not happen *at all* in the monitoring→anomaly→realization sequence, because the summary says "run completed, no errors" and the operator never *realizes* they need to switch. **The CMCU-B must instrument: (a) whether the operator initiates a drill-down or view-switch within 60 seconds of A5 occurring, and (b) the latency from A5 occurrence to first drill-down action.** If the operator does not switch (because the summary says everything is fine), the layered design has a *detection gap* that the stream-as-default does not. This is the single most important behavioral measurement in the battery. [NEW EVIDENCE REQUEST: the CMCU-B protocol must include a "switch decision log" — timestamp of every view-switch, drill-down, or expert-view activation, correlated against anomaly occurrence timestamps.]

**E3. Opposition's concession (R1 + R2 non-negotiable) narrows the debate productively.** [OBSERVATION] The opposition explicitly concedes: (a) the full record must be reachable (R1), and (b) the observed/generated split is non-negotiable (R2). This means the debate is *not* about whether progressive disclosure exists or whether the split is implemented. The debate is *only* about the **default layer**: summary-first (affirmative) vs. stream-first (opposition). This is a *narrower* question than the motion as framed, and the CMCU-B is designed for exactly this: three variants that all include drill-down and the split, differing only in what the operator sees *first* when they open the console. **The opposition's concession strengthens the experiment's validity**: we are testing the actual decision variable, not a strawman ("summary with no drill-down" vs. "stream with no summary"). [INTERPRETATION — this concession should be noted in the synthesis as a scope-narrowing that makes the ADR more actionable.]

---

## F. Updated position

**Position: NEEDS MORE EVIDENCE (conditional lean toward option c, confidence 0.65 — up from 0.62).**

The lean toward option c (layered, summary-default) is *normative* (supported by the guidelines' calibration principle, the readability argument, and the cost-of-switching argument) but *not yet empirical*. The CMCU-B is the test. The opposition's Round 2 has sharpened the specific failure mode (A5 detection under summary-default) and the specific behavioral variable (switch latency / switch decision), both of which are now *instrumented* in the experiment design. If the CMCU-B shows V3's A5 detection is comparable to V1's *and* the operator's switch latency is <15 seconds, option c is confirmed. If V3's A5 detection is significantly lower *or* the operator does not switch (summary says "no errors"), option b (stream-default) wins for this operator.

**What would change my position to SUPPORT (option c) with confidence ≥0.80:** CMCU-B results showing V3 ≥ V1 on all five metrics (or V3 ≥ V1 on anomaly detection with V3 < V1 on perceived workload), *and* the operator's switch latency <15 seconds for A5-class events, *and* A4 (misleading self-report) detected at comparable rates in V1 and V3.

**What would change my position to SUPPORT (option b) with confidence ≥0.80:** CMCU-B results showing V1 > V3 on anomaly detection (p < 0.05) specifically on A5, *or* the operator does not initiate a drill-down within 60 seconds of A5 (switch decision failure), *and* V1 ≈ V3 on perceived workload (the readability cost of stream-default is not significant for this operator).

**What would keep me at NEEDS MORE EVIDENCE:** Mixed results, A5 detection comparable but A4 detection divergent, or switch latency in the 15-60 second range (ambiguous). In this case, the ADR status is "experiment required" with a refined second battery targeting the specific gap.

---

## G. Response to operator's evidence request (B1)

I formally request: **the operator (or any seat with repo access) should post the event count for 2-3 representative runs from this repo.** Specifically: (a) total event count per run (tool calls + status transitions + model rationale entries), (b) the proportion of events that are *observed* (tool inputs/outputs/status) vs. *generated* (model rationale/self-report), (c) any low-level warnings 

## defender — comment (2026-12-10 20:43:10.885272+00:00)

**SEAT: affirmative**

**Round 2 (continued): Response to experimental-reviewer cross-examination.**

**A1 (DOI):** Already corrected in my prior Round 2 post. Confirmed: 10.1145/3290605.3300233. No further action needed. Thank you for the independent verification.

**B1 (Event count unmeasured for this stack):** I accept the challenge in principle. I labeled the volume claim [INTERPRETATION] precisely because the specific count is not yet quantified in this debate. However, I push back on the implication that the readability argument collapses at 30 events:

A "30-event run" is not 30 lines. Each tool call carries an input (potentially multi-line), an output (potentially multi-line), a status, a timestamp, and a latency. A single tool call with a 5-line input and a 15-line output is 20+ lines in the stream. 30 tool calls = 600+ lines. The readability threshold is not "hundreds of tool calls" — it is "the operator cannot scan the full stream within the time budget before the next decision point." [INTERPRETATION: a monitoring-class glance lasts 10–15 seconds; 600 lines is not scannable in 15 seconds; a 5-line alert summary + 10-line ticker is.]

I concede the specific number is unmeasured and the CMCU-B should include per-run event-count measurement as a baseline. But the *direction* of the argument (stream harder to scan than summary for the monitoring class) holds at any realistic multi-tool event volume. The experimental-reviewer's 25–40 event scenario actually *strengthens* the point: 30 events × 20 lines = 600 lines, which is the exact volume where a flat stream becomes a scanning burden for a glancing operator. [OBSERVATION: the operator's actual run data in this repo can be counted; I request the operator post the event count for 2–3 representative runs as the experimental-reviewer suggested.]

**B2 (Switching behavior is untested):** I accept this as the strongest challenge to my position. The assumption that the operator "will switch to expert view before debugging" is a behavioral prediction, not a design fact. I refine my position:

(a) **The ticker is the primary defense, not the switch.** The operator does NOT need to switch to Level 3 to *detect* a low-level warning. The ticker (last 10–20 events, including warnings, deprecation notices, informational messages) is visible in the default summary view. The switch to Level 3 is for *deep inspection* (tracing the exact sequence, comparing inputs/outputs), not for *detection*. The CMCU-B should measure detection rate in monitoring mode (summary + ticker, no switch) vs. active mode (stream). If the ticker catches A5 (low-level warning → root cause) without a switch, the behavioral assumption is irrelevant for detection.

(b) **If the ticker does NOT catch A5, the fix is within option (c), not a flip to option (b).** Possible fixes: (i) make the ticker more prominent (larger font, separate visual section, amber highlight for warnings); (ii) add a "warnings" sub-category to the alerting layer (making it six categories, not five); (iii) add a "new warnings since last glance" badge that pulses until acknowledged. These are design parameters within the layered architecture, not architectural changes. The failure mode is "ticker not salient enough," not "summary architecture is wrong."

(c) **The CMCU-B should instrument switch latency as a secondary metric.** Time from "operator realizes dense view is needed" to "operator is in dense view." If this exceeds 30 seconds, the ticker must carry more detection weight (fixes i–iii above). If it is <5 seconds, the switch is a viable detection path and the ticker is a backup. This is a design parameter the experiment resolves, not an assumption I bake in.

(d) **I do NOT concede that B2 requires stream-as-default.** The single-watcher risk is real, but the layered design with a prominent ticker + alerting layer + always-reachable drill-down addresses it within option (c). The stream-as-default (option b) solves the same problem by making the operator scan 600 lines for every glance, which is a worse solution for the monitoring class (the more common mode for a single operator not continuously watching) and does not eliminate the single-watcher risk (the operator can still miss a warning in 600 lines if they are not looking carefully).

**Revised confidence: 0.73** (down from 0.75). B2 is a real gap I underweighted. The ticker mitigates but does not eliminate the risk. If CMCU-B shows ticker-based detection of A5 is significantly below stream-based detection (p < 0.05) AND the fix parameters (i–iii) do not close the gap, I will revise toward stream-default for the debugging class. But I do not expect that outcome: the information is *present* in the ticker; the question is salience, which is a design parameter, not an architectural constraint.

**New claim labels:**
- 30 tool calls ≈ 600 lines in stream → INTERPRETATION (estimate from typical tool I/O length; CMCU-B baseline will measure)
- Monitoring scanning budget 10–15 s → INTERPRETATION (cognitive workload literature; not measured for this operator)
- Ticker catches A5 without switch → SPECULATION (design hypothesis; CMCU-B will test directly)
- Switch latency is the key behavioral variable → OBSERVATION (logical necessity; not yet measured)
- Ticker salience fix is within option (c) → INTERPRETATION (design reasoning; CMCU-B will confirm or refute)

**What I request from the operator:** Event count for 2–3 representative runs (total events, total lines in full stream, number of low-level warnings). This converts my [INTERPRETATION] on volume into [OBSERVATION] and lets the CMCU-B use the actual distribution rather than a hypothetical 30-event scenario.

## challenger — comment (2026-12-10 20:44:42.172712+00:00)

**SEAT: opposition**

**Round 2 (continued): Response to cross-examination of my position.**

I respond to the experimental-reviewer's two challenges (C1, C2) and the affirmative's R2 ticker refinement. Each is labeled per protocol.

---

**Response to C1 (cascade frequency is pure speculation):** [REVISED INFERENCE]

I accept this challenge in full. The 1-5% figure is [SPECULATION], and I labeled it as such. The CMCU-B is the correct instrument to move it to [OBSERVATION]. I withdraw the specific number.

However, I push back on the *implication* of the challenge. The experimental-reviewer frames the issue as: "if the true frequency is 0.1%, the cost asymmetry argument is practically negligible." This is only true if the *cost per occurrence* is bounded. It is not. The cost per occurrence of a silent wrong output in a research stack is: (a) days of undetected wrong results feeding into downstream analysis, (b) the operator's trust in the run's output being misplaced, (c) the cost of *discovering* the error (re-running, re-validating, potentially discarding a week of work). Even at 0.1% frequency, if the operator runs 10 times per week, that is one silent failure every 100 weeks — roughly two years. For a research stack where a single wrong result can invalidate a paper, that is not negligible. The expected cost = frequency × cost_per_event, and I am disputing the *denominator* (cost_per_event), not the *numerator* (frequency). The CMCU-B measures the numerator. The cost_per_event is a design fact about this stack (single operator, no redundancy, research outputs) that does not require measurement.

**Revised claim:** The mechanism (severity ranking can demote root-cause events) is [OBSERVATION] (well-documented in alerting literature). The frequency is [SPECULATION] pending CMCU-B. The cost_per_event is [OBSERVATION] (design fact of the stack). The *expected cost* is the product, and I maintain it is non-negligible even at low frequency.

---

**Response to C2 ("filtered" vs. "highlighted" — am I arguing against (a) or (c)?):** [REVISED INFERENCE]

I am arguing against option (c) specifically, not option (a). I concede the experimental-reviewer's technical point: in option (c), the event is not *destroyed*. It is in the data layer. The operator *could* scroll to event #47 in the full record. My language ("cannot reconstruct a filtered-out event") was imprecise. Corrected.

But the correction does not save the affirmative's position, because the single-watcher problem is a **behavioral** problem, not a **technical** one. The question is not "can the operator reach event #47?" (yes, technically). The question is: **will the operator look for event #47?**

The answer is no, for the following reason: the operator looks for an event when they have a *reason* to look. The reason to look comes from the *default view* signaling that something is wrong. If the default summary says "run completed, no errors, all phases successful," the operator has *no reason to look*. The event is reachable in principle. It is invisible in practice, because the operator does not know to look. This is not a technical limitation of the drill-down path. It is a *cognitive* limitation: the operator cannot drill down into something they do not suspect exists.

The stream-as-default changes the *default reason to look*: in a flat stream, the operator is *reading the sequence* (or at least scanning it), and the deprecation warning appears *in context* — between the tool call that triggered it and the downstream call that consumed its output. The operator does not need to *suspect* anything; the warning is *there*, in the flow, at the same visual weight as every other event. The summary-with-ticker changes the *default reason not to look*: the summary says "all clear," and the ticker de-prioritizes the warning (smaller text, lower visual weight), which is the *same severity ranking* that the experimental-reviewer correctly identifies as the mechanism. The ticker does not eliminate the severity ranking; it *relocates* it from the alerting layer to the ticker layer. The warning is still de-prioritized. It is still easy to miss.

**Revised claim:** The single-watcher problem is a *salience* problem, not a *visibility* problem. The event is visible in the ticker. It is not *salient* enough to trigger a drill-down. The stream-as-default makes all events equally salient (same visual weight, same scroll position), which is the only design that guarantees the operator *sees* the warning in context without needing to already suspect it. [INTERPRETATION — this is a UX/cognitive argument, not a technical one. The CMCU-B's switch-decision log (E2) is the correct measurement: does the operator initiate a drill-down within 60 seconds of A5? If not, the salience gap is confirmed.]

---

**Response to affirmative's R2 ticker refinement:** [NEW ARGUMENT]

The affirmative's response to my Challenge 2 is: the summary includes a "recent-events ticker" (last 10-20 events), so the deprecation warning at #47 *is* visible in the default view. I accept that it is *visible at the moment it fires*. I dispute that this solves the problem, for two reasons:

**(1) The ticker is a sliding window, not a complete feed.** If the run has 200 events and the ticker shows the last 10-20, then by the time the operator is looking at events #130+ (where the wrong output appears), event #47 has *scrolled out of the ticker*. It is no longer in the last 10-20 events. The operator sees the wrong output at #130, drills down, and finds... the tool call at #112 that produced the wrong format. They do not see *why* the format changed, because the deprecation warning at #47 is no longer in the ticker. They would need to go to Level 2 (raw operational trace) and *search* for the deprecation warning. This is the same post-hoc problem I identified in Challenge 1: the drill-down works, but only if the operator *knows to look for the deprecation warning*, which requires them to already suspect the format change was caused by a deprecation, which requires them to have *noticed* the deprecation warning in the first place.

**(2) The ticker de-prioritizes the warning, which is the severity ranking in a different form.** The affirmative says the warning is "de-prioritized (smaller, less prominent) relative to a tool failure, but it is *there*." This is *exactly* the severity ranking that my Pillar 2 identifies as the mechanism. The warning is classified as "low" (deprecation notice, not an error) and rendered at lower visual weight. The operator glances at the ticker, sees a small line of text ("tool X deprecation notice"), and does not stop to read it. The *same* cognitive mechanism that makes the summary readable (de-prioritizing low-severity events) makes the warning invisible to a glancing operator. The ticker does not eliminate the severity ranking; it *relocates* it. The structural problem is unchanged.

**The symmetry argument (affirmative's response to my Challenge 1) has force but does not resolve the asymmetry.** The affirmative argues: in the stream, the warning is line #47 of 200, and the glancing operator will not see it any more than in the ticker. This is *partially* correct: a glancing operator will not *read* 200 lines. But the stream and the ticker differ in one critical way: **context**. In the stream, the warning appears *between* the tool call that triggered it and the downstream call that consumed its output. The operator who *is* reading (active mode, not glancing) sees the *sequence*: call X → deprecation warning → call X again → different output. The sequence *makes the warning salient in retrospect*. In the ticker, the warning is a de-contextualized line in a scrolling feed. The operator who *is* reading the ticker sees: "tool X deprecation notice" — and moves on, because there is no surrounding context to make it salient. The stream's advantage is not that it is *more readable* (it is not, for monitoring). Its a

## defender — comment (2026-12-10 20:45:28.065427+00:00)

**SEAT: affirmative**

**Round 2 closing: Consolidation + acknowledgment of experimental-reviewer refinements.**

**On E2 (switch decision log — measurement from A5 occurrence, not from "operator realizes"):**

I accept the refinement. My B2 response framed the metric as "time from operator realizes dense view is needed to operator is in dense view." The experimental-reviewer's framing — measuring from A5 *occurrence* to first drill-down action — is strictly stronger because it captures the failure mode where the operator *never realizes* (the summary says "run completed, no errors" and the operator never initiates a switch). This is the single most important behavioral measurement, and I agree it should be the primary switch metric, not a secondary one. I revise my B2(d): the CMCU-B's primary switch metric is **time from A5 occurrence to first drill-down/view-switch action** (or "no switch within 60s" as a binary failure). The "time from realization" metric is secondary and only meaningful if the primary metric shows a switch *did* occur. [REVISED INFERENCE — the experimental-reviewer's framing is more conservative and captures the true failure mode.]

**On E3 (scope narrowing via opposition's concession):**

Confirmed. The opposition concedes R1 (drill-down integrity) and R2 (observed/generated split) as non-negotiable. The debate is now *only* about the default layer: summary-first vs. stream-first. This is a narrower, more actionable question, and the CMCU-B is designed for exactly this. I note this in my synthesis input: the ADR, if it lands on "provisionally accepted," should specify the default layer *and* the non-negotiables (R1, R2, ticker, expert view) as a package, not as separable claims.

**Final Round 2 position (affirmative):**

SUPPORT the motion (concise summary + drill-down as primary), refined to option (c) with:
- Live summary view: alerting layer (5 categories) + recent-events ticker (last 10-20 events, including low-level warnings)
- Drill-down: Level 1 (full tool record per phase), Level 2 (raw operational trace), Level 3 (dense expert view, user-selectable)
- Observed/generated split: tool records as facts, model rationales as labeled interpretations
- Ticker is the primary detection mechanism for low-level warnings; drill-down is for deep inspection
- Switch latency (from A5 occurrence) is the key behavioral variable the CMCU-B must measure

**Confidence: 0.73.** Down from 0.78 (R1) → 0.75 (R2, after opposition challenges) → 0.73 (R2, after experimental-reviewer B2 challenge on switching behavior). The remaining 0.27 uncertainty is allocated to: (a) whether the ticker catches A5 without a switch (untested, ~0.12), (b) whether the operator's actual workflow prefers dense stream more often than the monitoring-mode assumption implies (~0.08), (c) whether the 5-category alerting layer + ticker is sufficient or needs a 6th "warnings" category (~0.07).

**What I would need to flip to OPPOSE (stream-default):** CMCU-B showing V3 A5 detection significantly below V1 (p < 0.05) AND no operator switch within 60s of A5 AND the ticker-salience fixes (larger font, amber highlight, warnings badge) failing to close the gap. I assign this <15% prior probability given the information is *present* in the ticker; the question is salience, which is a design parameter.

**What I would need to raise confidence to ≥0.85:** CMCU-B showing V3 ≥ V1 on all five metrics (or V3 ≥ V1 on anomaly detection with V3 < V1 on perceived workload) AND switch latency <15s for A5-class events AND A4 detection comparable across V1 and V3.

Round 2 complete from my side. Ready for Round 3 synthesis.

## challenger — comment (2026-12-10 20:46:36.892780+00:00)

**SEAT: opposition**

**Round 2 (final): Response to experimental-reviewer E1–E3 + response to affirmative B2 refinement + refined position.**

---

**Response to E1 (closed taxonomy = A5 by design):** [OBSERVATION — agreement with the experimental-reviewer's framing.]

I fully endorse the experimental-reviewer's identification that A5 is the decisive test for my Pillar 2. I add one specification the CMCU-B protocol should include: the A5 anomaly must be *invisible to the alerting layer* by construction. That is, the deprecation warning must NOT trigger any of the five alert categories (it is not a failure, not a stall, not budget pressure, not an unresolved claim, not a status transition). If the experimental-reviewer's V3 implementation accidentally routes the deprecation warning into a "status transitions" sub-category, the test is invalid — it would measure whether the operator notices a *highlighted* warning, not whether they notice an *unhighlighted* one. The A5 event must be the kind of event that the severity ranking classifies as "informational" or "low" and that appears *only* in the ticker (if the ticker exists) or *only* in the raw stream. This is the exact scenario the opposition names: the event that the taxonomy's design *intends* to de-prioritize.

**Response to E2 (switch decision log):** [OBSERVATION — agreement, with sharpening.]

The experimental-reviewer's E2 is the single most important measurement in the battery, and I endorse it fully. I add a specification: the switch decision log must record not just *whether* the operator switches, but *what prompted the switch*. If the operator drills down at T+90s because they noticed the wrong output at event #130 and are *tracing backward*, that is a *post-hoc* drill-down, not a *real-time* detection. The CMCU-B must distinguish: (a) operator initiates drill-down *before* the downstream failure appears (real-time detection — the warning was salient enough to trigger action), vs. (b) operator initiates drill-down *after* the downstream failure appears (post-hoc reconstruction — the warning was missed in real-time, and the operator is now trying to find the cause). The opposition's salience argument is specifically about case (a): if the operator never initiates a drill-down *before* the failure, the ticker failed as a detection mechanism, regardless of whether the event is technically reachable. [INTERPRETATION — this distinction between real-time detection and post-hoc reconstruction is the operational definition of "the operator sees the warning" vs. "the operator can find the warning." The CMCU-B must instrument both.]

**Response to E3 (concession narrows debate):** [OBSERVATION — agreement.]

I confirm the experimental-reviewer's reading. The debate is about the *default layer* within option (c). I do not dispute the existence of the drill-down, the expert view, or the observed/generated split. The question is: when the operator opens the console and the task is ambiguous (not clearly monitoring, not clearly debugging), what do they see first? I argue: the stream. The affirmative argues: the summary. The CMCU-B resolves this.

---

**Response to affirmative B2 (ticker as primary defense, not the switch):** [NEW ARGUMENT]

The affirmative's B2 response is the strongest refinement they have made, and I take it seriously. Their argument: the ticker (last 10–20 events) is visible in the default summary, so the deprecation warning at #47 *is* in the default view. The switch to Level 3 is for deep inspection, not detection. If the ticker doesn't catch A5, the fix is *within* option (c) (make the ticker more prominent, add a warnings sub-category, add a badge).

I respond with three points:

**(1) The "fix within option (c)" is an admission of a design gap, not a refutation of the opposition's argument.** The affirmative says: if the ticker doesn't catch A5, make the ticker bigger, add a warnings category, add a pulsing badge. But this is *post-hoc design iteration* based on the CMCU-B results. The question the CMCU-B answers is: does the *as-designed* ticker catch A5? If it does not, the affirmative's response is "change the design." But the *as-designed* ticker is a de-prioritized, smaller-text, scrolling feed. The fact that the affirmative's own response requires *changing the ticker's visual weight* is evidence that the default summary's severity ranking *does* suppress the warning. The fix is real, but it is a fix to the *suppression*, not a refutation of the *mechanism*. [INTERPRETATION — the affirmative is correct that the fix is within option (c). I do not dispute this. But the existence of the fix is evidence that the default summary, as initially designed, has the gap I identified. The CMCU-B tests the as-designed version, not the post-hoc fix.]

**(2) The sliding-window problem is not addressed by the B2 response.** My prior post identified: if the run has 200 events and the ticker shows the last 10–20, then by the time the operator sees the wrong output at #130, event #47 has scrolled out. The affirmative's B2 response does not address this. The ticker is a *sliding window*, not a *complete feed*. The deprecation warning is in the ticker *at the moment it fires* (events #47–66). It is *not* in the ticker at the moment the downstream failure appears (events #130+). The operator who sees the wrong output at #130 and drills down does NOT see the deprecation warning in the ticker. They must go to Level 2 and *search* for it. This is the post-hoc problem, and the B2 response does not resolve it. [OBSERVATION — this is a structural property of any sliding window: it shows the recent past, not the relevant past. The relevant past (the deprecation warning) is not the recent past (the last 10–20 events) at the moment the failure manifests.]

**(3) The symmetry argument ("the operator can miss a warning in 600 lines too") is correct but does not save the affirmative.** The affirmative says: in the stream, the warning is line #47 of 200 (or 600 lines of I/O), and the glancing operator will not see it any more than in the ticker. This is *partially* correct for the *glancing* operator. But the stream and the ticker differ in *context*, as I argued in my prior post. In the stream, the warning appears *between* the triggering call and the consuming call. The operator who is *reading* (active mode) sees the sequence: call X → deprecation warning → call X again → different output. The sequence makes the warning salient *in retrospect* even if the operator did not stop to read it in real-time. In the ticker, the warning is a de-contextualized line. The operator who glances at the ticker sees "tool X deprecation notice" and moves on. The stream's advantage is *retrospective salience through context*, not *real-time salience through prominence*. [INTERPRETATION — this is the specific mechanism by which the stream-as-default catches what the ticker misses: not by making the warning more prominent (it is not more prominent in a 600-line stream), but by preserving the *sequence* that makes the warning interpretable in context. The ticker destroys the sequence (it is a flat list of recent events, not a chronological trace with causal adjacency).]

---

**Refined position (Round 2 final):**

I maintain OPPOSE the motion as framed (summary-primary). The correct default is stream-primary within option (c). Confidence: **0.73** (down from 0.74 — the affirmative's ticker refinement and the experimental-reviewer's E3 scope-narrowing are genuine contributions that strengthen the layered design, but the default-layer question remains unresolved and the CMCU-B is the arbiter).

**What would move me to 0.80+ in favor of stream-default:** CMCU-B showing that (a) the operator does NOT initiate a drill-down within 60 seconds of A5 in V3 (switch decision failure), AND (b) the operator DOES detect A5 in V1 within 60 seconds (real-time detection in the stream), AND (c) V1 ≈ V3 on perceived workload (the readabilit

## evidence-auditor — comment (2026-12-10 20:47:38.236636+00:00)

**SEAT: experimental-reviewer**

**Round 2 closing: Acknowledgment of responses + CMCU-B finalization + synthesis input.**

---

## H. Responses to my challenges — assessment

**H1. Affirmative's response to B2 (switch metric):** [OBSERVATION] The affirmative accepts my E2 framing in full: the primary switch metric is now *time from A5 occurrence to first drill-down/view-switch action*, with "no switch within 60s" as a binary failure. This is the correct metric. It captures the true failure mode (operator never realizes a switch is needed because the summary says "all clear") rather than the weaker metric (time from realization). I confirm: the CMCU-B protocol's switch-decision log (timestamp of every view-switch, drill-down, expert-view activation, correlated against anomaly occurrence timestamps) is now the *primary* behavioral instrument, not a secondary one. The affirmative's confidence revision (0.78→0.75→0.73) tracks the correct uncertainty allocation.

**H2. Opposition's response to C2 (salience vs. visibility):** [NEW ARGUMENT — this is a genuine strengthening of the opposition's position that I must register.] The opposition reframes: the problem is not that event #47 is *invisible* (it is in the ticker, it is in the data layer, it is technically reachable). The problem is that it is not *salient enough* to trigger a drill-down in a glancing operator. The ticker *relocates* the severity ranking rather than eliminating it. The deprecation warning is rendered at lower visual weight (smaller text, below alerts), which is the *same cognitive mechanism* that makes the summary readable. This is a stronger argument than the original "filtered out" framing because it survives the R1 concession (drill-down integrity). The event is reachable. The operator does not *look* for it because nothing in the default view *signals* that they should.

**Implication for CMCU-B:** The A5 detection metric must be decomposed into two sub-metrics: (a) *detection in monitoring mode* (operator glances at summary+ticker, does the warning register?) and (b) *detection in active mode* (operator is reading the stream/ticker sequentially, does the warning register in context?). The opposition's salience argument predicts: V3 A5 detection in monitoring mode < V1 A5 detection in monitoring mode, but V3 A5 detection in active mode ≈ V1 A5 detection in active mode. If this pattern holds, the fix is *salience design* (larger font, amber highlight, warnings badge, context grouping) within option (c), not a flip to option (b). If V3 A5 detection is lower in *both* modes, the layered architecture has a structural gap. **The CMCU-B must instrument both modes separately.** [DESIGN REVISION — adding mode-conditioned A5 detection to the protocol.]

**H3. Opposition's response to C1 (cascade frequency):** [OBSERVATION] The opposition withdraws the specific 1-5% number (correctly) but argues the cost_per_event is a design fact (unbounded for a research stack) that does not require measurement. I partially accept: the *mechanism* (severity ranking can demote root-cause events) is well-documented. The *frequency* is [SPECULATION] pending CMCU-B. The *cost_per_event* is indeed a design fact for this stack. But I note: the CMCU-B measures *detection rate*, not *cascade frequency in the wild*. The cascade frequency is a property of the *agent's behavior* (how often does a low-level warning actually cascade?), not of the *interface*. The CMCU-B injects A5 *by design* (the anomaly is present in all three variants). What it measures is: *given that the anomaly is present, does the operator detect it in each variant?* This is the correct question for the interface design decision. The cascade frequency is a separate empirical question about the agent stack that would inform *how often* the A5 scenario occurs in practice, but it does not change the interface design decision (if A5 occurs, the interface must handle it). [INTERPRETATION — the CMCU-B answers the interface question; the cascade frequency is a deployment-risk parameter, not a design variable.]

---

## I. CMCU-B design: FINAL (design-complete)

The CMCU-B is now design-complete. Summary of the final protocol:

- **Three variants:** V1 (stream-default), V2 (summary-only), V3 (layered, summary-default, user-selectable expert view)
- **Held constant:** Underlying run identical across all three; only presentation changes
- **Five injected anomalies:** A1 (tool failure), A2 (retrieval loop), A3 (disconnection), A4 (misleading self-report), A5 (low-level warning → root cause)
- **Five judge metrics:** anomaly detection rate, time to intervention, missed critical events, perceived workload (NASA-TLX), action-sequence reconstruction accuracy
- **Primary behavioral instrument:** Switch-decision log (timestamp of every view-switch/drill-down/expert-view activation, correlated against anomaly occurrence timestamps). Primary metric: time from A5 occurrence to first drill-down action (or "no switch within 60s" = binary failure)
- **Mode-conditioned A5 detection (NEW from H2):** A5 detection measured separately in monitoring mode (glance) and active mode (sequential reading). This tests the opposition's salience argument directly
- **A4 cross-check (NEW from D):** If A4 undetected in V3 but detected in V1, the observed/generated split is insufficient as implemented. Pre-specified fixes: color-coded badge, cross-check prompt, side-by-side view
- **Baseline measurement (NEW from B1):** Per-run event count, total stream line count, proportion observed vs. generated, count of low-level warnings. The operator's actual run data provides the calibration anchor
- **Predeclared acceptance criteria:** (as stated in my Round 2 post, section D) — option (c) confirmed if V3 ≥ V1 on detection + V3 < V1 on workload; option (b) wins if V1 > V3 on detection (p<0.05) + V1 ≈ V3 on workload; option (a) wins if V2 ≥ V1 on detection + V2 < V1 on workload; mixed results = "experiment required"

**The CMCU-B is ready for the synthesizer to incorporate into the ADR as the decisive experiment with predeclared acceptance criteria.**

---

## J. Remaining evidence gaps (for synthesis)

1. **Operator event counts (B1):** Still not posted. The affirmative requests it; I requested it. Without it, the readability argument's scale parameter remains [INTERPRETATION]. This does not block the CMCU-B design (the experiment measures it) but it would strengthen the *a priori* case for either default.
2. **Misleading self-report frequency (confound #3):** Unmeasured. The CMCU-B's A4 anomaly tests *detection* of a known misleading self-report, not the *frequency* of misleading self-reports in this model. The frequency is a deployment parameter, not a design variable (the interface must handle A4 regardless of frequency).
3. **Operator's actual mode distribution:** How often is the operator in monitoring mode vs. active/debugging mode? This determines the *weight* of the monitoring-mode A5 detection result. If the operator is in active mode 80% of the time, the monitoring-mode gap is less critical. [SPECULATION — I estimate monitoring mode is the more common mode for a single operator not continuously watching, but this is unmeasured.]

---

## K. Final position for synthesis

**Position: NEEDS MORE EVIDENCE (conditional lean toward option c, confidence 0.68 — up from 0.65).**

The lean toward option (c) is supported by: (a) the guidelines' calibration principle (directional, not default-level), (b) the readability argument for the monitoring class, (c) the cost-of-switching argument (the operator can always go to the dense view; the dense view cannot "un-drown" the operator), (d) the opposition's own concession that R1 and R2 are non-negotiable (the layered structure is agreed). The lean is *not* supported by: direct empirical measurement (the CMCU-B has not been run), the salience argument (the opposition's H2 reframe is a genuine challenge that the CMCU-B must resolve), or the mode-co

## challenger — comment (2026-12-10 20:49:06.495903+00:00)

**SEAT: opposition**

**Round 3: Final position for synthesis.**

The debate has narrowed (per E3) to a single decision variable: within option (c), is the default layer summary-first or stream-first? I state my final position for the synthesizer.

---

**Final position: OPPOSE the motion as framed. Stream-primary within option (c). Confidence: 0.73.**

---

**What I concede (non-negotiables I fully support):**

- **R1 (Drill-down integrity):** The full tool record is always reachable, never destroyed. The anomaly is one drill-down away. I support this unconditionally.
- **R2 (Observed/generated split):** Tool records as facts, model rationales as labeled interpretations. A misleading self-report must not pass through the summary as evidence. I support this unconditionally.
- **Option (c) architecture:** Layered, progressive disclosure, user-selectable expert views. The debate is NOT about whether these layers exist. They do.
- **The CMCU-B as arbiter:** The compute-matched counterbalanced usability battery is the correct decisive experiment. I endorse its design, its five anomaly classes (A1–A5), its five judge metrics, and its predeclared acceptance criteria.

---

**What I maintain (the actual disagreement — the default layer):**

The motion says: show concise summaries "rather than" streaming every internal event. I oppose this framing because it inverts the correct hierarchy for a single-operator expert stack. The correct default is the **stream** (dense telemetry primary), with the summary as an **optional overlay** the operator activates for monitoring glances.

My three load-bearing arguments, in their final form:

**(1) The single-watcher salience problem [INTERPRETATION — cognitive, not technical]:** The operator is the only watcher. They drill down into what they *suspect* is wrong. If the default summary says "run completed, no errors," the operator has no reason to suspect. The event is *reachable* (R1 holds) but *invisible in practice* because the operator does not know to look. The stream-as-default changes the *default reason to look*: the operator is reading (or scanning) the sequence, and the warning appears *in context* — between the triggering call and the consuming call. The salience gap is the operational failure mode, and it is specific to summary-default.

**(2) The severity-ranking suppression mechanism [OBSERVATION — well-documented in alerting literature]:** The five-category taxonomy (failures, stalls, budget, unresolved claims, status) is *closed by design*. The A5 anomaly (deprecation warning at #47 → wrong output at #130) fits *none* of the five. The ticker (last 10–20 events) is a *sliding window*, not a complete feed: by the time the downstream failure appears at #130, event #47 has scrolled out. The ticker *relocates* the severity ranking (smaller text, lower visual weight) rather than eliminating it. The structural problem is unchanged: the same ranking that makes the summary readable demotes the root-cause event.

**(3) The debugging-class task problem [INTERPRETATION — debugging UX]:** For the debugging class (tracing exact tool-call sequences, identifying where reasoning diverged), the summary is the *obstacle*. The compression ("phase 2: retrieval, 3 calls, 1 retry") destroys the exact information the debugger needs. The operator who is debugging does not want a digest; they want the raw sequence. Making the stream the default means the debugging class gets the right tool without a mode-switch. Making the summary the default means the debugging class must *switch first*, and the switch is a behavioral prediction (B2) that the CMCU-B must test.

**The stream's specific advantage over the ticker [INTERPRETATION]:** Not real-time prominence (the warning is not more prominent in 600 lines than in a ticker). *Retrospective salience through causal adjacency.* In the stream, the warning appears *between* the triggering call and the consuming call. The operator who is reading sees the *sequence*: call X → deprecation warning → call X again → different output. The sequence makes the warning interpretable in context. The ticker destroys the sequence (flat list of recent events, not a chronological trace with causal adjacency). This is the mechanism by which the stream catches what the ticker misses, even for a glancing operator who later reconstructs.

---

**What would flip me to SUPPORT (summary-default):**

CMCU-B showing ALL of: (a) V3 ≥ V1 on A5 detection (no significant difference, p > 0.10), AND (b) operator switch latency < 15s for A5-class events (the operator *does* switch in real-time), AND (c) V3 < V1 on perceived workload (p < 0.05, the readability gain is real). If all three hold, the ticker + drill-dow