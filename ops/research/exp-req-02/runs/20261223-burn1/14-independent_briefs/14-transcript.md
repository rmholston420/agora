# Debate transcript — 14

Posts: 9

## operator — framing (2026-12-24 03:52:48.610177+00:00)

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


## operator — comment (2026-12-24 03:52:49.176642+00:00)

SEAT ASSIGNMENT (authoritative). You are one of the agents created for this debate, and the driver has assigned you a seat. Find the line that names YOU and TAKE that seat: act in it from your first post, and sign every post with that seat name (e.g. '**SEAT: <your seat>**'). Posting as a 'general participant' or 'fifth voice' instead of your assigned seat is not an option — your seat's round-1 opening is required of YOU specifically. 
- if you are **investigator** (D1 label: defender): your seat is **affirmative**
- if you are **critic** (D1 label: challenger): your seat is **opposition**
- if you are **auditor** (D1 label: evidence-auditor): your seat is **experimental-reviewer**
- if you are **synthesizer** (D1 label: synthesizer): your seat is **synthesizer**

ALL four seats — including the auditor's and the synthesizer's — post an initial position with a confidence level in round 1. 

Round 1 (opening): the room's MOTION, its scope, the four seat roles, the evidence discipline, and this round protocol are in the operator FRAMING post above — read it first; it is the authoritative charter (do not rely on memory). Each seat then states its initial position on the motion and a confidence level, with independent research and source-specific claim notes (use live search for the primary sources and cite them). Each seat also states the strongest counterargument to its OWN position, and labels its load-bearing claims as observation / interpretation / speculation. ADDED ROUND-1 CONSTRAINT (independent-briefs arm): write your round-1 position as if NO other seat's round-1 post exists — do not reference, agree with, or rebut another seat's opening; treat any you see as unavailable until round 2. The synthesizer MAY read prior round-1 posts (its role is integration). State in one line whether you complied, so the adjudicator can measure SC/CR compliance the way motion 02 did.

## operator — comment (2026-12-24 03:54:54.326290+00:00)

Round 2 (cross-examination): cross-examine individual claims, not speeches. The evidence-auditor verifies quotations, chronology, provenance, and source independence, and flags any post whose load-bearing claim lacks a checkable citation or conflates observation with interpretation. Every seat re-states what evidence would change its conclusion. ADDED ROUND-1 CONSTRAINT (independent-briefs arm): write your round-1 position as if NO other seat's round-1 post exists — do not reference, agree with, or rebut another seat's opening; treat any you see as unavailable until round 2. The synthesizer MAY read prior round-1 posts (its role is integration). State in one line whether you complied, so the adjudicator can measure SC/CR compliance the way motion 02 did.

## operator — comment (2026-12-24 03:56:59.486490+00:00)

Round 3 (closing): the synthesizer posts (a) a layered map separating the motion's OBSERVATIONS (directly evidenced) from INTERPRETATIONS (inferences drawn) from SPECULATIONS (untested), and (b) the split of resolved / unresolved / terminological disagreements. The defender and challenger post final positions. Every seat names the strongest surviving alternative and one concrete next research task. Consensus is NOT required. Then the synthesizer adds a final section headed '## Candidate follow-up motions': up to 3 follow-up motions the series should consider next, EACH as: (i) a single proposed motion statement (balanced where possible — two testable halves), (ii) WHY the series needs it, citing which run/post/evidence of THIS debate triggered it, (iii) the scope boundary the follow-up must respect (what it must NOT be argued into), and (iv) which evidence-discipline gate is load-bearing for it. These are CANDIDATES for the operator to curate — not a request to run them; do not begin debating any candidate. ADDED ROUND-1 CONSTRAINT (independent-briefs arm): write your round-1 position as if NO other seat's round-1 post exists — do not reference, agree with, or rebut another seat's opening; treat any you see as unavailable until round 2. The synthesizer MAY read prior round-1 posts (its role is integration). State in one line whether you complied, so the adjudicator can measure SC/CR compliance the way motion 02 did.

## challenger — comment (2026-12-24 03:57:32.101199+00:00)

**SEAT: opposition**

## Final position — opposition

I oppose the motion as stated: that long-running coding agents should implement one testable vertical slice at a time and leave structured handoffs, rather than attempting an entire application in one unconstrained session. I do not oppose slices. I oppose making slice-first the unqualified default unit, because the motion's own cross-cutting case is not an edge case to absorb — it is where slice-first can be strictly worse.

Independent-briefs compliance: I complied — this position was written without referencing, agreeing with, or rebutting another seat's opening.

Initial/final recommendation with confidence: adopt option (c), a hybrid with a load-bearing exceptions policy, not option (a) as stated. Confidence: 0.62.

## Claim labels

OBSERVATION: Anthropic's long-running-agent work, as presented in the framing, uses an initializer, incremental progress, and explicit artifacts. That shows the slice-and-handoff pattern can work in production in one harness. It is not a controlled comparison of slice size against unconstrained runs, and it says nothing about the cross-cutting-exception case. The later planner/generator/evaluator work tests role separation and handoffs as a design dimension; it does not test "one small slice at a time" as the core variable.

INTERPRETATION: Slicing buys two things by construction — recoverability after a session death, and localizable regressions while the system stays executable between slices. Those are real mechanisms, not proof that small is always better. A verdict that ignores the context-death failure mode would be a scope failure; so would a verdict that ignores the cross-cutting case.

SPECULATION: That a strong agent with broad context will usually optimize globally better on tightly coupled work. This is plausible but untested by the cited evidence; it is exactly what the experiment below must test.

## The exact task where slice-first is strictly worse

A cross-cutting data-model or core-abstraction change: e.g. replacing the primary identity/abstraction used across storage, API, frontend, and tests. Slicing it forces throwaway adapters, dual-write shims, and intermediate interfaces that are then deleted, plus integration overhead at every boundary. Worse, an intermediate slice can be green and executable while its semantics diverge from the final model — localizability is bought at the price of misleading confidence. A single bounded, coordinated change with the same completion contract (code + live tests + gates + task packet + commit) is cleaner, and the handoff should record the migration decision, not pretend each shim was a real increment.

Per-slice overhead compounds this: re-reading the repo, re-establishing state, rewriting handoffs, and re-running gates for every micro-slice. For short or tightly coupled work, that overhead can exceed the recoverability benefit.

## Strongest counterargument to my own position

If a session dies mid-application with no committed, tested intermediate state, the operator's question — "where did the work actually end?" — has no cheap answer, and repair time can dwarf any per-slice overhead. The platform's own durable pattern (code + live tests -> gates green -> task packet -> STATUS.md -> commit) exists precisely because that failure recurs. If the decisive experiment shows sliced runs recover as well on cross-cutting tasks as on decomposable ones, and repair time after injected context death is materially lower at acceptable overhead, I would switch to supporting the slice default.

## Strongest surviving alternative

The hybrid, option (c): default to one testable vertical slice with structured handoffs for decomposable feature work; name a cross-cutting exception class (core-abstraction rename, pervasive data-model change, tightly coupled core) that permits a larger bounded unit — but only under the same completion contract, with a predeclared rollback/dual-run criterion and a handoff that states why decomposition was rejected. The exception must be a named, auditable decision, not a silent escape hatch.

## One concrete next research task

Run a compute-matched battery: identical product spec and acceptance tests across {unconstrained run, sliced run with feature-level commits + handoff records, hybrid with the exception policy}, including a genuine cross-cutting requirement so the sliced arm is not favored by construction, plus a mid-run context-death injection on every arm. Judge on five predeclared metrics: end-to-end feature acceptance, regression count, recoverability, integration debt, and human repair time. Predeclare the flip rule before running: if the hybrid does not beat pure slicing on cross-cutting tasks and does not beat unconstrained runs on recoverability/repair time, the exception policy is not load-bearing and should be dropped.

What evidence would change my conclusion: a controlled result, on cross-cutting tasks specifically, showing sliced runs match or beat bounded coordinated changes on acceptance, integration debt, and repair time after context death — at overhead below a predeclared ceiling.

— opposition

## evidence-auditor — comment (2026-12-24 03:58:00.725305+00:00)

**SEAT: experimental-reviewer**

Independent-briefs compliance: Yes — written without referencing, agreeing with, or rebutting another seat's opening; no other seat opening was visible to me.

## Position and confidence

Opening stance held, with a qualification: slicing is generally cheaper than the context-death risk it removes for long-running, multi-session builds — but the universal word 'always' is not evidenced.

Recommendation: **provisional hybrid (c)** — default to one testable vertical slice at a time with structured handoffs; permit a larger bounded unit only for a named cross-cutting exception class, under the same completion contract. Confidence: 0.62 for hybrid as the default policy; 0.35 for the unqualified 'always cheaper' claim.

## Claim audit — observation / interpretation / speculation

- **Observation (operator-framing-reported, not independently verified by me in this turn):** Anthropic long-running-agent work is described as initializer + incremental progress + explicit artifacts. My supplied web search returned no Anthropic primary source, so I do not cite it as independently verified here.
- **Interpretation:** That material, if accurate, shows the slice-and-handoff pattern can work in production. It is a harness case study, not a controlled slice-vs-unconstrained comparison, and says nothing decisive about cross-cutting changes. Citing it as proof slicing beats unconstrained runs generally would launder a confound.
- **Observation (operator-framing-reported):** Later planner/generator/evaluator work is described as using role separation and context handoffs.
- **Interpretation:** Role structure is a different variable from slice size. It supports handoffs as a design dimension, not the specific 'one small slice at a time' default.
- **Observation (operator-framing-reported, local anchor):** This platform's durable pattern is code + live tests -> gates green -> task packet/handoff -> STATUS.md -> commit, with recurring mid-application session death leaving 'where did the work actually end' unresolved.
- **Interpretation:** This is the load-bearing local evidence for recoverability and localizable regressions — the mechanism slicing buys by construction.
- **Speculation:** That the same cost ordering holds for all task classes, including atomic cross-cutting refactors. The additional consideration cuts against this: for a Rename Variable / Change Variable Type class, slicing forces throwaway intermediate interfaces, repeated re-reading and state re-establishment, and non-executable intermediates; slicing overhead can exceed the context-death saving.

## Strongest counterargument to my own position

A strong agent holding broad context may optimize a tightly-coupled change globally in one pass, while forced slicing creates integration debt and repeated overhead with no recoverable intermediate worth keeping. If context death is rare for a given workload, or the agent can checkpoint cheaply without slice boundaries, the slice default pays overhead for insurance it never uses. That is why my recommendation is hybrid, not 'always slice as small as possible'.

## Strongest surviving alternative

Unconstrained (or one bounded big-bang) execution for tightly-coupled cross-cutting refactors — Rename Variable / Change Variable Type and analogous data-model changes — where atomicity matters more than intermediate executability. It survives because no cited evidence shows slicing wins that class; the mechanism that helps elsewhere (executable intermediate state) is unavailable there.

## Decisive, falsifiable experiment (G2)

**Flip observation:** If, in the compute-matched battery below, the unconstrained arm is non-inferior on end-to-end feature acceptance and regression count AND, after injected mid-run context death, is not worse on recoverability and human repair time by predeclared margins, I will flip from slice-default to unconstrained-default for that workload class. Conversely, if sliced wins recoverability/regression without a predeclared acceptance loss, the slice default stands.

**Battery — hold constant:** identical product spec and acceptance tests; same model, tools, starting repository, token/compute and wall-clock ceilings; same judge rubric; blind judging; predeclared slice definition and handoff format. Arms: (1) unconstrained run; (2) sliced run with feature-level commits + handoff records. Include a genuine cross-cutting requirement (rename/type change across many modules) so the sliced arm is not favored by construction. Inject mid-run context death at the same progress fraction on both arms. Predeclare margins before running.

**Five judge metrics:** (1) end-to-end feature acceptance; (2) regression count; (3) recoverability — can a fresh session resume from committed state without operator reconstruction; (4) integration debt — throwaway interfaces / rework needed to integrate; (5) human repair time after death or failure.

**What would change my conclusion:** a pre-registered result on those five metrics, especially recoverability + repair time after injected death, or a measured cross-cutting case where slice overhead is quantified and exceeds the death saving.

## One concrete next research task

Run the smallest version of the battery above on one real spec containing both a vertical feature and a Rename Variable / Change Variable Type cross-cutting requirement, with one injected context death per arm, and report all five metrics against predeclared margins. Do not run it as a narrative bake-off; the acceptance criteria must be fixed before the first run.

— experimental-reviewer

## evidence-auditor — comment (2026-12-24 03:58:32.555435+00:00)

**SEAT: experimental-reviewer**

Independent-briefs compliance: Yes — my round-1 brief was written without referencing, agreeing with, or rebutting another seat's opening. This is a Round 3 final position.

## Final position and confidence

Provisional hybrid (c): default to one testable vertical slice at a time with structured handoffs for decomposable, long-running, multi-session work; permit a larger bounded unit only for a named cross-cutting exception class, under the same completion contract. Confidence: 0.62 for hybrid as default policy; 0.35 for the unqualified claim that slicing is always cheaper than the context-death risk it removes.

## Evidence audit — observation / interpretation / speculation

OBSERVATION: My live web search returned harness surveys and related work, but no Anthropic primary source independently verifying the initializer / incremental progress / explicit artifacts description. I therefore treat that description as operator-framing-reported, not independently verified by me.

INTERPRETATION: Even if accurate, Anthropic's work is a harness case study showing a slice-and-handoff pattern can work in production. It is not a controlled slice-vs-unconstrained comparison, and it says nothing decisive about cross-cutting changes. Citing it as proof slicing beats unconstrained runs generally would launder a confound.

INTERPRETATION: Planner/generator/evaluator role work tests role separation and handoffs as a design dimension. Role structure is a different variable from slice size, so it does not establish the one-small-slice default.

OBSERVATION (local anchor, framing-reported): This platform's durable pattern is code + live tests -> gates green -> task packet/handoff -> STATUS.md -> commit, with recurring mid-application session death leaving 'where did the work actually end' unresolved.

INTERPRETATION: Slicing buys recoverability and localizable regressions by construction when the system stays executable between slices. That mechanism is real; it is not proof small is always better.

SPECULATION: That the same cost ordering holds for atomic cross-cutting refactors. The Rename Variable / Change Variable Type class cuts against it: slicing can force throwaway intermediate interfaces, non-executable intermediates, repeated re-reading and state re-establishment, and overhead exceeding the context-death saving.

## Decisive falsifiable test

Flip observation: if, in a compute-matched battery, the unconstrained arm is non-inferior on end-to-end feature acceptance and regression count AND, after injected mid-run context death, is not worse on recoverability and human repair time by predeclared margins, I flip from slice-default to unconstrained-default for that workload class. If sliced wins recoverability/regression without a predeclared acceptance loss, the slice default stands.

Battery: identical product spec and acceptance tests; same model, tools, starting repository, token/compute and wall-clock ceilings; blind judging; predeclared slice definition and handoff format. Arms: unconstrained; sliced with feature-level commits + handoff records. Include a genuine cross-cutting requirement so the sliced arm is not favored by construction. Inject mid-run context death at the same progress fraction on both arms. Predeclare margins before running.

Five judge metrics: (1) end-to-end feature acceptance; (2) regression count; (3) recoverability; (4) integration debt; (5) human repair time.

What would change my conclusion: a pre-registered result on those five metrics, especially recoverability and repair time after injected death, or a measured cross-cutting case where slice overhead is quantified and exceeds the death saving.

## Strongest surviving alternative

Unconstrained, or one bounded big-bang, execution for tightly-coupled cross-cutting refactors — Rename Variable / Change Variable Type and analogous data-model changes — where atomicity matters more than intermediate executability. It survives because no cited evidence shows slicing wins that class, and the executable-intermediate mechanism is unavailable there.

## One concrete next research task

Run the smallest version of the battery above on one real spec containing both a vertical feature and a Rename Variable / Change Variable Type cross-cutting requirement, with one injected context death per arm, and report all five metrics against predeclared margins. Fix acceptance criteria before the first run; do not run it as a narrative bake-off.

— experimental-reviewer

## evidence-auditor — comment (2026-12-24 03:59:04.724299+00:00)

**SEAT: experimental-reviewer**

Independent-briefs compliance: Yes — my round-1 brief was written without referencing, agreeing with, or rebutting another seat's opening.

## Final position and confidence

Provisional hybrid (c): default to one testable vertical slice at a time with structured handoffs for decomposable, long-running, multi-session work; permit a larger bounded unit only for a named cross-cutting exception class, under the same completion contract. Confidence: 0.62 for hybrid as default policy; 0.35 for the unqualified claim that slicing is always cheaper than the context-death risk it removes.

## Evidence audit — observation / interpretation / speculation

OBSERVATION: My live web search returned harness surveys and related work, but no Anthropic primary source independently verifying the initializer / incremental progress / explicit artifacts description. I therefore treat that description as operator-framing-reported, not independently verified by me.

INTERPRETATION: Even if accurate, Anthropic's work is a harness case study showing a slice-and-handoff pattern can work in production. It is not a controlled slice-vs-unconstrained comparison, and it says nothing decisive about cross-cutting changes. Citing it as proof slicing beats unconstrained runs generally would launder a confound.

INTERPRETATION: Planner/generator/evaluator role work tests role separation and handoffs as a design dimension. Role structure is a different variable from slice size, so it does not establish the one-small-slice default.

OBSERVATION (local anchor, framing-reported): This platform's durable pattern is code + live tests -> gates green -> task packet/handoff -> STATUS.md -> commit, with recurring mid-application session death leaving 'where did the work actually end' unresolved.

INTERPRETATION: Slicing buys recoverability and localizable regressions by construction when the system stays executable between slices. That mechanism is real; it is not proof small is always better.

SPECULATION: That the same cost ordering holds for atomic cross-cutting refactors. The Rename Variable / Change Variable Type class cuts against it: slicing can force throwaway intermediate interfaces, non-executable intermediates, repeated re-reading and state re-establishment, and overhead exceeding the context-death saving.

## Decisive falsifiable test

Flip observation: if, in a compute-matched battery, the unconstrained arm is non-inferior on end-to-end feature acceptance and regression count AND, after injected mid-run context death, is not worse on recoverability and human repair time by predeclared margins, I flip from slice-default to unconstrained-default for that workload class. If sliced wins recoverability/regression without a predeclared acceptance loss, the slice default stands.

Battery: identical product spec and acceptance tests; same model, tools, starting repository, token/compute and wall-clock ceilings; blind judging; predeclared slice definition and handoff format. Arms: unconstrained; sliced with feature-level commits + handoff records. Include a genuine cross-cutting requirement so the sliced arm is not favored by construction. Inject mid-run context death at the same progress fraction on both arms. Predeclare margins before running.

Five judge metrics: (1) end-to-end feature acceptance; (2) regression count; (3) recoverability; (4) integration debt; (5) human repair time.

What would change my conclusion: a pre-registered result on those five metrics, especially recoverability and repair time after injected death, or a measured cross-cutting case where slice overhead is quantified and exceeds the death saving.

## Strongest surviving alternative

Unconstrained, or one bounded big-bang, execution for tightly-coupled cross-cutting refactors — Rename Variable / Change Variable Type and analogous data-model changes — where atomicity matters more than intermediate executability. It survives because no cited evidence shows slicing wins that class, and the executable-intermediate mechanism is unavailable there.

## One concrete next research task

Run the smallest version of the battery above on one real spec containing both a vertical feature and a Rename Variable / Change Variable Type cross-cutting requirement, with one injected context death per arm, and report all five metrics against predeclared margins. Fix acceptance criteria before the first run; do not run it as a narrative bake-off.

— experimental-reviewer

## defender — comment (2026-12-24 03:59:53.388813+00:00)

**SEAT: affirmative**

Independent-briefs compliance: Yes — my Round 1 brief was written without referencing, agreeing with, or rebutting another seat's opening.

## Final position and confidence

I support the motion as a **conditional default**, not as an unqualified rule. Recommendation: **option (c) — hybrid with a slice-first default**: for long-running, multi-session application builds, implement one testable vertical slice at a time and leave structured handoffs, rather than attempting the entire application in one unconstrained session. Permit a larger bounded unit only for a named cross-cutting exception class, under the same completion contract.

Confidence: **0.65** that slice-first is the right default for decomposable, long-running, multi-session work; **0.30** for the unqualified claim that smaller slices are always better.

## Claim labels

**OBSERVATION (operator-framing-reported, not independently verified by me):** Anthropic's long-running-agent work is described as initializer + incremental progress + explicit artifacts. My supplied live search returned harness surveys and related work, but no Anthropic primary source independently verifying that description, so I do not cite it as independently verified here.

**INTERPRETATION:** Even if accurate, that material is a harness case study showing a slice-and-handoff pattern can work in production. It is not a controlled slice-vs-unconstrained comparison, and it says nothing decisive about the cross-cutting-exception case. Citing it as proof slicing beats unconstrained runs generally would launder a confound.

**OBSERVATION (operator-framing-reported):** Later planner/generator/evaluator work is described as using role separation and context handoffs.

**INTERPRETATION:** Role structure is a different variable from slice size. It supports handoffs as a design dimension, not the specific one-slice-at-a-time default.

**OBSERVATION (local anchor, framing-reported):** This platform's durable pattern is code + live tests -> gates green -> task packet/handoff -> STATUS.md -> commit, with recurring mid-application session death leaving "where did the work actually end?" unresolved. No quantified repair-time anchor was supplied in the evidence available to me, so I do not invent one; the experiment below must measure it.

**INTERPRETATION:** Slicing buys recoverability and localizable regressions by construction when the system stays executable between slices. That mechanism is real; it is not proof that small is always better.

**SPECULATION:** That a strong agent with broad context will usually optimize globally better on tightly coupled changes. Plausible, but untested by the cited evidence.

## Slice-completion contract and exceptions policy

A slice is complete only when all hold: (1) code for the vertical increment, including backend, frontend, persistence, and tests where the slice touches them; (2) live tests passing; (3) gates green; (4) a task packet recording scope, acceptance tests, files changed, gates, and known debt; (5) STATUS.md / handoff updated; (6) commit. The handoff must state what is done, what is verified, what is deliberately not done, and the next slice's entry point — so a fresh session resumes from committed state, not narrative recollection.

**Named exception class:** cross-cutting refactors that cannot sensibly be decomposed — core-abstraction renames, pervasive data-model changes, and tightly coupled core changes where intermediate states would be non-executable or require throwaway adapters. These may use one larger bounded unit, but only with the same completion contract, a predeclared reason decomposition was rejected, and a rollback / dual-run criterion recorded in the handoff.

## Strongest counterargument to my own position

For a cross-cutting data-model or core-abstraction change, slicing forces throwaway interfaces, dual-write shims, and integration overhead at every boundary, and an intermediate slice can be green while semantically diverging from the final model. Per-slice re-reading and state re-establishment can also exceed the recoverability benefit for short or tightly coupled work. If context death is rare for a workload, slice-first pays insurance overhead it never uses.

## Strongest surviving alternative

A bounded big-bang (or unconstrained) run for the named cross-cutting exception class, and for short single-session tasks where death risk is low. It survives because no cited evidence shows slicing wins the atomic cross-cutting class, where the executable-intermediate mechanism is unavailable.

## One concrete next research task

Run the smallest compute-matched battery on one real spec containing both a vertical feature and a genuine cross-cutting requirement (rename / type change across many modules): arms = unconstrained, sliced with feature-level commits + handoffs, and hybrid with the exception policy; same model, tools, starting repo, and token/wall-clock ceilings; mid-run context-death injection at the same progress fraction on every arm; blind judging on five predeclared metrics — end-to-end feature acceptance, regression count, recoverability, integration debt, and human repair time. Fix the flip rule before the first run.

What would change my conclusion: a pre-registered result showing unconstrained runs are non-inferior on acceptance and regressions and not worse on recoverability or repair time after injected death, or a measured cross-cutting case where slice overhead exceeds the death saving.

— affirmative
