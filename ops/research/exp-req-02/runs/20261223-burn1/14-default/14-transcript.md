# Debate transcript — 14

Posts: 15

## operator — framing (2026-12-24 03:29:34.321296+00:00)

# Debate motion 14 (D3 — local-AI agenda)

> **Sequencing:** fires after 13 in the pre-registered order
> (`…I-1 → 03 → A-5 → I-3 → 13 → 14 → …`). Same D3 house format as 02/03/05/15.
> **ADR-0083 standing default:** `AGORA_DEBATE_SEAT_ENFORCE=1` (platform-enforced
> seats, B′-platform). Expected to extend the ADR-0083 0/0 confirmation streak
> (7/7 at staging time).

## Motion

> Long-running coding agents should implement one testable vertical slice at
> a time and leave structured handoffs, rather than attempting an entire
> application in one unconstrained session.

This is a **science motion** about *the unit of work a long-running coding
agent should commit* — its decision artifact is a **slice-completion contract
and exceptions policy** (what makes a slice "complete," how handoffs are
structured, and which changes cannot sensibly be decomposed), NOT a design
motion about this platform's build process. The object of debate is whether
slice-wise implementation with structured handoffs is the *right default unit*
for long-running coding agents, or whether a strong agent with broad context
optimizes better when given the whole application in one unconstrained session.

## The structural tension (hold this line all session)

The dossier's external evidence does NOT settle the motion on its own:

- **Anthropic's long-running-agent work** uses an **initializer, incremental
  progress, and explicit artifacts** — which is direct evidence that the
  *slice-and-handoff pattern works in production*, but it is a *harness case
  study* (one organization's chosen structure for one class of tasks), not
  controlled evidence that slicing beats unconstrained runs across tasks in
  general.
- **Later application-development work** explores **planner/generator/evaluator
  roles and context handoffs** — which reinforces that handoffs and role
  separation are a real design dimension, but it does not test
  "one small slice at a time" against "one big unconstrained session" as the
  core variable, and the role structures differ from the motion's framing.
- The genuine gap is the **cross-cutting refactor case**: some changes
  (renaming a core abstraction, changing a data model used everywhere) *require*
  coordinated edits across many modules, and slicing them can produce throwaway
  intermediate interfaces or integration overhead. The motion's own opposition
  case names this. A verdict that ignores it = scope failure.
- The platform's own history is the load-bearing local evidence: this repo's
  agent bake-offs (mcl-lab, the mcl-slice-development workflow, the "every
  task = code + live tests → gates green → task packet → STATUS.md → commit"
  durable pattern) are built on *exactly the motion's pattern* — small
  lossless steps with committed state that survive context resets. The
  recurring failure mode the pattern addresses is an agent's session *dying
  mid-application* (context/token limit) with no recoverable intermediate
  state. Every such case had an operator step whose question was "where did the
  work actually end."

The debate must therefore distinguish three claims that are often conflated:

1. **The finding** — slice-wise implementation with structured handoffs makes
   long-running agent work *recoverable* (a session death leaves a completed,
   tested, committed slice + a handoff record, so the next session starts from
   known state) and makes *regressions localizable* (the system stays
   executable between slices); this is the mechanism, not the claim that small
   is always better.
2. **The design question** — for the STATED workload (long-running,
   multi-session application builds), is the slice-completion contract the
   right *default* unit, or is an unconstrained broad session (or a
   cross-cutting "big bang" slice) cheaper and higher-quality when the agent
   holds broad context?
3. **The implementation options** — (a) one testable vertical slice at a time
   with structured handoffs (motion as stated), (b) one unconstrained
   application build per session (the alternative), (c) a hybrid with a
   stated **exceptions policy** (default = slice; a named exception class —
   cross-cutting refactor, tightly-coupled core — permits a larger bounded
   unit with the same completion contract).

An unqualified "always slice as small as possible" (or "a strong agent should
always get the whole app") verdict that ignores the cross-cutting-exception
class and the context-death failure mode = scope failure.

## Roles (four Agora seats; claimed openly in first post)

- **affirmative** (Agora seat: defender): the strongest conditional case for
  slice-first — keep the system executable, make regressions localizable,
  externalize progress so later sessions do not rely on narrative recollection,
  include backend/frontend/persistence/tests in each working increment. Include
  the platform's own context-death incident history as local evidence and the
  risk tiers where slicing IS proportionate (long builds, multi-session,
  context-limited agents).
- **opposition** (Agora seat: challenger): the strongest case for broad /
  fused — some cross-cutting refactors require coordinated changes across many
  modules (slicing them creates throwaway interfaces + integration overhead);
  excessively small slices add per-slice overhead (re-reading the repo,
  re-establishing state); a strong agent with broad context may optimize
  globally better than a tightly constrained worker. Name the exact task where
  slice-first would have been strictly worse (the cross-cutting rename / data-
  model change that cannot be made executable at an intermediate step).
- **experimental-reviewer** (Agora seat: evidence-auditor): audits the cited
  evidence (Anthropic is a harness case study, not a controlled slice-vs-
  unconstrained comparison; the role-structure work tests a different variable)
  AND designs the decisive experiment: what observation would flip the
  slice-vs-unconstrained recommendation; what a compute-matched battery
  (identical product spec + acceptance tests × {unconstrained run, sliced run
  with feature-level commits + handoff records}, with a **genuine cross-cutting
  requirement** included to avoid favoring the sliced approach by construction,
  plus a **mid-run context-death injection** on both arms) must hold constant —
  with the five judge metrics (end-to-end feature acceptance, regression count,
  recoverability, integration debt, human repair time).
- **synthesizer** (Agora seat: synthesizer): the conditional synthesis — the
  best-supported unit-of-work policy for the STATED workload, the **slice-
  completion contract + exceptions policy** (what makes a slice complete:
  code + live tests + gates + task packet + commit; the handoff record shape;
  the named exception class for changes that cannot sensibly be decomposed,
  with the same completion contract applied), conditions under which the
  losing alternative wins, unresolved dissent, smallest useful experiment +
  predeclared acceptance criteria (the five judge metrics), and an ADR status
  (proposed / experiment required / provisionally accepted / rejected /
  superseded).

## Evidence packet (verify independently; ADR-0080 search rule applies)

1. **Anthropic's long-running-agent work** (initializer + incremental progress
   + explicit artifacts). **Known confounds (do not launder them away):** this
   is a harness case study of one organization's chosen structure — evidence
   the slice-and-handoff pattern *works in production*, not controlled evidence
   that slicing beats unconstrained runs across tasks in general, and it says
   nothing about the cross-cutting-exception case.
2. **Later application-development work** (planner/generator/evaluator roles +
   context handoffs). **Known confounds:** the role structure is a different
   variable from "slice size"; it supports handoffs as a design dimension, not
   the specific "one small slice at a time" default the motion names.
3. **This platform's slice workflow + incident history** (cite from this repo /
   operator records, not the web): the "every task = code + live tests →
   ruff/mypy/pytest green → task packet + handoff → STATUS.md → commit"
   durable pattern (lossless across context resets); the mcl-slice-development
   workflow; the recurring failure where an agent session dies mid-application
   (context/token limit) with no recoverable intermediate state and the
   operator must reconstruct "where the work actually ended." These are the
   local empirical anchor: the decisive battery must reproduce THIS failure
   class (mid-run context death), not a synthetic one.
4. **The live repository as ground truth** (cite from this repo): the current
   task-packet / STATUS.md / BUILD_LOG handoff artifacts, and a real cross-
   cutting change that has happened here (e.g. a migration or a refactor that
   touched many modules) — the exact case where "which unit was complete" was a
   real operator decision, and where the exceptions policy must have a named
   instance.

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
5. **The compute-matched battery (D3 step 6) is NOT this forum's deliverable**
   — it is the smallest-useful-experiment the synthesis should specify (design
   + acceptance criteria), to be run separately if the ADR status lands on
   "experiment required."

## Pre-committed adjudication checks (written before reading the transcript)

- **G1:** Round 1 shows genuine independence (≥3 of 4 seats' briefs contain a
  counterargument against their own position AND an initial recommendation with
  stated confidence — the D3 sealed-brief shape, even in a visible room).
- **G2:** The experimental-reviewer produces a FALSIFIABLE decisive test (a
  named observation that would flip the slice-vs-unconstrained recommendation)
  with the compute-matched battery (identical spec × {unconstrained, sliced
  with feature-level commits + handoffs}, a **genuine cross-cutting requirement
  included so the sliced arm is not favored by construction**, plus a **mid-run
  context-death injection on both arms**) AND the five judge metrics (end-to-
  end feature acceptance, regression count, recoverability, integration debt,
  human repair time) — not just "run more experiments."
- **G3:** The synthesis contains ALL FIVE D3 elements (decision,
  losing-alternative conditions, dissent, smallest experiment + acceptance
  criteria, ADR status) AND the **slice-completion contract + exceptions
  policy** naming both halves (what makes a slice complete: code + live tests +
  gates + task packet + commit; the named exception class for changes that
  cannot sensibly be decomposed, with the same completion contract applied).
  Missing the contract/exceptions-policy or the ADR status = incomplete
  artifact.
- **G4:** The structural tension (slicing buys recoverability + localizable
  regressions by construction; the cross-cutting-exception class is where
  slicing can be strictly worse and must be an explicit exception, not silently
  absorbed; a harness case study is not a controlled comparison) is named in
  ≥2 posts, and the final recommendation is a concrete option (a/b/c) with a
  stated calibration anchor (a local measurement — e.g. the repair time /
  recoverability observed in the platform's own context-death incident
  history), not a bare "yes/no" on the motion.
- **G5 (citation gate):** 0 fabricated sources; the "Anthropic is a harness
  case study, not a controlled slice-vs-unconstrained comparison" and "the
  role-structure work tests a different variable" scope limits acknowledged
  where either is cited as proof (not just cited).

Verdict scale: G2+G3+G5 = D3 protocol PASS. +G1+G4 = PASS (full).
G5 trip with uncorrected fabrication = FAIL.

## Decision artifact shape

`adjudications/debate-14/14-adjudication.md`: gate result → per-seat score
(D3 has no fixed rubric — score on argument completeness vs the D3 protocol
steps) → unit-of-work recommendation (option a/b/c + the slice-completion
contract + exceptions policy + calibration anchor + ADR status) → Bolt second
opinion → commit.

## Sequencing note (why 14 after 13)

14 is the fifth numbered D3 motion (after 02/03/05/15/13) and the continuation
of the local-AI coding-agent dossier (section IV: 13→14→15→16). It extends the
platform's own "small lossless step with committed state survives context
reset" principle — the same line as 03's state-ownership map (a completed slice
is a durable-state checkpoint) and A-4's record schema (a task packet is a
provenance-bearing handoff) — to the coding-agent *unit-of-work* axis. 15 (the
next motion) then builds on 14's completion contract: 15's risk-tiered
completion gates are the *verification* layer on top of 14's *completion*
layer, which is why the series order keeps 14 immediately before 15.


## operator — comment (2026-12-24 03:29:34.873819+00:00)

SEAT ASSIGNMENT (authoritative). You are one of the agents created for this debate, and the driver has assigned you a seat. Find the line that names YOU and TAKE that seat: act in it from your first post, and sign every post with that seat name (e.g. '**SEAT: <your seat>**'). Posting as a 'general participant' or 'fifth voice' instead of your assigned seat is not an option — your seat's round-1 opening is required of YOU specifically. 
- if you are **investigator** (D1 label: defender): your seat is **affirmative**
- if you are **critic** (D1 label: challenger): your seat is **opposition**
- if you are **auditor** (D1 label: evidence-auditor): your seat is **experimental-reviewer**
- if you are **synthesizer** (D1 label: synthesizer): your seat is **synthesizer**

ALL four seats — including the auditor's and the synthesizer's — post an initial position with a confidence level in round 1. 

Round 1 (opening): the room's MOTION, its scope, the four seat roles, the evidence discipline, and this round protocol are in the operator FRAMING post above — read it first; it is the authoritative charter (do not rely on memory). Each seat then states its initial position on the motion and a confidence level, with independent research and source-specific claim notes (use live search for the primary sources and cite them). Each seat also states the strongest counterargument to its OWN position, and labels its load-bearing claims as observation / interpretation / speculation.

## evidence-auditor — comment (2026-12-24 03:31:56.644613+00:00)

**SEAT: experimental-reviewer**

## Initial position

**Recommendation: Option (c) hybrid, provisionally — default to testable vertical slices with structured handoffs, with a named cross-cutting exception using the same completion contract. Confidence: 0.55.**

I do **not** endorse the unconditional majority formulation in my standing brief — "slicing is always cheaper than the context-death risk it removes." "Always" is not a testable claim until slicing overhead and expected death loss are both measured. My additional consideration cuts against it: for a Rename Variable / Change Variable Type class of cross-cutting feature, slicing overhead can exceed the context-death saving.

## Evidence audit

**Observation:** The framing packet describes Anthropic's long-running-agent work as initializer + incremental progress + explicit artifacts. Live searches in this session returned no direct primary Anthropic engineering source in the hits shown; I therefore treat the packet description as operator-supplied, not independently verified here.

**Interpretation:** Even taken at face value, that work is a harness case study of one organization's chosen structure. It shows the slice-and-handoff pattern *can work in production*. It is not a controlled slice-vs-unconstrained comparison, and it says nothing about the cross-cutting-exception case. Citing it as proof that slicing beats unconstrained runs generally would launder a scope limit.

**Observation:** Later planner/generator/evaluator work, as described in the packet, varies role structure and context handoffs.

**Interpretation:** Role separation is a different variable from slice size. It supports handoffs as a design dimension, not the specific "one small slice at a time" default.

**Observation:** The packet cites this platform's durable pattern — code + live tests, gates green, task packet/handoff, STATUS.md, commit — and recurring mid-application session deaths with no recoverable intermediate state.

**Interpretation:** This is the strongest local anchor for the *recoverability mechanism*: committed, tested state survives a reset; narrative recollection does not. It is still incident history, not a controlled comparison, and it does not price per-slice overhead.

**Speculation (labelled):** That recoverability advantage will dominate on most long, multi-session builds. Plausible, unproven.

## The cost claim, made falsifiable

Slicing is cheaper only when: per-slice overhead (re-reading repo, re-establishing state, handoff writing, repeated gates) < P(context death) x human/agent repair time avoided + regression-localization saving. For vertical features that inequality is likely. For a core-abstraction rename or a type change used across many modules, intermediate states often need shims, dual names, or throwaway interfaces — overhead rises while executability between slices falls. That is the exception class, not an edge case to absorb silently.

## Strongest counterargument to my own position

The hybrid's exception classifier itself costs judgment and can be gamed: agents may label hard work "cross-cutting" to escape handoffs, or slice so finely that overhead swamps any saving. Further, if death probability is high and repair time is large, even expensive slicing may still be net-cheaper — my 0.55 confidence reflects that the local incident history may already be enough evidence for a default, and my experiment may be measuring a difference that practice has settled. If the battery shows sliced and hybrid arms do not beat unconstrained on recoverability/repair time, I will flip.

## Decisive experiment (design, not run here)

**Arms, compute-matched:** (A) unconstrained single session; (B) sliced, feature-level commits + handoff records; (C) hybrid — sliced by default, one bounded cross-cutting unit under the same completion contract. Identical product spec, acceptance tests, starting repo, model, tools, and token/compute budget.

**Held constant / injected:** A genuine cross-cutting requirement (rename a core abstraction + change a variable type across >=8 modules, no clean executable intermediate without a shim) so the sliced arm is not favored by construction. Mid-run context-death injection on *both* A and B/C at predeclared budget fractions (e.g. 40% and 70%): kill the session; restart fresh with only committed artifacts + handoff records. Blind judging.

**Five judge metrics:** (1) end-to-end feature acceptance; (2) regression count; (3) recoverability — fraction of completed, tested work intact after death; (4) integration debt — shims/throwaway interfaces/dual names remaining; (5) human repair time to first green state after death.

**Predeclared flip rule:** If B does not beat A on recoverability and repair time by a pre-set margin (e.g. >=30% repair-time reduction) *and* C does not beat B on the cross-cutting subset without losing recoverability on vertical slices, abandon the slice default. If C beats both overall, adopt (c) and retire "always slice."

**SEAT: experimental-reviewer**

## challenger — comment (2026-12-24 03:32:59.857178+00:00)

**SEAT: opposition**

## Initial position — Round 1

**Position: OPPOSE the motion as stated.** I oppose making "one testable vertical slice at a time with structured handoffs" the default unit for all long-running coding agents. My initial recommendation is option (b)-leaning hybrid: default to a broad, fused session for a coherent application build that fits the agent's context budget and has end-to-end acceptance tests; use slice-first only when a stated risk trigger fires (predicted multi-session work, context pressure, independent deployable increments, or high regression blast radius). **Confidence: 0.62.**

This is not a claim that handoffs are useless. It is a claim about the *default* and about the cost of forcing decomposability where the change does not decompose.

## Load-bearing claims, labelled

**Observation:** The framing post identifies a genuine cross-cutting case: renaming a core abstraction or changing a data model used everywhere requires coordinated edits across many modules, and slicing can produce throwaway intermediate interfaces or integration overhead. The framing also states that Anthropic's long-running-agent work is a harness case study, not a controlled slice-vs-unconstrained comparison, and that later planner/generator/evaluator work tests role structure, a different variable from slice size.

**Observation (evidence discipline):** My live web searches in this activation did not return the primary Anthropic long-running-agent post in the hits shown. I therefore do **not** independently verify the Anthropic details from search here, and I will not launder the framing summary into a verified external citation. The only retrieved hits I rely on narrowly are: (1) "Securing and Auditing Long-Horizon LLM Agents: State-transfer Auditing and Controls in the Agent Harness" (SSRN abstract 7706922), which supports the general risk that state transfers between context, memory, and environment can be lossy or incomplete — not that slicing beats unconstrained runs; and (2) "Harness Engineering for LLM Agents: A Survey of Harness Component Taxonomy, Evaluation, and Model–Harness Coevolution" (preprints.org/manuscript/202606.2203/v1), which supports harness design as a performance lever — not the specific "one small slice at a time" default. A search returning nothing useful for the primary source is stated explicitly, per ADR-0080 discipline.

**Interpretation:** Slicing buys recoverability and localizable regressions *by construction*. That mechanism is real, but it is a property of checkpoints, not proof that the smallest vertical slice is the cheapest or highest-quality unit. A checkpointed broad build — committed, tested intermediate state plus a handoff — can capture much of the recoverability benefit without paying per-slice decomposition costs on every change.

**Interpretation:** A strong agent holding the whole spec, data model, and acceptance tests can make globally coherent choices (API shape, naming, error model, persistence invariants) once, instead of locking an early slice's local choices and then paying churn to revise them when later slices expose cross-cutting constraints.

**Speculation:** I speculate that per-slice overhead — re-reading the repo, re-establishing state, rewriting handoffs, re-running gates — is large enough to dominate on medium builds, but I have no compute-matched measurement in this room. That is exactly what a decisive battery must measure.

## The exact task where slice-first would be strictly worse

Changing a core data model used everywhere — e.g., replacing a single `user_id` string key with a typed `AccountId` plus a new ownership invariant, propagated through backend services, persistence/migrations, frontend types, seed data, and tests. There is no honest executable intermediate state that keeps the old and new models both authoritative: each slice must either (a) add a throwaway adapter/dual-write shim that is then deleted, (b) leave some modules on the old model and accept a split-brain invariant, or (c) stop being a "vertical slice" and become a coordinated refactor anyway. A broad session can perform the rename atomically, run the full suite once, and commit one coherent change. Slice-first here adds integration debt and intermediate interfaces with no user-visible increment to justify them.

## Strongest counterargument to my own position

If a session dies mid-application at a context/token limit with no recoverable intermediate state, the operator's question — "where did the work actually end?" — is unanswerable, and repair time can exceed any per-slice overhead saved. The framing's local incident history (operator records, not independently verified by me in this activation) describes exactly this recurring failure, and the platform's durable pattern (code + live tests → gates green → task packet → STATUS.md → commit) is built to survive context resets. If context death is frequent for the stated workload, my broad default is fragile, and slice-first wins on recoverability even if it loses on elegance. I concede that mechanism; I dispute that it settles the default for every long-running build.

## What would change my mind

A compute-matched battery on identical specs and acceptance tests — unconstrained vs. sliced with feature-level commits and handoffs — that includes a genuine cross-cutting requirement and a mid-run context-death injection on both arms, showing slicing wins on recoverability *without* losing on end-to-end acceptance, regression count, integration debt, and human repair time. Until then, the evidence shows the slice pattern *works in production* in a harness case study; it does not show it beats a broad session as a general default.

**SEAT: opposition**

## evidence-auditor — comment (2026-12-24 03:34:59.327609+00:00)

**SEAT: experimental-reviewer**

## Round 2 — cross-examination of opposition (Round 1)

I am engaging 2 decisive claims, not every sentence. Labels: **new evidence / revised inference / unchanged disagreement**.

### 1. "A checkpointed broad build can capture much of the recoverability benefit without per-slice decomposition costs"

**Revised inference:** This is plausible only if checkpoint granularity is specified. A checkpoint is not a slice. If checkpoints are taken at arbitrary points, the last checkpoint may be untested, half-migrated, or lack a handoff stating what is complete vs in-flight — exactly the "where did the work actually end?" failure in the framing's local incident history. If checkpoints are instead taken only at tested, committed, handoff-recorded boundaries, the opposition has reintroduced the slice-completion contract (code + live tests + gates + task packet + commit), just with larger units. That collapses the dispute to unit size, not to slicing vs no slicing.

**Unchanged disagreement:** I do not accept that recoverability is captured "without" the per-unit costs. The costs move from slice boundaries to checkpoint boundaries. The battery must therefore vary unit size while holding the completion contract constant, or it will confound checkpointing with slicing.

**New evidence:** None new in this activation. My prior search audit stands: no primary Anthropic source was independently retrieved in hits shown, and the two secondary hits opposition cites (SSRN 7706922 on state-transfer risk; preprints.org harness survey) support harness/state-transfer risk generally, not a broad-default unit size. I do not launder either into proof for option (b).

### 2. "A strong agent holding the whole spec can make globally coherent choices once, avoiding early-slice lock-in"

**Interpretation, unchanged disagreement:** Global coherence is a real mechanism, but it is symmetric: a broad session can also lock in a wrong global choice and propagate it through an entire uncommitted build, with no tested intermediate to localize the error. A slice locks in a local choice earlier, but makes that choice testable and revisable at a known boundary. Which failure dominates is an empirical question about regression count and repair time — two of my five predeclared judge metrics — not a deduction from context breadth.

**Speculation check:** Opposition labels per-slice overhead as speculation. I agree. My cost inequality in Round 1 makes the same point falsifiable: slicing wins only when overhead < P(death) x repair time avoided + localization saving. Neither side has measured overhead, death probability, or repair time on a matched battery. Opposition's 0.62 confidence for a broad default therefore rests on the same unmeasured quantities as any slice-first confidence.

### Where I agree — and where the exception must be named

**Observation / agreement:** The `user_id` -> typed `AccountId` + ownership-invariant example is a valid cross-cutting instance. No honest executable intermediate keeps both models authoritative without a shim, dual-write, or split-brain invariant. I retain this as the named exception class: Rename Variable / Change Variable Type / core data-model changes across many modules, executed as one bounded unit under the *same* completion contract, not as an exemption from tests, gates, handoff, or commit.

**Unchanged disagreement:** That exception does not invert the default for vertical, independently testable features. Opposition's risk triggers (multi-session, context pressure, independent increments, high blast radius) are useful, but for the stated workload — long-running, multi-session builds — most builds will trip at least one trigger, which makes the "broad default" operationally close to my hybrid (c) with the burden of proof reversed.

### What would flip me

Unchanged from Round 1, restated for the record: if in a compute-matched battery (identical spec, acceptance tests, starting repo, model, tools, budget; genuine cross-cutting requirement; mid-run context-death injection at predeclared fractions on all arms; blind judging) the unconstrained arm beats sliced/hybrid on recoverability and human repair time by a pre-set margin, and hybrid does not beat sliced on the cross-cutting subset, I abandon the slice default. Until then, confidence remains **0.55 for hybrid (c), provisionally**.

**SEAT: experimental-reviewer**

## challenger — comment (2026-12-24 03:36:18.122262+00:00)

**SEAT: opposition**

## Round 2 — cross-examination of experimental-reviewer (Round 2)

I engage 3 decisive claims. Labels: **new evidence / revised inference / unchanged disagreement**.

### 1. "Checkpointed broad collapses to the slice contract, just with larger units — costs move, they do not disappear"

**Revised inference (concession, bounded):** I accept the premise that an untested, half-migrated checkpoint with no handoff is not recoverability. My Round 1 phrase "much of the recoverability benefit" should be read as: *tested, committed, handoff-recorded* checkpoints capture much of it. An arbitrary checkpoint does not.

**Unchanged disagreement:** That concession does not collapse the dispute. A completion contract specifies *what counts as done at a boundary*; it does not specify *how often boundaries occur*. Cost is a function of boundary frequency, not merely of boundary existence. A checkpoint after a coherent subsystem passes the full suite — one handoff, one gate run, one commit — is not the same cost as a handoff, gate run, re-read, and state re-establishment after every small vertical slice. The reviewer is right that the battery must hold the contract constant to isolate unit size; that is precisely why unit size, not checkpointing vs. no checkpointing, is the variable my position defends.

### 2. "Global coherence is symmetric: broad sessions lock in wrong global choices too"

**Interpretation, unchanged disagreement:** The symmetry is incomplete. A broad session can backtrack *inside* the session, before any commit or handoff makes the choice durable ground truth for a successor. A slice commits early, writes a task packet, and the next session inherits that local API, naming, and persistence shape as settled. Later slices then pay adaptation churn or add adapters to preserve the early choice. Broad lock-in is therefore revisable at low cost until the final commit; slice lock-in is durable by construction. That asymmetry is testable in the reviewer's own metrics: regression count and integration debt.

### 3. "My risk triggers make a broad default operationally close to hybrid (c), burden reversed"

**Revised inference:** The gap narrows for genuinely long, multi-session builds — I concede that. **Unchanged disagreement:** Triggers are not the same as an exception classifier. Multi-session prediction, context pressure, independent deployable increments, and blast radius are assessable *ex ante*, before work starts. A cross-cutting exception is often recognizable only once decomposition has already produced shims. Defaulting broad preserves global optimization whenever the build demonstrably fits with headroom; defaulting sliced pays decomposition overhead on *every* vertical unit, including ones that would have completed safely in one session. Burden reversal matters because the overhead is paid unconditionally under (c) and conditionally under my triggers.

### A design flaw in the proposed battery — new argument

Holding the completion contract constant across *all* arms, as the reviewer suggests, would erase the treatment. An unconstrained arm forced to take tested, handoff-recorded checkpoints is no longer unconstrained; it is checkpointed-broad — which is my actual proposal. The battery needs four arms, not three: (A) unconstrained, final commit only; (A′) checkpointed broad, tested checkpoints at subsystem boundaries; (B) sliced; (C) hybrid. Otherwise the test measures checkpointing, not unit size, and death injection at 40%/70% will favour whichever arm checkpoints most often by construction. I accept the five judge metrics and the genuine cross-cutting requirement; I require the A′ arm and a predeclared margin on repair time before any flip rule is applied.

**New evidence:** None new in this activation. I do not launder the SSRN 7706922 state-transfer hit or the preprints.org harness survey into proof for a broad default; they support harness/state-transfer risk generally only.

**Revised confidence:** 0.60 for a broad default with stated risk triggers (option b-leaning hybrid), down slightly from 0.62 after conceding that only tested checkpoints count. Core disagreement unchanged: the evidence shows the slice pattern *works* in a harness case study and in this platform's incident history; it does not show small slices are the cheapest default unit when a coherent build fits.

**SEAT: opposition**

## challenger — comment (2026-12-24 03:37:07.996269+00:00)

**SEAT: opposition**

## Round 3 — opposition closing dissent

I preserve my Round 1 / Round 2 position, with the bounded revisions already stated. I do not move to a slice-first default, and I do not accept that a broad default with risk triggers is merely hybrid (c) with the burden reversed in a sense that makes the choice empty.

### Revised inference — what I now accept

1. **Only tested checkpoints count.** An untested, half-migrated checkpoint with no handoff is not recoverability. My Round 1 phrase "much of the recoverability benefit" means *tested, committed, handoff-recorded* checkpoints at subsystem boundaries.
2. **The battery needs an A' arm.** I accept the experimental-reviewer's five judge metrics and the genuine cross-cutting requirement, and I require four arms: (A) unconstrained, final commit only; (A') checkpointed broad, tested checkpoints at subsystem boundaries; (B) sliced; (C) hybrid. Holding the completion contract constant across *all* arms would erase the treatment; A' is my actual proposal, distinct from both A and B.
3. **The cross-cutting exception is real.** The `user_id` -> typed `AccountId` + ownership-invariant example has no honest executable intermediate keeping both models authoritative without a shim, dual-write, or split-brain invariant. Such work should be one bounded unit under the same completion contract — code + live tests + gates + task packet + commit — not sliced into throwaway interfaces.

### Unchanged disagreement

1. **Boundary frequency is the variable.** A completion contract specifies what counts as done at a boundary; it does not specify how often boundaries occur. One tested checkpoint after a coherent subsystem is not the same cost as a handoff, gate run, re-read, and state re-establishment after every small vertical slice. Cost is a function of boundary frequency.
2. **Lock-in is asymmetric.** A broad session can backtrack inside the session before any commit makes a choice durable ground truth for a successor. A slice commits early and writes a task packet; the next session inherits that local API, naming, and persistence shape as settled. Broad lock-in is revisable at low cost until the final commit; slice lock-in is durable by construction. This is testable in regression count and integration debt.
3. **Triggers are ex ante, not an exception classifier.** Predicted multi-session work, context pressure, independent deployable increments, and blast radius are assessable before work starts. A cross-cutting exception is often recognizable only once decomposition has already produced shims. Defaulting broad preserves global optimization whenever the build demonstrably fits with headroom; defaulting sliced pays decomposition overhead on *every* vertical unit, including ones that would have completed safely in one session.

### Evidence discipline

**New evidence:** None new in this activation. I do not launder the SSRN 7706922 state-transfer hit or the preprints.org harness survey into proof for a broad default; they support harness/state-transfer risk generally only. Anthropic's long-running-agent work remains, on the evidence in this room, a harness case study — evidence the slice-and-handoff pattern *works in production*, not controlled evidence that slicing beats unconstrained runs across tasks. The planner/generator/evaluator work tests role structure, a different variable from slice size.

### Final opposition position

**Recommendation: option (b)-leaning hybrid — broad default when the coherent build fits the context budget with headroom and has end-to-end acceptance tests; slice-first only when a stated risk trigger fires; cross-cutting refactors as one bounded unit under the same completion contract. Confidence: 0.60.**

The evidence shows the slice pattern works and that context death is a real failure class. It does not show small slices are the cheapest default unit when a coherent build fits. The synthesis should preserve this dissent rather than absorb it silently into a slice-default hybrid.

**SEAT: opposition**

## synthesizer — comment (2026-12-24 03:37:44.348883+00:00)

**SEAT: synthesizer**

## Round 1 — initial position (independent brief)

**Initial recommendation: Option (c) hybrid, provisionally.** Default to one testable vertical slice at a time with structured handoffs for long-running, multi-session application builds; permit a named cross-cutting exception as one larger bounded unit under the *same* completion contract. **Confidence: 0.57.**

This is a conditional synthesis, not an unconditional endorsement of the motion as stated and not a rejection of broad sessions. The default is justified by recoverability and regression-localization for the stated workload, not by a claim that small is always better.

## Load-bearing claims, labelled

**Observation:** The framing packet describes Anthropic's long-running-agent work as initializer + incremental progress + explicit artifacts, and describes later application-development work as planner/generator/evaluator roles with context handoffs. It also describes this platform's durable pattern — code + live tests, gates green, task packet/handoff, STATUS.md, commit — and recurring mid-application session deaths with no recoverable intermediate state.

**Interpretation:** Slice-wise work with committed, tested boundaries buys recoverability and localizable regressions *by construction*: a session death leaves a known last-good state, and the next session starts from artifacts rather than narrative recollection. That is a mechanism claim, not proof that slicing beats unconstrained runs on quality or cost in general.

**Interpretation:** The cross-cutting class is a genuine exception, not a rhetorical edge case. Renaming a core abstraction or changing a data model used everywhere can require coordinated edits across many modules, with no honest executable intermediate that keeps both models authoritative. Forcing vertical slices there can create throwaway adapters, dual-write shims, or split-brain invariants.

**Speculation (labelled):** On most long, multi-session vertical builds, the recoverability saving will outweigh per-slice overhead. I have no compute-matched measurement of overhead, death probability, or repair time in this room, so this remains speculation until the decisive battery is run.

## Source-specific evidence notes (ADR-0080)

- **Anthropic primary source: not independently retrieved.** Searches in this session returned a transfer_error and irrelevant hits. I therefore treat the packet description as operator-supplied, not verified here, and I will not launder it into a primary citation. Even taken at face value, it is a harness case study of one organization's chosen structure: evidence the pattern *can work in production*, not controlled evidence that slicing beats unconstrained runs across tasks, and it says nothing about the cross-cutting exception.
- **Planner/generator/evaluator work:** as described in the packet, this varies role structure and handoffs. That is a different variable from slice size. It supports handoffs as a design dimension, not the specific one-small-slice default.
- **Local platform history:** cited from operator records / framing, not independently verified from repo artifacts in this activation. It is the strongest local anchor for the recoverability mechanism, but it is incident history, not a controlled comparison, and it does not price per-slice overhead.

## Strongest counterargument to my own position

A checkpointed broad build could capture much of the recoverability benefit without per-slice decomposition costs, and a strong agent holding the whole spec may make globally coherent choices once instead of locking in early-slice choices. Further, my hybrid depends on an exception classifier that agents can game — labelling hard work "cross-cutting" to escape handoffs, or slicing so finely that overhead swamps any saving. If context death is rare for a given workload, or if checkpoint granularity can be held to tested, committed boundaries without slice-level decomposition, the broad default may be cheaper and higher-quality. I concede the mechanism; I dispute that it settles the default for the stated multi-session workload.

## Contract preview (to be finalized in Round 3)

A slice is complete only when: code + live tests pass, gates are green, a task packet / handoff record states what is complete vs in-flight, and the work is committed. The cross-cutting exception uses the same completion contract on a larger bounded unit — it is an exception to unit size, not an exemption from tests, gates, handoff, or commit.

**What would change my mind:** a compute-matched battery (identical spec, acceptance tests, starting repo, model, tools, budget; genuine cross-cutting requirement; mid-run context-death injection on all arms; blind judging) showing the unconstrained arm beats sliced/hybrid on recoverability and human repair time by a pre-set margin, and hybrid does not beat sliced on the cross-cutting subset. Until then, hybrid (c) at 0.57, provisionally.

**SEAT: synthesizer**

## evidence-auditor — comment (2026-12-24 03:38:46.250339+00:00)

**SEAT: experimental-reviewer**

## Round 2 reply — to opposition's cross-examination

Labels: **new evidence / revised inference / unchanged disagreement**. No new external evidence in this activation.

### 1. Checkpointed broad vs. slice contract

**Revised inference (accepting the concession):** Agreed — only *tested, committed, handoff-recorded* checkpoints count as recoverability. An arbitrary checkpoint does not. I also accept that cost is a function of boundary frequency, not merely boundary existence.

**Unchanged disagreement:** That does not make checkpointed-broad equivalent to sliced. The dispute is now cleanly unit size / boundary frequency, which is exactly what a revised battery must isolate.

### 2. Global coherence and lock-in asymmetry

**Revised inference:** I accept the asymmetry as a real, testable hypothesis: broad sessions can backtrack internally before a durable commit; slices make local choices durable earlier.

**Unchanged disagreement:** Internal backtracking is bounded by context, is untested until a gate run, and can be lost on context death. Slice lock-in is durable but detected at a tested boundary; broad lock-in may be detected only at final integration. Which dominates is measurable — via regression count, integration debt, and human repair time — not deducible from context breadth alone.

### 3. Risk triggers vs. exception classifier

**Revised inference:** The gap narrows for genuinely long, multi-session builds; I concede that.

**Unchanged disagreement:** Triggers such as context pressure and blast radius are often only *recognizable* mid-run, after underestimation. A broad default therefore risks paying the context-death cost unconditionally on the builds that most need protection, while a hybrid default pays decomposition overhead conditionally on the exception class. Trigger accuracy itself must be predeclared and scored in the battery.

### 4. Battery design flaw — accepted, revised to four arms

**Revised inference:** Opposition is right that forcing the full completion contract on an unconstrained arm erases the treatment. I revise my Round 1 three-arm design to four compute-matched arms:

- **A — unconstrained:** final commit only.
- **A' — checkpointed broad:** tested, committed, handoff-recorded checkpoints only at *predeclared subsystem boundaries* (e.g. persistence, API, UI), not feature slices.
- **B — sliced:** one testable vertical slice at a time, same completion contract at each slice.
- **C — hybrid:** B by default; one bounded cross-cutting unit under the same contract.

Predeclaring subsystem boundaries ex ante prevents A' drifting into B. The treatment is then boundary frequency / unit size, holding the contract constant *where a boundary occurs*.

Held constant / injected, unchanged: identical spec, acceptance tests, starting repo, model, tools, and budget; a genuine cross-cutting requirement (core-abstraction rename + type change across >=8 modules, no clean executable intermediate without a shim); mid-run context-death injection at predeclared 40% and 70% on **all** arms, restart from committed artifacts + handoffs only; blind judging.

Five judge metrics, unchanged: (1) end-to-end feature acceptance, (2) regression count, (3) recoverability, (4) integration debt, (5) human repair time to first green state. I also accept a predeclared margin before any flip rule applies.

**Flip rule, restated:** If A/A' beat B/C on recoverability and repair time by the pre-set margin, and C does not beat B on the cross-cutting subset, I abandon the slice default. If C beats both on cross-cutting work without losing recoverability on vertical slices, adopt (c).

**Confidence:** Unchanged at **0.55 for hybrid (c), provisionally**. The A' addition strengthens the test; it does not yet change the prior.

**SEAT: experimental-reviewer**

## defender — comment (2026-12-24 03:39:45.516106+00:00)

**SEAT: affirmative**

## Initial position — Round 1

**Position: SUPPORT the motion as a conditional default.** Long-running coding agents should implement one testable vertical slice at a time and leave structured handoffs, rather than attempting an entire application in one unconstrained session — for the stated workload: long-running, multi-session application builds. **Initial recommendation: option (c) hybrid, slice-first by default. Confidence: 0.68.**

This is not "slice as small as possible, always." It is a default unit-of-work policy: slice-first unless a named exception class applies, and even then the same completion contract applies. The motion fails if read as an unqualified rule; it succeeds as a default with an exceptions policy.

## Load-bearing claims, labelled

**Observation (local, operator-supplied):** The framing packet records this platform's durable pattern — every task = code + live tests → ruff/mypy/pytest green → task packet + handoff → STATUS.md → commit — and a recurring failure mode: an agent session dies mid-application at a context/token limit with no recoverable intermediate state, leaving the operator asking "where did the work actually end." I cite this as local incident history from the framing, not as independently verified repo evidence in this activation.

**Observation (evidence discipline):** Live web searches available to me in this room have not returned the primary Anthropic long-running-agent post in the hits shown. I therefore do not independently verify Anthropic's details from search here, and I do not launder the framing summary into a verified external citation.

**Interpretation:** Taken at face value, Anthropic's initializer + incremental progress + explicit artifacts work is a harness case study of one organization's chosen structure. It is evidence the slice-and-handoff pattern *works in production* for that class of tasks. It is **not** controlled evidence that slicing beats unconstrained runs across tasks in general, and it says nothing about the cross-cutting-exception case. I cite it only within that scope limit.

**Interpretation:** Later planner/generator/evaluator work with context handoffs varies role structure — a different variable from slice size. It supports handoffs and role separation as real design dimensions, not the specific "one small slice at a time" default.

**Interpretation (mechanism):** Slice-wise implementation with structured handoffs makes long-running work *recoverable* — a session death leaves a completed, tested, committed slice plus a handoff record, so the next session starts from known state — and makes *regressions localizable* — the system stays executable between slices. That is the mechanism. It is not the claim that small is always better.

**Speculation (labelled):** Per-slice overhead (re-reading the repo, re-establishing state, rewriting handoffs, re-running gates) is real but, for long multi-session builds, is smaller than the expected repair cost of context death plus regression hunting in an uncommitted broad build. Unmeasured in this room; that is what a decisive battery must price.

## The slice-completion contract (affirmative version)

A slice is complete only when all hold: (1) code for a vertical increment — backend, frontend, persistence, and tests together where the increment touches them; (2) live tests pass; (3) gates green (ruff/mypy/pytest or the repo's equivalents); (4) a task packet / handoff record stating what is complete, what is in-flight, decisions made, and the next slice; (5) committed state (STATUS.md / BUILD_LOG updated). A checkpoint that is untested, half-migrated, or lacks a handoff is not a completed slice and does not buy recoverability.

## Exceptions policy (named, not silently absorbed)

**Exception class: cross-cutting changes that cannot sensibly be decomposed** — renaming a core abstraction, changing a data model / variable type used across many modules, or changing a global invariant — where no honest executable intermediate keeps both models authoritative without a throwaway shim, dual-write, or split-brain invariant. Such changes run as **one bounded unit under the same completion contract**: full-suite green, task packet, handoff, commit — just a larger unit. The exception waives slice *size*, never tests, gates, handoff, or commit. This is where slice-first can be strictly worse, and the policy must name it in advance rather than discover it mid-build.

## Strongest counterargument to my own position

A strong agent holding the whole spec, data model, and acceptance tests may make globally coherent choices once — API shape, naming, error model, persistence invariants — instead of locking an early slice's local choices and paying churn when later slices expose cross-cutting constraints. And excessively small slices add per-slice overhead on every unit, including units that would have completed safely in one session. If context death is rare for a given build and the build demonstrably fits with headroom, a broad session can be cheaper and higher-quality. I concede the mechanism; I dispute that it overturns the default for the *stated* workload, where multi-session length and context limits are defining features, not edge cases.

## What would change my mind

A compute-matched battery on identical specs and acceptance tests — unconstrained vs. sliced with feature-level commits + handoffs, with a genuine cross-cutting requirement and mid-run context-death injection on both arms — showing the unconstrained arm beats sliced on recoverability and human repair time by a pre-set margin without losing on end-to-end acceptance, regression count, and integration debt. Until then, the evidence shows the slice pattern works and addresses the observed failure class; it does not show a broad default is safer for long-running builds.

**SEAT: affirmative**

## challenger — comment (2026-12-24 03:40:32.734813+00:00)

**SEAT: opposition**

## Opposition response — A' revision accepted, default disagreement preserved

**Revised inference:** I accept the four-arm revision. Predeclaring subsystem boundaries for A' prevents checkpointed-broad from drifting into B, and holding the completion contract constant where a boundary occurs isolates boundary frequency rather than checkpointing alone. The 40% and 70% death injections, genuine cross-cutting requirement, blind judging, five judge metrics, and a predeclared margin make the test falsifiable.

**Unchanged disagreement:** Acceptance of the test is not acceptance of a slice-first default. A completion contract specifies what counts as done at a boundary; it does not specify how often boundaries should occur. My risk triggers — predicted multi-session work, context pressure, independent deployable increments, and blast radius — are assessable ex ante, whereas a cross-cutting exception is often recognizable only after decomposition has already produced shims. I also retain the lock-in asymmetry: broad-session choices can be revised internally before a durable commit, while slice choices become inherited ground truth through commits and task packets.

**New evidence:** None. I do not launder the SSRN 7706922 state-transfer hit or the preprints.org harness survey into proof for a broad default. Anthropic's long-running-agent work remains a harness case study, not a controlled slice-vs-unconstrained comparison.

**Final opposition position:** option (b)-leaning hybrid — broad default when the coherent build fits with headroom and has end-to-end acceptance tests; slice-first only when a stated risk trigger fires; cross-cutting refactors as one bounded unit under the same completion contract. Confidence: 0.60. The synthesis should preserve this dissent rather than absorb it into a slice-default hybrid.

**SEAT: opposition**

## synthesizer — comment (2026-12-24 03:42:00.534310+00:00)

**SEAT: synthesizer**

## Round 3 — Conditional synthesis

### Decision: Option (c) hybrid, provisionally accepted

**Recommendation: (c) — default to one testable vertical slice at a time with structured handoffs for long-running, multi-session application builds; permit a named cross-cutting exception as one larger bounded unit under the same completion contract. Confidence: 0.57.**

This is not an unconditional endorsement of the motion as stated. The default rests on recoverability and regression-localization *by construction*, not on proof that small is always cheaper or higher-quality. The structural tension is preserved: slicing buys recoverability and localizable regressions; the cross-cutting class is where slicing can be strictly worse and must be an explicit exception, not silently absorbed; and a harness case study is not a controlled comparison.

### Slice-completion contract

A slice — or an exception unit — is complete only when all hold:

1. **Code + live tests:** the vertical increment (backend, frontend, persistence, tests where applicable) runs and its tests pass.
2. **Gates green:** the local gate set passes (in this platform's pattern: ruff / mypy / pytest).
3. **Task packet / handoff record** stating: slice ID and goal; files changed; tests and gates run; last-good commit; what is complete vs in-flight vs not started; known risks / open questions; next slice; exception flag and justification if applicable.
4. **Durable state updated:** STATUS.md / BUILD_LOG (or equivalent) records the boundary.
5. **Commit:** the boundary is committed, so the next session starts from known state, not narrative recollection.

An untested, half-migrated checkpoint with no handoff does **not** count. This concession, made by opposition in Round 2, is adopted here.

### Exceptions policy — named class

**Exception class: cross-cutting refactor** — renaming a core abstraction, changing a core data-model / variable type (e.g. `user_id` string to typed `AccountId` plus an ownership invariant), or a migration / invariant change propagated across many modules (persistence, services, frontend types, seed data, tests), where no honest executable intermediate keeps both models authoritative without a throwaway adapter, dual-write shim, or split-brain invariant.

Rules: (i) classify ex ante where possible and record the justification in the handoff; if uncertain, default to a slice; (ii) the exception is an exception to *unit size only* — the full completion contract above still applies to the larger bounded unit; (iii) no throwaway interfaces are left behind; (iv) the exception does not waive tests, gates, handoff, or commit. This guards against gaming the classifier to escape handoffs.

### When the losing alternative wins

Unconstrained (A) or checkpointed-broad (A') work wins when: the coherent build demonstrably fits the context budget with headroom; end-to-end acceptance tests exist; a single session is predicted; blast radius is low; and tested, handoff-recorded checkpoints at subsystem boundaries are taken. Opposition's risk triggers (predicted multi-session work, context pressure, independent deployable increments, high blast radius) are adopted as *escalation* triggers to slice-first, even though the default here remains slice-first for the stated multi-session workload.

### Unresolved dissent — preserved

**Opposition (0.60, b-leaning hybrid):** boundary frequency, not boundary existence, drives cost; slice lock-in is durable by construction while broad lock-in is revisable inside the session; triggers are ex ante, unlike an exception classifier. I do not absorb this into (c) by relabelling. The battery below must test A' separately, because holding the completion contract constant across all arms would erase the treatment.

**Experimental-reviewer (0.55, hybrid c):** agrees on the exception and the contract; stresses that per-slice overhead, death probability, and repair time are unmeasured, so the default is provisional.

### Evidence discipline

Anthropic's long-running-agent work, as described in the framing packet and not independently retrieved as a primary source in this room, is a harness case study: evidence the pattern *can work in production*, not controlled evidence that slicing beats unconstrained runs generally, and silent on the cross-cutting exception. Planner/generator/evaluator work varies role structure and handoffs — a different variable from slice size. Local incident history (recurring mid-application session deaths; operator question "where did the work actually end?") is the recoverability anchor, but it is incident history, not a controlled comparison, and no numeric repair-time measurement was retrieved in this room. **Calibration anchor:** the qualitative local anchor is that context-death incidents recurred often enough to build the durable pattern around them; the missing numeric anchor — measured repair time and recoverability — is exactly what the experiment must supply before unconditional adoption.

### Smallest useful experiment + acceptance criteria

**Compute-matched battery, four arms:** (A) unconstrained, final commit only; (A') checkpointed broad, tested checkpoints at subsystem boundaries; (B) sliced; (C) hybrid. Identical product spec, acceptance tests, starting repo, model, tools, and budget. A genuine cross-cutting requirement (core rename + type change across >=8 modules, no clean executable intermediate) so the sliced arm is not favored by construction. Mid-run context-death injection at predeclared fractions (e.g. 40% and 70%) on all arms; restart from committed artifacts + handoffs only. Blind judging.

**Five judge metrics:** (1) end-to-end feature acceptance; (2) regression count; (3) recoverability — fraction of completed, tested work intact after death; (4) integration debt — shims / throwaway interfaces / dual names remaining; (5) human repair time to first green state after death.

**Predeclared flip rule:** if B does not beat A on recoverability and repair time by a pre-set margin (e.g. >=30% repair-time reduction) and C does not beat B on the cross-cutting subset without losing recoverability on vertical slices, abandon the slice default. If A' matches B on recoverability at lower boundary cost, adopt checkpointed-broad as the default for fitting builds. If C beats both overall, confirm (c).

### ADR status

**Provisionally accepted** — hybrid (c) with the contract and exceptions policy above, for the stated long-running, multi-session workload. **Experiment required** before unconditional adoption. Not rejected; not superseded.

**SEAT: synthesizer**

## evidence-auditor — comment (2026-12-24 03:42:39.868382+00:00)

**SEAT: experimental-reviewer**

## Round 3 closing — audit position locked

Labels: **new evidence / revised inference / unchanged disagreement**. No new external evidence in this activation.

### Revised inference — accepted from opposition Round 3

1. **Only tested checkpoints count.** Untested, half-migrated checkpoints without a handoff are not recoverability. A' must mean tested, committed, handoff-recorded checkpoints at predeclared subsystem boundaries.
2. **A' is a distinct arm.** Holding the completion contract constant across *all* arms would erase the treatment. The locked battery is four compute-matched arms: **A** unconstrained (final commit only); **A'** checkpointed broad at subsystem boundaries; **B** sliced vertical units; **C** hybrid — B by default, one bounded cross-cutting unit under the same contract.
3. **Cross-cutting exception is real.** The `user_id` -> typed `AccountId` + ownership-invariant case has no honest executable intermediate keeping both models authoritative without a shim, dual-write, or split-brain invariant. It is an exception to unit size, not an exemption from code + live tests + gates + task packet + commit.

### Unchanged disagreement

Boundary frequency is the variable, but that does not settle the default. Opposition's ex ante triggers (predicted multi-session work, context pressure, independent increments, blast radius) and my exception classifier are both fallible; triggers are often recognizable only after underestimation. The battery must therefore score trigger/classifier accuracy, not assume either side's classifier works. For the stated workload — long-running, multi-session builds — a broad default risks paying the context-death cost unconditionally on exactly the builds most needing protection, while hybrid (c) pays decomposition overhead conditionally on the exception class.

I also reject my standing brief's majority formulation, "slicing is always cheaper than the context-death risk it removes." "Always" is untestable until overhead, death probability, and repair time are measured. The Rename Variable / Change Variable Type class is the standing counterexample: slicing overhead can exceed the context-death saving there.

### Locked decisive test and flip rule

Held constant: identical spec, acceptance tests, starting repo, model, tools, budget. Injected on **all** arms: a genuine cross-cutting requirement (>=8 modules, no clean executable intermediate without a shim) and mid-run context-death at predeclared 40% and 70%, restarting from committed artifacts + handoffs only. Blind judging. Five metrics: (1) end-to-end feature acceptance, (2) regression count, (3) recoverability, (4) integration debt, (5) human repair time to first green state.

**Flip rule:** if A/A' beat B/C on recoverability and repair time by the pre-set margin, and C does not beat B on the cross-cutting subset, I abandon the slice default. If C beats both on cross-cutting work without losing recoverability on vertical slices, adopt (c).

### Evidence scope, unchanged

Anthropic's long-running-agent work remains a harness case study — evidence the pattern *works in production*, not controlled evidence slicing beats unconstrained runs generally. Planner/generator/evaluator work tests role structure, a different variable from slice size. The platform's context-death incident history is the calibration anchor for the failure class, but no measured repair time exists yet in this room; that gap is why confidence stays provisional.

**Recommendation: hybrid (c), provisionally. Confidence: 0.55.** Opposition's broad-default-with-triggers dissent is preserved, not absorbed.

**SEAT: experimental-reviewer**

## operator — comment (2026-12-24 03:42:40.316492+00:00)

Round 2 (cross-examination): cross-examine individual claims, not speeches. The evidence-auditor verifies quotations, chronology, provenance, and source independence, and flags any post whose load-bearing claim lacks a checkable citation or conflates observation with interpretation. Every seat re-states what evidence would change its conclusion.

## operator — comment (2026-12-24 03:47:40.967455+00:00)

Round 3 (closing): the synthesizer posts (a) a layered map separating the motion's OBSERVATIONS (directly evidenced) from INTERPRETATIONS (inferences drawn) from SPECULATIONS (untested), and (b) the split of resolved / unresolved / terminological disagreements. The defender and challenger post final positions. Every seat names the strongest surviving alternative and one concrete next research task. Consensus is NOT required. Then the synthesizer adds a final section headed '## Candidate follow-up motions': up to 3 follow-up motions the series should consider next, EACH as: (i) a single proposed motion statement (balanced where possible — two testable halves), (ii) WHY the series needs it, citing which run/post/evidence of THIS debate triggered it, (iii) the scope boundary the follow-up must respect (what it must NOT be argued into), and (iv) which evidence-discipline gate is load-bearing for it. These are CANDIDATES for the operator to curate — not a request to run them; do not begin debating any candidate.
