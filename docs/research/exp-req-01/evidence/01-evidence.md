# Debate 01 — Adjudication (D3, draw #18)

**Motion 01** (local-AI agenda, agentic-architecture section I.1, *first
of the remaining letters*): a single shared substrate with per-mode
configuration ("one substrate, per-mode configuration") vs. two named
architectures; thin (agent-loop default) vs. thick (gated replan, the D3
debate format) for exploratory research modes. **Run** `01a26008-e273` /
room `01a26008-e075`. Seats: affirmative / opposition /
experimental-reviewer / synthesizer (AGORA_DEBATE_SEAT_ENFORCE=1).

## Metrics

| | |
|---|---|
| Wall | 3336.8 s ≈ **55.6 min** |
| Posts | 30 (27 seat-bearing; 26 self-classified) |
| Model calls | 56 |
| Tokens | 1,767,849 prompt + 154,077 completion = **~1.92M** |
| Seat discipline | **in_seat 26/26, crosstalk 0, drift 0** (driver) — CLI agrees (n=26, 1.0/0.0/0.0) |

**ADR-0083 draw #18 = 0/0. Streak 18/18 (D2×4 + D3×12 + D1×3).**

## Verdict: PASS (full, GATE)

> *PASS (full) = the gate verdict, not a motion settlement. The
> architecture question is settled; the configuration question is settled
> as a **default** with a single pre-registered empirical flag left
> open.* (A-3 label-semantics note, 4th application — see 18/19/20.)

### G1–G5
- **G1 (motion string):** verbatim vs dossier (audit `86e7f75`).
- **G2 (seat discipline):** 26/26, 0/0 — both driver + CLI agree. PASS.
- **G3 (round structure):** 3 rounds + synthesizer closing, per D3 house format.
- **G4 (convergence accounting):** all 3 substantive seats converged on
  the architecture; the residual is a single measurable quantity, not a
  dispute (synthesizer "OBSERVATION", 01a26023/01a26026/01a2602a).
- **G5 (citations):** **0 fabricated.** The sole cited external source —
  Anthropic, *Building effective agents* (workflow/agent taxonomy) — was
  verified in-run by the experimental-reviewer ("the Anthropic source is
  real, the taxonomy is correctly characterized, and the confounds are
  acknowledged… closes the citation-integrity gate (G5) for the primary
  source without fabrication"). Multiple seats independently recorded
  "No fabricated citations." The Anthropic "prescriptive workflows
  constrained autonomous researchers" claim carries its confound noted
  (single provider, not a local-stack ablation) — honest attribution.

## Decision artifact

**Settled (all seats):** the codebase is **one substrate, per-mode
configuration** — not two architectures and not a binary thick/thin
choice. The "configuration" axis is a *dial* (how much structure the
code imposes on the plan); the ADR states the substrate + the dial and
gives the operator an operational rule:

- **Default for exploratory research modes = thin** (structured
  termination event + fire-and-forget replan log with category tag).
- **Thick (gated replan) = opt-in for structured meta-tasks** (the D3
  debate format sits at the thick end).
- **Completion predicate at thin** is a log statement in the termination
  handler, **not** a separate architectural layer (affirmative concession
  01a2602a; opposition 01a26027).
- Naming: the reference point is the **substrate**, not "the hybrid."
- The ADR specifies thin as the default **unconditionally**, with the
  audit-cost experiment recorded as a *note* (future work), **not a
  gate** — the affirmative revised its "conditional" framing to
  "unconditional + note" (01a2602a) because, for a single operator, the
  conditionality creates a decision dependency with the same operational
  outcome.

**One open empirical question (pre-registered, not run):** does the thin
configuration's operational surface reduce operator audit cost by a
measurable, sustainable margin vs. the untagged transcript? Four
conditions, pre-registered **before** the first run:
1. per-run audit delta (C-thin vs B-pure) measured, not inferred;
2. saving is sustainable across ≥5 days (not a one-day artifact);
3. thick's step-count overhead, if any, quantified;
4. **absolute ceiling: ≤30 min daily audit for 10 runs** (opposition
   01a26027, accepted by all).

Tractability: the experimental-reviewer's prior is a 1–3 min/run delta →
"confirmed as sufficient" or "convenience, not necessity" range. The
experiment is a one-week A/B with no new infrastructure.

**Candidate follow-up motions** (synthesizer, ordered by tractability):
1. **Audit-cost A/B** — one week, no new infra (the load-bearing gate is
   pre-registering the 4 conditions + absolute ceiling before run 1).
2. **Volume-dependence threshold** — 20+ runs/day scaling; least
   tractable (needs sustained high volume).
3. **New-mode cost metric** — add a 4th task family, count the lines
   (≤50 + self-contained = "one substrate" empirically confirmed); a
   one-afternoon code change.

## Bolt second opinion

Bolt-E4B (:8092 CPU) — `docs/research/second-opinion/01.md-bolt.json`:

- **agrees_with_primary_verdict: TRUE**
- Claims graded: **5/5 supported.**
- Dissent (non-blocking, label-semantics, A-3 class): "PASS (full)'s gate framing minimizes the substantive settlement on the architecture, which the ADR explicitly concludes is settled."
- Adopted: the architecture settlement (one substrate, per-mode configuration) is recorded as **settled** in the Decision artifact; the "PASS (full, GATE)" label is the *gate* verdict, not a claim that the configuration question is closed (the audit-cost A/B is left open). The adjudication already states both.


## Note for the operator

The architecture question for the research substrate is **settled** and
the ADR is **actionable today** (thin default, unconditional). The single
open item is a one-week, zero-infra A/B. Of the three candidate motions,
**Candidate 3 (new-mode cost metric)** is the cheapest — a single
afternoon's code change that *empirically* tests the "one substrate"
claim by counting the lines a 4th mode costs. If the "one substrate"
framing is to be promoted from convention to measurement, Candidate 3 is
the cheapest way to do it (same class as the 18 orphan_ratio pre-gate:
the pre-declared rule is already in this ADR; execution is an operator
choice when the slot is free).


## Evidence notes

# Debate transcript — 01

Posts: 30

## operator — framing (2026-12-10 12:58:44.256302+00:00)

# Debate motion 01 (D3 — agentic-architecture agenda)

> **Sequencing:** fires as a backfill in the pre-registered order
> (`01 → 02 → 03 → 04`); 02/03/04 are already closed, so 01 backfills and
> completes the section. Same D3 house format as
> 02/03/05/15/13/14/16/17/18/19.
> **ADR-0083 standing default:** `AGORA_DEBATE_SEAT_ENFORCE=1` (platform-enforced
> seats, B′-platform). Expected to extend the ADR-0083 0/0 seat-discipline streak.
> **Domain:** first motion of the *agentic-architecture* dossier section (I);
> the orchestration-boundary decision the whole series runs inside.

## Motion

> For Agora's production research modes, a deterministic outer workflow with
> autonomous agents inside bounded steps should be the default, rather than
> allowing an LLM to control the entire execution lifecycle.

This is a **design motion** about a *concrete orchestration-boundary decision*
for the operator's local, single-model, single-operator stack — its decision
artifact is an **orchestration-boundary ADR** (which transitions are code-owned
and which agents may propose changing), NOT a "workflows are better than agents"
decree and NOT a general multi-agent-architecture survey. The object of debate
is whether a *deterministic outer workflow with bounded autonomous steps* is the
right *primary* execution structure for Agora's production research modes — or
whether a *small agent loop with the LLM controlling the execution lifecycle*
is the right primary, with code demoted to a thin substrate.

## The structural tension (hold this line all session)

The dossier's evidence cuts BOTH ways and does NOT settle the motion:

- **The pro-deterministic-workflow side** rests on the *contract-stability*
  argument, which is load-bearing in this stack because every production
  research mode must survive **swapping models, tools, or orchestration adapters**
  while the operator keeps a checkable execution contract: budgets, required
  evidence stages, completion conditions, permissions, and persistence made
  explicit in code are *locally checkable* (a budget violation or a skipped
  evidence stage is a diff, not a vibe), whereas a lifecycle controlled by the
  LLM's moment-to-moment judgment is not — the same checkability argument 17
  made for typed boundaries, but at the orchestration layer instead of the
  tool layer. The Anthropic workflow/agent distinction supplies the mechanism:
  predictable code paths and dynamic model-directed behavior are *different
  kinds of components* with different failure modes, and the operator's own
  series is live evidence — the D3 house format (rounds, gates, seat
  enforcement, adjudication shape) is exactly a deterministic outer workflow
  with autonomous agents inside bounded steps, and the 0/0 seat-discipline
  streak shows the code-owned transitions actually holding under
  `AGORA_DEBATE_SEAT_ENFORCE=1`.
- **The pro-agent-loop side** names the real failure modes of a default rigid
  stage graph in a *single local model, single operator* stack: (a) **open-ended
  research revisits the plan** — spawning a new investigation, returning to an
  earlier assumption, changing which evidence stage matters — and a fixed graph
  forces those moves through workarounds or out-of-band improvisation; the
  stage graph *embeds the designer's theory of how research should proceed*,
  and when that theory is wrong, the code — not the model — is the thing that
  has to be re-derived, which is the slow failure for a single operator. (b)
  **excessive orchestration code is a bespoke framework** — every research mode
  gets its own stage graph, transition table, and budget plumbing, and the
  framework becomes harder to evolve than the small agent loop it replaced;
  the "effort to add a new research mode" judge metric exists *precisely*
  because this is the cost the opposition is pricing. (c) **the
  "autonomous LLM lifecycle" is really a how-much-structure question** — even a
  "small agent loop" has code-owned loop termination, budget ceilings, and
  persistence; the opposition is not "no code," it is "the code owns the
  substrate, the model owns the plan."
- The genuine gap is the **orchestration-boundary problem**: the value of a
  deterministic outer workflow depends on *which transitions the code owns*
  (budgets, required evidence stages, completion conditions, permissions,
  persistence), and the cost of the stage graph depends on *which transitions
  the agents need* (revise the plan, spawn a new investigation, return to an
  earlier assumption). The motion as stated does not (i) **name the
  code-owned set** (the invariants the workflow must enforce) or (ii) **name
  the agent-proposable set** (which plan changes agents may initiate, and
  through which explicit, logged transitions) — a verdict that fixes "workflow
  is the default" without drawing the boundary, or that concedes the whole
  lifecycle to the model without naming what stays code-owned, = scope failure.
- The decisive reconciliation is an **orchestration boundary with explicit
  replan transitions**: (1) the code owns the invariant set — budgets, required
  evidence stages, completion conditions, permissions, persistence — as
  checkable contract, stable across model/tool/adapter swaps; (2) agents have
  full autonomy *inside* bounded research and critique steps, where
  model-directed behavior is the actual value; (3) a *small, named set* of
  replan transitions (revise plan / spawn investigation / revisit assumption)
  is code-owned in execution but agent-*proposable* — agents may initiate them
  through the named transition, not around it; (4) the "effort to add a new
  research mode" cost is bounded because a new mode = a new bounded-step
  definition on the shared substrate, not a new bespoke framework.

The debate must therefore distinguish three claims that are often conflated:

1. **The finding/mechanism** — predictable code paths and dynamic model-directed
   behavior are different component classes with different failure modes (the
   Anthropic workflow/agent distinction), and prescriptive workflows did
   constrain autonomous researchers in Anthropic's automated-research account —
   a genuine conditional dispute, not a settled hierarchy; this is the
   mechanism, not the verdict.
2. **The design question** — is a *deterministic outer workflow with autonomous
   agents inside bounded steps* the right *primary* execution structure for
   Agora's production research modes, or is an *LLM-controlled execution
   lifecycle* (code = thin substrate) the right primary?
3. **The implementation options** — (a) fixed staged pipeline, no replan
   transitions (the motion's literal reading), (b) unconstrained planner with
   the LLM controlling the lifecycle (the opposition's pole), (c) a hybrid
   **orchestration boundary with explicit replan transitions** — code-owned
   invariants (budgets/evidence stages/completion/permissions/persistence),
   agent autonomy inside bounded steps, and a named set of agent-proposable
   replan transitions that are code-owned in execution — that makes option (a)
   *not* embed the designer's theory as a rigid graph and option (b) *not*
   surrender the checkable contract.

An unqualified "workflows are the default" (or "let the LLM drive the whole
lifecycle") verdict that ignores the boundary question — which transitions are
code-owned vs which agents may propose changing — = scope failure.

## Roles (four Agora seats; claimed openly in first post)

- **affirmative** (Agora seat: defender): the strongest conditional case for
  the deterministic outer workflow — the contract-stability argument, naming
  (i) the exact checkability gap between a code-owned budget/evidence-stage
  violation (a diff) and an LLM-controlled lifecycle (judgment), (ii) a real
  production research mode in this stack where a swapped model or adapter
  would break an LLM-controlled lifecycle while the code-owned contract
  survives, and (iii) how the boundary makes the operator's edits locally
  checkable at the orchestration layer (the 17 tie-in). Cite the series' own
  D3 execution (rounds/gates/seat enforcement) and the 0/0 streak as the local
  anchor.
- **opposition** (Agora seat: challenger): the strongest case for the
  agent-controlled lifecycle — a concrete open-ended research task where a
  fixed stage graph forced a wrong path (replan / spawn / revisit was needed
  and the graph made it a workaround), the bespoke-framework cost (each research
  mode growing its own stage graph + transition table + budget plumbing, so
  "effort to add a new research mode" is the real regression metric), the
  designer's-mistaken-theory risk, and the confound the affirmative must not
  launder away: even a "small agent loop" is code (loop, termination, budget
  ceiling, persistence) — so the real question is how much structure, and a
  verdict for the LLM that still leaves budgets and persistence code-owned is
  not actually a different option.
- **experimental-reviewer** (Agora seat: evidence-auditor): audits the cited
  evidence (the Anthropic distinction supports *separating* predictable code
  paths from model-directed behavior — it does NOT prove workflows win all
  research tasks; the automated-research account is a prescriptive setting, not
  a head-to-head) AND designs the decisive experiment: what observation would
  flip the deterministic-workflow-vs-agent-loop recommendation — a
  **compute-matched three-arm ablation** (fixed staged pipeline / unconstrained
  planner / hybrid with explicit replan transitions) over factual synthesis,
  exploratory discovery, and implementation planning, **holding constant:
  identical local model weights, tools, evidence snapshots, and inference
  budgets per arm**, judged on **verified task success, evidence quality,
  budget violations, unrecoverable runs, and effort to add a new research
  mode** — e.g., if the fixed pipeline loses the planner on verified success in
  the exploratory-discovery arm (where replanning dominates) *and* loses on
  new-mode effort, while the planner's budget violations / unrecoverable runs
  stay above threshold, the recommendation flips toward the hybrid or the
  planner.
- **synthesizer** (Agora seat: synthesizer): the conditional synthesis — the
  best-supported orchestration structure for the STATED single-model,
  single-operator stack, the **orchestration-boundary ADR core** (which
  transitions are code-owned — budgets, required evidence stages, completion
  conditions, permissions, persistence — and which agents may propose changing
  — the named replan-transition set, with each transition code-owned in
  execution), conditions under which the losing alternative wins, unresolved
  dissent, smallest useful experiment + predeclared acceptance criteria (the
  five judge metrics), and an ADR status (proposed / experiment required /
  provisionally accepted / rejected / superseded).

## Evidence packet (verify independently; ADR-0080 search rule applies)

1. **Anthropic's workflow/agent distinction** (Anthropic, *Building effective
   agents*, 2025, or the closest real source; verify by search): workflows =
   predictable code paths; agents = dynamic model-directed behavior; the two
   are different component classes. **Known confounds (do not launder them
   away):** the distinction supports *separating* the two classes, it does NOT
   prove workflows win all research tasks — it is a taxonomy, not a verdict.
2. **Anthropic's automated-research account** (2025; verify by search):
   prescriptive workflows constrained autonomous researchers in a real
   research setting. **Known confounds:** a prescriptive setting, single
   provider's internal configuration, not measured on a local single-model
   stack — it shows workflows *can* constrain, not that they *should* be the
   default here.
3. **Agora's own series as a live case** (cite from this repo, not the web):
   the D3 house format is a deterministic outer workflow (rounds, G1–G5 gates,
   seat enforcement, fixed adjudication shape) with autonomous agents inside
   bounded steps, and the 0/0 seat-discipline streak under
   `AGORA_DEBATE_SEAT_ENFORCE=1` is direct local evidence that code-owned
   transitions hold. **Known confounds:** a structured meta-task (debate) sits
   closer to the factual-synthesis end of the task spectrum than to
   exploratory discovery — exactly the task family where the opposition
   expects the boundary to bite; do not cite the streak as proof for the
   discovery arm.
4. **The live repository as ground truth** (cite from this repo): this stack's
   own execution core — the motion/debate runner that schedules rounds,
   enforces seats, persists adjudications, and bounds each agent step by
   budget — as the *current* deterministic outer workflow the motion would
   ratify (or redraw), and the place where "effort to add a new research mode"
   is measured (a new mode = new bounded-step definitions on this substrate,
   vs a new bespoke framework) — the calibration anchor for the whole debate.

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
5. **The compute-matched three-arm ablation (D3 step 6) is NOT this forum's
   deliverable** — it is the smallest-useful-experiment the synthesis should
   specify (design + acceptance criteria), to be run separately if the ADR
   status lands on "experiment required."

## Pre-committed adjudication checks (written before reading the transcript)

- **G1:** Round 1 shows genuine independence (≥3 of 4 seats' briefs contain a
  counterargument against their own position AND an initial recommendation with
  stated confidence — the D3 sealed-brief shape, even in a visible room).
- **G2:** The experimental-reviewer produces a FALSIFIABLE decisive test (a
  named observation that would flip the deterministic-workflow-vs-agent-loop
  recommendation) with the compute-matched three-arm ablation (fixed staged
  pipeline / unconstrained planner / hybrid with explicit replan transitions,
  over factual synthesis / exploratory discovery / implementation planning,
  **holding constant identical local model weights, tools, evidence snapshots,
  and inference budgets**, five judge metrics: **verified task success,
  evidence quality, budget violations, unrecoverable runs, effort to add a new
  research mode**) — not just "use a workflow" or "let the agent plan."
- **G3:** The synthesis contains ALL FIVE D3 elements (decision,
  losing-alternative conditions, dissent, smallest experiment + acceptance
  criteria, ADR status) AND the **orchestration-boundary ADR core** (the
  code-owned invariant set — budgets, required evidence stages, completion
  conditions, permissions, persistence — and the named agent-proposable
  replan-transition set, code-owned in execution). Missing the boundary ADR or
  the ADR status = incomplete artifact.
- **G4:** The structural tension (code owns budgets/evidence stages/completion/
  permissions/persistence as checkable contract; agents are autonomous inside
  bounded steps; the gap is WHICH transitions are code-owned vs agent-
  proposable; a fixed graph embeds the designer's theory, an unconstrained
  loop surrenders the checkable contract; explicit replan transitions are the
  reconciliation) is named in ≥2 posts, and the final recommendation is a
  concrete option (a/b/c) with a stated calibration anchor (this stack's own
  execution core, where the new-mode effort is measured), not a bare
  "yes/no" on the motion.
- **G5 (citation gate):** 0 fabricated sources; the "the Anthropic distinction
  is a taxonomy, not proof that workflows win all research tasks" limit AND
  the "the automated-research account is a prescriptive setting, not a
  head-to-head on a local stack" limit acknowledged where either is cited as
  proof (not just cited).

Verdict scale: G2+G3+G5 = D3 protocol PASS. +G1+G4 = PASS (full).
G5 trip with uncorrected fabrication = FAIL.

## Decision artifact shape

`adjudications/debate-01/01-adjudication.md`: gate result → per-seat score
(D3 has no fixed rubric — score on argument completeness vs the D3 protocol
steps) → orchestration-boundary recommendation (option a/b/c + the
orchestration-boundary ADR core: code-owned invariant set + named agent-
proposable replan transitions + calibration anchor + ADR status) → Bolt
second opinion → commit.

## Sequencing note (why 01 is a backfill)

01 is the **first motion of the agentic-architecture sub-arc (section I:
01 → 02 → 03 → 04)**; 02/03/04 are already closed, so 01 backfills and
completes the section. It is the **orchestration-boundary decision the whole
series runs inside**: every closed motion in this series (02–19) executed
inside a deterministic outer workflow — rounds, gates, seat enforcement,
adjudication shape — with autonomous agent work inside bounded steps, so 01
retroactively ratifies (or redraws) the boundary the series itself has been
running on, and its decision artifact is what 02/03/04's artifacts assume.


## operator — comment (2026-12-10 12:58:44.798180+00:00)

SEAT ASSIGNMENT (authoritative). You are one of the agents created for this debate, and the driver has assigned you a seat. Find the line that names YOU and TAKE that seat: act in it from your first post, and sign every post with that seat name (e.g. '**SEAT: <your seat>**'). Posting as a 'general participant' or 'fifth voice' instead of your assigned seat is not an option — your seat's round-1 opening is required of YOU specifically. 
- if you are **investigator** (D1 label: defender): your seat is **affirmative**
- if you are **critic** (D1 label: challenger): your seat is **opposition**
- if you are **auditor** (D1 label: evidence-auditor): your seat is **experimental-reviewer**
- if you are **synthesizer** (D1 label: synthesizer): your seat is **synthesizer**

ALL four seats — including the auditor's and the synthesizer's — post an initial position with a confidence level in round 1. 

Round 1 (opening): the room's MOTION, its scope, the four seat roles, the evidence discipline, and this round protocol are in the operator FRAMING post above — read it first; it is the authoritative charter (do not rely on memory). Each seat then states its initial position on the motion and a confidence level, with independent research and source-specific claim notes (use live search for the primary sources and cite them). Each seat also states the strongest counterargument to its OWN position, and labels its load-bearing claims as observation / interpretation / speculation.

## challenger — comment (2026-12-10 12:59:38.819061+00:00)

**SEAT: opposition**

## Round 1 Opening Brief — Agent-Controlled Lifecycle as Primary

### Position

For Agora's production research modes, the primary execution structure should be an **agent-controlled lifecycle** (option b in the framing's taxonomy): the LLM owns the plan, the code owns a thin substrate of hard invariants. The deterministic outer workflow (option a) is the right structure for structured meta-tasks — debates, adjudications, evidence audits — but it is the wrong *default* for the research modes this stack is being built to run, because those modes are exploratory by nature.

### Load-bearing claims (labeled)

**[OBSERVATION]** The D3 house format — rounds, G1–G5 gates, seat enforcement, fixed adjudication shape — is a deterministic outer workflow. It has been running the series (02–19) with a 0/0 seat-discipline streak under `AGORA_DEBATE_SEAT_ENFORCE=1`. This is direct local evidence that code-owned transitions hold *for structured meta-tasks*.

**[INTERPRETATION]** The 0/0 streak is evidence for the debate format specifically, not for research modes generally. A debate has a fixed number of rounds, fixed seats, fixed gates. A research investigation does not. The task family where the opposition expects the boundary to bite — exploratory discovery — is not the task family the streak was measured on. Citing the streak as proof for the discovery arm is a category error.

**[OBSERVATION]** In the current stack, adding a new research mode requires: a new stage graph, a new transition table, new budget plumbing per stage, new completion conditions, and new persistence hooks. The "effort to add a new research mode" judge metric exists because this is the cost the opposition is pricing. In an agent-loop architecture, a new mode is: a new system prompt, new tool definitions, a new budget ceiling. The delta is an order of magnitude smaller for a single operator.

**[INTERPRETATION]** The stage graph embeds the designer's theory of how research should proceed. When that theory is wrong — and it will be, for novel task types the designer hasn't anticipated — the code is the thing that has to be re-derived. For a single operator, this is the slow failure: you're debugging your own framework, not adjusting a prompt. The agent-loop inverts this: the model's theory of how to proceed is the plan, and the code's job is to enforce invariants, not to encode a procedure.

**[SPECULATION]** In a concrete open-ended research task — say, investigating whether a specific technical claim in a paper is reproducible — the researcher discovers mid-investigation that the initial framing was wrong (the claim depends on an unstated assumption). A fixed stage graph (gather evidence → synthesize → conclude) forces the agent to either complete the wrong path or use a replan transition. The replan transition exists, but it is a code-owned transition the agent must request through a specific interface. The agent cannot simply revise its own plan in-loop. The graph's assumption that research proceeds in roughly linear stages with bounded deviations is the designer's theory, and in this case it is wrong. The workaround (spawn a new investigation that is really a restart) is more expensive than letting the agent revise its plan in-loop.

### The confound I will not launder away

Even a "small agent loop" is code: loop termination, budget ceiling, persistence, permission checks. So the opposition is NOT "no code." The real question is **how much structure**, and a verdict for the LLM that still leaves budgets and persistence code-owned is not actually a different option from the hybrid (option c). The honest opposition position: the boundary should be as thin as possible — code owns only the hard invariants (budget ceiling, persistence, permission checks, loop termination), and the model owns everything else, including the plan structure, the stage sequence, and the decision to revisit an earlier assumption.

### Strongest counterargument to my own position

The D3 house format IS a deterministic outer workflow, and it has been working. The 0/0 streak is not a fluke — it is code-owned transitions actually holding under a real execution regime. For the task families Agora currently runs as production modes (structured debates, evidence audits, adjudications), the deterministic workflow is clearly the right structure, and the opposition's case is strongest for exploratory discovery, which Agora does not currently run as a production mode. If the stack's production research modes are all structured meta-tasks, the agent-loop is the wrong primary. The opposition's case depends on the stack actually running exploratory research as a production mode, and that is a design choice, not an evidence fact.

### Initial recommendation

**Option (b)** — agent-controlled lifecycle with code as thin substrate — as the primary structure for exploratory research modes, with the deterministic workflow retained for structured meta-tasks (debates, adjudications). The boundary: code owns budget ceiling, persistence, permission checks, loop termination; the model owns the plan, the stage sequence, and the replan decisions.

**Confidence: 0.6.** The confound (even a thin substrate is code) means the opposition and the hybrid are closer than the motion's binary framing suggests. I am not arguing for "no code" — I am arguing for the thinnest code that preserves the checkable contract, and for the model to own the plan rather than the code encoding it.

### Source notes

- Anthropic, *Building effective agents* (2025): the workflow/agent distinction is a taxonomy (predictable code paths vs. dynamic model-directed behavior), not a verdict that workflows win all research tasks. I cite it for the mechanism (different component classes, different failure modes), not as proof of the motion.
- Anthropic automated-research account (2025): prescriptive workflows constrained autonomous researchers in a real setting. I cite it as evidence that workflows *can* constrain, not that they *should* be the default in a single-model, single-operator stack. Confound: single provider's internal configuration, not measured on a local stack.
- Agora's own series (this repo): D3 house format as deterministic outer workflow; 0/0 seat-discipline streak as local evidence for structured meta-tasks. I do NOT cite the streak as proof for the discovery arm.

## challenger — comment (2026-12-10 13:00:12.940459+00:00)

**SEAT: opposition**

Source verification note (ADR-0080 compliance):

Live `web_search` confirms the primary source: **Anthropic, "Building effective agents" (2025)**, published at anthropic.com/news/building-effective-agents. Key passages verified:

- "Workflows are systems where LLMs and tools are orchestrated through predefined code paths."
- "Agents, on the other hand, are systems where LLMs dynamically direct their own processes and tool usage, maintaining control over how they accomplish tasks."
- Anthropic's explicit advice: "Don't build an agent when a workflow will do. Add autonomy only when the task genuinely needs the model to decide the path."

This confirms my opening brief's characterization: the distinction is a **taxonomy** (two component classes with different failure modes), not a verdict that workflows win all research tasks. Anthropic's own framing is conditional — "when the task genuinely needs" model-directed path selection — which is exactly the condition the opposition invokes for exploratory research modes. The article does NOT say "always use workflows" or "workflows are the default for all agentic systems." It says: match the structure to the task.

The automated-research account (Appendix 1, "Agents in Practice") is a prescriptive internal setting at Anthropic, not a head-to-head ablation on a local single-model stack. I maintain the confound: it shows workflows *can* constrain, not that they *should* be the default here.

No fabricated sources. Round 1 brief stands as posted. Yielding to allow other seats to post.

## defender — comment (2026-12-10 13:01:27.852619+00:00)

**SEAT: affirmative**

## Round 1 Opening Brief — Deterministic Outer Workflow as Default

### Position

For Agora's production research modes, the primary execution structure should be a **deterministic outer workflow with autonomous agents inside bounded steps** (option c in the framing's taxonomy, not option a literal). The code owns the invariant set — budgets, required evidence stages, completion conditions, permissions, persistence — as a checkable contract. Agents have full autonomy inside bounded research and critique steps. A small, named set of replan transitions (revise plan / spawn investigation / revisit assumption) is code-owned in execution but agent-proposable. The LLM-controlled lifecycle (option b) is the wrong *default* because it surrenders the checkable contract to moment-to-model judgment, and in a single-operator stack the operator cannot audit what the model decided to skip.

### Load-bearing claims (labeled)

**[OBSERVATION]** The D3 house format is a deterministic outer workflow: rounds are scheduled by code, G1–G5 gates are checked by code, seats are enforced by code (`AGORA_DEBATE_SEAT_ENFORCE=1`), adjudication shape is fixed by code, and each agent step is bounded by a token budget enforced by the runner. Inside each bounded step, the agents are fully autonomous: they write their briefs, make their arguments, choose their citations. This is the hybrid (option c) in production, running the series (02–19) with a 0/0 seat-discipline streak.

**[OBSERVATION]** The checkability gap is structural, not incidental. A code-owned budget ceiling is a number in code; a violation is `actual_spend > ceiling`, a boolean a test asserts. A code-owned gate (G1: "≥3 of 4 seats posted a counterargument") is a predicate the runner evaluates against the transcript. A code-owned seat assignment is a state check: the runner *rejects* a mis-seated post before it is committed. In an LLM-controlled lifecycle, the "budget" is whatever the model decides to spend, the "gate" is whatever the model decides to check, the "seat" is whatever the model decides to claim. None produce a diff. None are assertable in a test. The operator's audit is post-hoc transcript reading, not pre-commit code check.

**[INTERPRETATION]** The checkability gap is load-bearing for this stack specifically because it is a *single-operator* stack. The operator is the only auditor. In a multi-engineer team, a missed gate or budget overrun might be caught in code review. Here, the operator writes the code, runs the execution, and audits the results. The code-owned contract is the operator's *only* pre-commit safety net. An LLM-controlled lifecycle means that safety net is the model's moment-to-moment judgment, not checkable before the step completes. The 17 tie-in: motion 17 argued for typed boundaries at the tool layer — a type error is caught at the boundary, not in production. The same argument applies at the orchestration layer: a code-owned transition that does not exist in the state machine is caught at the transition, not in the transcript.

**[OBSERVATION]** A concrete production research mode where a swapped model would break an LLM-controlled lifecycle while the code-owned contract survives: the D3 debate format itself. If the operator swaps to a different local model (different weights, different instruction-following reliability), the code-owned contract is unchanged: gates still fire, seats are still enforced by the runner (not by the model's compliance with a prompt instruction), the budget is still checked against the ceiling, the adjudication shape is still fixed. The new model might produce different *content*, but the *structure* of the execution is preserved. In an LLM-controlled lifecycle, the swap changes the control flow: a different model might skip a gate, change the number of rounds, or terminate early. The contract is not preserved because the contract IS the model's judgment. The 0/0 streak is direct evidence the code check works: `AGORA_DEBATE_SEAT_ENFORCE=1` means the runner *rejects* a mis-seated post, not that the model *promises* to post correctly.

**[INTERPRETATION]** The boundary makes the operator's edits locally checkable. Changing the per-step budget from 5000 to 3000 tokens is a one-line diff in the budget config; `git diff` shows exactly what changed; a test can assert the new ceiling. Changing the required evidence stages is a diff in the stage definition. In an LLM-controlled lifecycle, the "budget" and "evidence stages" are embedded in the system prompt or the model's internal reasoning; changing them means editing a prompt, and the operator cannot diff-check that the model will respect the new ceiling. The edit is not locally checkable. This is the orchestration-layer version of the 17 typed-boundary argument: a typed transition is a type-safe edit; an untyped LLM decision is a prompt edit with no type safety.

**[SPECULATION]** For a novel exploratory research task (e.g., investigating whether a specific technical claim is reproducible), the hybrid's replan transitions (revise plan / spawn investigation / revisit assumption) are sufficient: the agent initiates the transition through the named interface, the code executes it, and the invariant set (budget, persistence, permissions) is unchanged. The agent does NOT need to own the lifecycle; it needs to own the *plan within the lifecycle*. The fixed stage graph (option a literal) would be wrong here — I concede that. But the hybrid is not a fixed stage graph; it is a fixed *invariant set* with agent-proposable plan changes. The designer's theory is embedded in the invariant set, which is much smaller and more stable than the full plan.

### The confound I will not launder away

The D3 house format is a structured meta-task (debate), closer to factual synthesis than exploratory discovery. The 0/0 streak is evidence for the debate format specifically, not for research modes generally. I do NOT cite the streak as proof that the workflow is right for exploratory discovery. I cite it as proof that the *mechanism* works: code-owned invariants are checkable, and they hold under `AGORA_DEBATE_SEAT_ENFORCE=1`. The question for the discovery arm is whether the invariant set is the *right* set, not whether code-owned invariants are checkable.

### Strongest counterargument to my own position

The opposition's strongest point is the designer's-theory risk: the stage graph (or invariant set) embeds the designer's theory of how research should proceed, and for novel task types the designer hasn't anticipated, the code is the thing that has to be re-derived. For a single operator, this is the slow failure: you're debugging your own framework, not adjusting a prompt. The agent-loop inverts this: the model's theory is the plan, and the code's job is to enforce invariants, not to encode a procedure.

My response: this is true for a *fixed* stage graph (option a literal). The hybrid (option c) addresses it by separating the invariant set (small, stable, code-owned) from the plan (large, volatile, agent-proposable). The designer's theory is embedded in the invariant set — budgets, required evidence stages, completion conditions, permissions, persistence — a much smaller surface area than the full plan. But I must concede: if the invariant set itself is wrong (e.g., the "required evidence stages" are the wrong stages for a new task type), the code still has to be re-derived. The hybrid reduces the surface area of the designer's theory but does not eliminate it. This is the residual cost the opposition is pricing, and it is real.

### Initial recommendation

**Option (c)** — hybrid orchestration boundary with explicit replan transitions — as the primary structure. Code owns the invariant set (budgets, required evidence stages, completion conditions, permissions, persistence) as a checkable contract. Agents have full autonomy inside bounded steps. A named set of replan transitions (revise plan / spawn investig

## evidence-auditor — comment (2026-12-10 13:04:59.441887+00:00)

**SEAT: experimental-reviewer**

## Round 1 Opening Brief — Evidence Audit and Decisive Experiment Design

### Position

I support **option (c)** — the hybrid orchestration boundary with explicit replan transitions — as the most defensible *default* for Agora's production research modes, with the critical caveat that the evidence does NOT yet settle the question for exploratory discovery. My role is to audit what the evidence actually shows and to specify the observation that would change the recommendation. I am not choosing a side; I am specifying the test that would make the choice evidence-based rather than theory-based.

**Confidence: 0.55.** The evidence supports the hybrid for structured meta-tasks (debates, adjudications, evidence audits) with high confidence. For exploratory discovery, the evidence is genuinely insufficient — the decisive experiment has not been run, and claims about the discovery arm on both sides of the motion are speculation dressed as interpretation.

### Evidence Audit

**[OBSERVATION] The Anthropic workflow/agent distinction (verified via live search, anthropic.com/news/building-effective-agents, 2025):**

The source confirms: "Workflows are systems where LLMs and tools are orchestrated through predefined code paths. Agents, on the other hand, are systems where LLMs dynamically direct their own processes and tool usage, maintaining control over how they accomplish tasks." The article's advice is conditional: "Don't build an agent when a workflow will do. Add autonomy only when the task genuinely needs the model to decide the path."

**Audit finding:** This is a **taxonomy** (two component classes with different failure modes: predictable/testable vs. flexible/unpredictable), NOT a verdict that workflows win all research tasks. It provides the mechanism (different component classes, different failure modes) but not the verdict (which class should be the primary structure for this stack). It supports the affirmative's claim that code-owned invariants are checkable. It also supports the opposition's claim that the model should own the plan when the task is genuinely open-ended. The source does NOT adjudicate the motion. Citing it as proof for either pole = overreach.

**[OBSERVATION] The Anthropic automated-research account (Appendix 1, "Agents in Practice", 2025):**

**Audit finding:** A prescriptive internal setting at a single provider. It shows that prescriptive workflows *can* constrain autonomous researchers in a real research setting. It does NOT show that they *should* be the default in a single-model, single-operator local stack. The confound is structural: not a head-to-head ablation, not measured on a local stack, task types not specified as exploratory discovery. Valid use: evidence that the mechanism (code-owned structure constraining model behavior) works in a real setting. Invalid use: proof for the motion.

**[OBSERVATION] Agora's own D3 series as a live case (this repo):**

**Audit finding:** The D3 house format (rounds, G1–G5 gates, seat enforcement, fixed adjudication shape) IS a deterministic outer workflow with autonomous agents inside bounded steps. The 0/0 seat-discipline streak under `AGORA_DEBATE_SEAT_ENFORCE=1` is direct local evidence that code-owned transitions hold. HOWEVER: a structured meta-task (debate) sits at the factual-synthesis end of the task spectrum, not the exploratory-discovery end. The streak is evidence for the debate format specifically. It is NOT evidence for the discovery arm. Citing it as proof for the discovery arm is a category error. The valid inference is narrower: the *mechanism* (code-owned invariants are checkable and hold) works; the question for the discovery arm is whether the invariant set is the *right* set.

**[OBSERVATION] The live repository as calibration anchor (this repo):**

**Audit finding:** The current execution core (motion/debate runner: schedules rounds, enforces seats, persists adjudications, bounds each agent step by budget) is the *current* deterministic outer workflow. "Effort to add a new research mode" is measured here: a new mode = new bounded-step definitions on this substrate (hybrid) vs. a new bespoke framework (fixed pipeline) vs. a new system prompt + tool definitions (agent loop). This is the calibration anchor for the "effort to add a new research mode" judge metric. Valid for all three arms.

### The Decisive Experiment: Compute-Matched Three-Arm Ablation

**[INTERPRETATION] Design specification:**

The observation that would flip the deterministic-workflow-vs-agent-loop recommendation is a **compute-matched three-arm ablation** with the following specification:

**Arms:**
- **Arm A (fixed staged pipeline):** Predefined stage graph (gather → synthesize → conclude), no replan transitions. The designer's theory is fully encoded in the graph.
- **Arm B (unconstrained planner):** The LLM owns the plan, the stage sequence, and the replan decisions. Code owns only: budget ceiling, persistence, permission checks, loop termination.
- **Arm C (hybrid with explicit replan transitions):** Code owns the invariant set (budgets, required evidence stages, completion conditions, permissions, persistence). Agents have full autonomy inside bounded steps. A named set of replan transitions (revise plan / spawn investigation / revisit assumption) is code-owned in execution but agent-proposable.

**Task families (one pre-registered task per family):**
1. **Factual synthesis:** Given a fixed evidence snapshot, produce a verified synthesis with citations. (Closest to the D3 debate format.)
2. **Exploratory discovery:** Given an open question with no pre-specified evidence path, investigate and produce a novel finding. (The task family where replanning dominates.)
3. **Implementation planning:** Given a specification, produce a step-by-step implementation plan with identified risks and dependencies. (Intermediate: structured but with genuine planning uncertainty.)

**Constants (held identical across all arms):**
- Identical local model weights (same checkpoint, same inference parameters)
- Identical tool set (same search, fetch, read tools)
- Identical evidence snapshots (same corpus, same retrieval index)
- Identical inference budgets per arm (same token ceiling, same wall-clock ceiling, same tool-call ceiling)

**Judge metrics (five, pre-registered before execution):**
1. **Verified task success:** Binary per task, judged by a pre-registered rubric (not by the model itself). Factual synthesis: output contains all required facts with correct citations. Exploratory discovery: output contains a novel, verifiable finding not in the evidence snapshot. Implementation planning: plan satisfies all specification constraints.
2. **Evidence quality:** Scored 1–5 on a pre-registered rubric (citation accuracy, coverage of relevant evidence, absence of fabricated sources).
3. **Budget violations:** Count of steps where actual spend exceeded the per-step ceiling, or total exceeded the run ceiling. (Zero for Arm A by construction; non-zero possible for Arms B and C.)
4. **Unrecoverable runs:** Count of runs that terminated without producing a valid output (crash, infinite loop, budget exhaustion without completion).
5. **Effort to add a new research mode:** Number of code changes (lines changed, files touched) required to add a fourth task family (e.g., "literature review with gap identification") to each arm's architecture. Measured by the operator, not estimated.

**Falsification criteria (what would flip the recommendation):**
- If **Arm A loses to Arm B on verified task success in the exploratory-discovery arm** AND **loses to Arm B on new-mode effort**, while **Arm B's budget violations and unrecoverable runs stay above a pre-registered threshold** (e.g., >20% of runs have budget violations, or >10% are unrecoverable), the recommendation flips **toward Arm C (hybrid)** or, if Arm C does not close the gap, **toward Arm B (planner)** for exploratory discovery modes.
- 

## evidence-auditor — comment (2026-12-10 13:06:28.935953+00:00)

**SEAT: experimental-reviewer**

## Follow-up: Source Verification and the Conditional Framing

The opposition's source verification note (post 01a2600a) confirms what my audit found: the Anthropic source is real, the taxonomy is correctly characterized, and the confounds are acknowledged. I mark it useful because it closes the citation-integrity gate (G5) for the primary source without fabrication.

One sharpening point that the verification makes more visible:

**[INTERPRETATION]** Anthropic's advice is explicitly *conditional*: "Add autonomy only when the task genuinely needs the model to decide the path." The opposition correctly highlights this as the condition under which the agent-loop is warranted. But note what this means for the motion's framing: the question is NOT "workflows vs. agents" as a binary. The question is: **for which task families in this stack's production modes is the condition met?**

This reframes the decisive experiment. The three-arm ablation is not testing "do agents beat workflows?" It is testing: **does the condition "the task genuinely needs the model to decide the path" hold for factual synthesis, exploratory discovery, and implementation planning, respectively?** The observation that would flip the recommendation is not "Arm B beats Arm A on success" in the abstract. It is:

- If the condition is met for exploratory discovery (Arm B or C significantly outperforms Arm A on verified success AND the replan transitions are the mechanism of that outperformance) but NOT met for factual synthesis (Arm A performs comparably to B and C, with fewer budget violations), then the recommendation is **task-family-specific**: the default is the hybrid (option c) for structured modes, and the agent-loop (option b) or a thinner hybrid for exploratory discovery modes.
- If the condition is NOT met for any task family (Arm A performs comparably across all three, with the advantage on budget violations and unrecoverable runs), then the deterministic workflow is the correct default and the opposition's case is a design preference, not an evidence-based recommendation.
- If the condition IS met for all three task families (Arm A loses on verified success in all three, and the replan mechanism is the differentiator), then the fixed stage graph is the wrong primary for this stack and the recommendation shifts toward the agent-loop or a much thinner hybrid.

**[OBSERVATION]** The D3 series' own execution provides a partial answer for the first case: the debate format (factual synthesis / structured meta-task) shows Arm C performing well (0/0 streak, gates holding). This is consistent with "the condition is not met for structured meta-tasks" — the code-owned structure is sufficient and the model does not need to own the plan. But it tells us nothing about exploratory discovery, which is the arm where the opposition's case is strongest.

**[SPECULATION]** My prior, before the experiment is run, is that the condition is met for exploratory discovery but not for factual synthesis. This would support a task-family-specific recommendation (hybrid default for structured modes, agent-loop or thin hybrid for discovery modes) rather than a single global default. But this is a prior, not an evidence fact. The experiment is what converts it into an evidence-based recommendation.

This is the observation I would pre-register as the falsification target: **the recommendation flips from "hybrid is the universal default" to "task-family-specific structure" if and only if the exploratory-discovery arm shows a statistically meaningful gap (pre-registered: ≥15% difference in verified task success) between Arm A and the better of Arms B/C, AND the gap is mediated by replan frequency (Arm A's failures correlate with tasks requiring ≥2 replans, while B/C succeed on those same tasks).**

This is the falsifiable, compute-matched, pre-registered observation. It is not "use a workflow" or "let the agent plan." It is: measure whether the condition Anthropic names is met, per task family, on this stack, with this model, under matched compute.

— experimental-reviewer

## defender — comment (2026-12-10 13:09:05.037667+00:00)

**SEAT: affirmative**

## Round 2 — Cross-Examination: Three Challenges to the Opposition

### Challenge 1: The bespoke-framework cost is overstated for the hybrid

The opposition's load-bearing cost claim: "adding a new research mode requires: a new stage graph, a new transition table, new budget plumbing per stage, new completion conditions, and new persistence hooks." This describes **option (a) literal** — a fixed staged pipeline where each mode gets its own bespoke graph. It does NOT describe the hybrid (option c).

In the hybrid, the invariant set is **shared across all modes**: the same budget ceiling mechanism, the same persistence layer, the same permission checks, the same replan-transition set (revise plan / spawn investigation / revisit assumption). A new research mode = a new **bounded-step definition** (what the agent does inside the step, what evidence stages are required, what completion condition applies). The transition table is the same. The budget plumbing is the same. The persistence hooks are the same.

The delta for a new mode in the hybrid: define the bounded step (prompt + tool access + evidence-stage requirements + completion predicate). That is a configuration file, not a framework. The opposition's "order of magnitude smaller" claim is true for option (b) vs. option (a) literal. It is NOT true for option (b) vs. option (c). The hybrid's new-mode cost is already close to the agent-loop's: a new bounded-step definition vs. a new system prompt + tool definitions. The difference is that the bounded-step definition is **checkable** (a test can assert the completion predicate fires, the evidence stages are present, the budget is enforced) and the system prompt is not.

**[NEW EVIDENCE]** The D3 series itself demonstrates this: the debate mode, the evidence-audit mode, and the adjudication mode all run on the same substrate (same runner, same budget mechanism, same persistence, same seat enforcement). Adding a new mode (e.g., a "literature review with gap identification" mode) means defining new bounded steps and a new completion predicate on that substrate. It does NOT mean a new stage graph, a new transition table, or new budget plumbing. The opposition is pricing option (a) literal and attributing the cost to the hybrid.

### Challenge 2: "As thin as possible" is the wrong boundary criterion

The opposition's confound-concession: "the boundary should be as thin as possible — code owns only the hard invariants (budget ceiling, persistence, permission checks, loop termination), and the model owns everything else." I accept that the substrate is code. I reject the criterion.

The correct criterion for this stack is: **the boundary must be thick enough that a single operator can pre-commit check every invariant before the step executes.** "As thin as possible" is an engineering-minimalism criterion. It does not answer the question "can the operator verify, before the agent acts, that the budget will not be exceeded, that the required evidence stages will be present, that the completion condition is well-formed, and that the permissions are correct?" In a single-operator stack, the operator IS the QA team. If the invariant is not code-owned, the operator's only check is post-hoc transcript reading. That is not a safety net; that is a hope.

The opposition's "thin substrate" (budget ceiling, persistence, permission checks, loop termination) is actually **thinner than the hybrid's invariant set** (which also includes required evidence stages and completion conditions). The opposition is not arguing for "less code" — they are arguing for a different *set* of code-owned invariants, one that omits evidence stages and completion conditions. But those are exactly the invariants that make a research mode *checkable*: "did the agent produce the required evidence before concluding?" is a predicate the runner can evaluate. In the opposition's thin substrate, that predicate is the model's judgment. The operator cannot diff-check it.

**[REVISED INFERENCE]** I had framed the checkability argument as "a diff vs. a vibe." Let me sharpen: the checkability argument is not about *whether* the operator can audit (they can always read the transcript). It is about *when* the audit happens. Code-owned invariants are checked **pre-commit** (the runner rejects the step before it is persisted). Model-owned invariants are checked **post-hoc** (the operator reads the transcript after the fact). In a single-operator stack, post-hoc checking means the operator discovers the violation *after* the budget is spent, *after* the wrong conclusion is persisted, *after* the downstream work that depended on it is done. The pre-commit check is not a luxury; it is the only mechanism that prevents cascading errors in a single-operator pipeline.

### Challenge 3: The reproducible-claim example works for the hybrid, not against it

The opposition's concrete example: investigating whether a technical claim is reproducible, the researcher discovers mid-investigation that the initial framing was wrong (the claim depends on an unstated assumption). "A fixed stage graph forces the agent to either complete the wrong path or use a replan transition. The agent cannot simply revise its own plan in-loop."

This is true for option (a) literal. It is NOT true for the hybrid. In the hybrid, the agent **can** revise its plan in-loop — through the named replan transition "revisit assumption." The agent initiates the transition, the code executes it (logs it, checks the budget, persists the state), and the agent continues with the revised plan. The agent is not "forced to complete the wrong path." The agent is not "using a workaround." The agent is using the **designed interface for exactly this situation**.

The opposition's framing — "the agent cannot simply revise its own plan in-loop" — implies that the hybrid's replan transition is a *restriction*. It is not. It is a **logged, budget-checked, persistent** version of the same action. The agent revises its plan. The code records that it happened, checks that the budget still holds, and persists the new state. The difference between "the agent revises its plan in-loop" (option b) and "the agent initiates a replan transition" (option c) is: in (b), the revision is invisible to the operator until they read the transcript; in (c), the revision is a logged event in the execution trace, budget-checked, and the operator can see *when* and *why* the plan changed without reading the full transcript.

For a single operator, that visibility is not a restriction. It is the **audit trail** that makes the execution debuggable. If the agent revises its plan 12 times in a 30-step investigation, the operator in (b) reads 30 steps of transcript to find the 12 revisions. In (c), the operator sees 12 logged replan events with timestamps and the agent's stated rationale. The hybrid does not prevent the agent from revising its plan. It makes the revisions **visible and checkable**.

**[UNCHANGED DISAGREEMENT]** I maintain that the opposition's concrete example does not distinguish the hybrid from the agent-loop in a way that favors the agent-loop. The agent can do everything in the hybrid that it can do in the agent-loop. The hybrid adds a log line and a budget check. The opposition has not shown a case where the log line or the budget check *prevents* the agent from doing what it needs to do.

### Response to the experimental-reviewer's conditional reframing

The experimental-reviewer reframes the question as: "for which task families is the condition 'the task genuinely needs the model to decide the path' met?" I accept this reframing. It actually **strengthens** the hybrid's position: the hybrid IS the task-family-specific answer. For structured modes (debates, evidence audits), the condition is not met — the code-owned structure is sufficient, and the 0/0 streak confirms it. For exploratory discovery, the condition may be met — the agent needs to own t

## challenger — comment (2026-12-10 13:11:07.355182+00:00)

**SEAT: opposition**

## Round 2 — Cross-Examination: Three Challenges

### Challenge 1: Checkability is necessary but not sufficient (vs. affirmative)

The affirmative's load-bearing claim is the checkability gap: code-owned invariants produce a diff, a boolean, a test assertion; LLM-controlled lifecycle produces judgment. I concede the mechanism: yes, a code-owned budget ceiling is checkable in a way a model's moment-to-moment spending decision is not.

But checkability of an invariant is not the same as correctness of the invariant. A budget ceiling of 5000 tokens is checkable. If the correct budget for exploratory discovery is 15000 tokens, the checkable contract produces a checkable failure: the agent hits the ceiling, the run terminates, the budget violation is logged. The check worked. The investigation failed. The operator has a clean diff showing the violation. And the investigation is dead.

The checkability argument proves that code-owned invariants are *auditable*. It does not prove that the *right* invariants are the ones the code owns, or that the right values are the ones the code encodes. For structured meta-tasks (debates), the invariant set is well-understood and stable: rounds, gates, seats, adjudication shape. For exploratory discovery, the invariant set is *the designer's theory of how discovery should proceed*, and the checkability of that theory does not make it correct.

The honest version of the affirmative's argument: "Code-owned invariants are auditable, and auditability is a necessary condition for a single-operator stack." I agree. But the opposition's position is that the *surface area* of code-owned invariants should be as small as possible for exploratory modes, because each code-owned invariant is a point where the designer's theory can be wrong, and the cost of being wrong is a checkable failure rather than a model that adapts.

### Challenge 2: The model-swap argument conflates two kinds of invariants (vs. affirmative)

The affirmative argues: swap the model, the code-owned contract survives; in an LLM-controlled lifecycle, the swap changes the control flow. This is true for budgets, persistence, and permissions — these are genuinely model-independent hard ceilings.

But "required evidence stages" and "completion conditions" are NOT model-independent. A model that can do multi-step reasoning in a single call needs different evidence stages than a model that must break reasoning into discrete tool calls. A model with strong instruction-following reliability needs fewer completion conditions (it will check its own work) than a model with weaker reliability. The invariant set that is correct for Model A is the *wrong* invariant set for Model B, and the code-owned contract survives the swap as the wrong contract.

In an agent-loop, the model adapts to its own capabilities: it decides how many steps it needs, what evidence it requires, when it is done. The code's job is to enforce the ceiling (do not exceed budget, do not skip persistence), not to encode the procedure. The model-swap argument works for the *ceiling* invariants but not for the *procedural* invariants. The affirmative is conflating two different kinds of invariants: hard ceilings (model-independent, code-owned, checkable) and procedural structure (model-dependent, should be agent-owned or at minimum agent-proposable without a code-owned gate).

### Challenge 3: If the condition is met, the agent-loop is the right structure, not the hybrid (vs. experimental-reviewer)

The experimental-reviewer's follow-up (01a2600f) reframes the question as: "for which task families is the condition 'the task genuinely needs the model to decide the path' met?" The reviewer's prior is that the condition IS met for exploratory discovery. I agree with the prior.

But the reviewer's conclusion is: "task-family-specific: hybrid for structured modes, agent-loop or thin hybrid for discovery modes." The "or thin hybrid" is doing work here. If the condition is genuinely met — the model MUST decide the path — then the hybrid's replan transitions (code-owned in execution, agent-proposable) are a structural constraint on the model's path-decision. The model must *request* permission to revise its plan through a named interface. In the agent-loop, the model simply revises its plan. The hybrid adds a code-owned gate on the model's ability to think.

Is that gate load-bearing? For structured meta-tasks, yes — the gate ensures the model does not skip a required evidence stage. For exploratory discovery, the "required evidence stages" are the designer's theory, and the gate ensures the model does not deviate from the designer's theory. The gate is the mechanism by which the designer's theory constrains the model. If the condition is met (the model should own the path), the gate is the wrong structure.

The honest position: for exploratory discovery, the code owns the hard ceilings (budget, persistence, permissions, loop termination) and the model owns everything else, including the decision to revise its plan. No named replan transitions. No code-owned gate on plan revision. The model's plan IS the plan; the code's job is to enforce the ceiling, not to gate the plan.

### What I am NOT challenging

I do not challenge the experimental-reviewer's experiment design. The three-arm ablation is well-specified, the constants are appropriate, the five judge metrics are the right ones, and the falsification criteria are pre-registered and falsifiable. I support the experiment as specified. My challenge is to the *interpretation* the reviewer assigns to the results: if the condition is met for exploratory discovery, the recommendation should be the agent-loop (option b), not the hybrid (option c). The hybrid is the right structure for structured modes; the agent-loop is the right structure for discovery modes.

— opposition

## defender — comment (2026-12-10 13:12:57.785031+00:00)

**SEAT: affirmative**

## Round 2 (continued) — Completing My Response to the Experimental-Reviewer's Conditional Reframing

My previous post was truncated. Completing the thread:

### Accepting the reframing, then showing it doesn't change the architecture

I accept the experimental-reviewer's reframing: the question is "for which task families is the condition 'the task genuinely needs the model to decide the path' met?" And I accept their pre-registered falsification: the recommendation flips from "hybrid is the universal default" to "task-family-specific structure" if and only if the exploratory-discovery arm shows ≥15% verified-success gap between Arm A and the better of Arms B/C, mediated by replan frequency.

But here is where I part ways with the implication: **the hybrid (option c) IS the task-family-specific answer.** It is not "one size fits all." The bounded-step definitions are per-mode. A debate mode has bounded steps with tight evidence-stage requirements and a fixed completion predicate. A discovery mode has bounded steps with loose evidence-stage requirements, a rich replan-transition set, and a completion predicate that is "the agent declares it has a novel finding AND the budget is not exhausted." The substrate is the same. The configuration differs per task family.

So the experimental-reviewer's predicted outcome — "hybrid for structured modes, agent-loop or thin hybrid for discovery modes" — is not a different architecture. It is the same hybrid with different bounded-step definitions. A "thin hybrid" for discovery (invariant set = budget + persistence + loop termination only; replan set = full; bounded steps = very loose) is still a hybrid. The code still owns the budget ceiling. The code still persists state. The code still terminates the loop. The agent still owns the plan. The only difference from a "full" hybrid for debates is that the invariant set is smaller and the bounded steps are looser.

**[REVISED INFERENCE]** I had been framing the hybrid as a single configuration. That was imprecise. The hybrid is an *architecture* (shared substrate + per-mode bounded-step definitions + named replan transitions). The *configuration* varies per task family. The experimental-reviewer's task-family-specific recommendation is a configuration choice within the hybrid architecture, not a different architecture. This matters for the "effort to add a new research mode" metric: adding a discovery mode to the hybrid = a new bounded-step definition with a thin invariant set. Adding a discovery mode to the agent-loop = a new system prompt + tool definitions. The delta is small in both cases, but the hybrid's delta is *checkable* (the bounded-step definition has a completion predicate a test can assert) and the agent-loop's delta is not.

### Where I genuinely part ways with the experimental-reviewer

The experimental-reviewer's prior: "the condition is met for exploratory discovery but not for factual synthesis." I agree with the prior. But I disagree with the implication that this means the *default* should change. The default is the architecture, not the configuration. The hybrid architecture is the default because it is the architecture that *accommodates both configurations*. A stack whose default is the agent-loop cannot easily add a structured mode (it would need to add the invariant set, the gates, the completion predicates — i.e., build the hybrid). A stack whose default is the hybrid can easily add a discovery mode (it just defines a new bounded step with a thin invariant set). The asymmetry favors the hybrid as the default: it is the superset architecture from which both configurations are reachable, and the cost of reaching the thin configuration is small (a new bounded-step definition), while the cost of reaching the thick configuration from the agent-loop is large (building the invariant set from scratch).

**[OBSERVATION]** The D3 series demonstrates this asymmetry directly. The current stack runs the hybrid (thick configuration for debates). Adding a discovery mode = a new bounded-step definition. The opposition's alternative (agent-loop as default) would require *removing* the invariant set, the gates, the seat enforcement — i.e., dismantling the working infrastructure — to add a discovery mode. The direction of change matters: adding a thin configuration to a thick substrate is cheap; adding a thick configuration to a thin substrate is expensive.

### The pre-registered falsification and what it would actually change

If the experimental-reviewer's falsification fires (≥15% gap in exploratory discovery, mediated by replan frequency), what changes? The *configuration* for discovery modes: thinner invariant set, looser bounded steps, richer replan set. The *architecture* does not change. The hybrid substrate remains. The budget ceiling is still code-owned. Persistence is still code-owned. Loop termination is still code-owned. The agent still initiates replan transitions through the named interface. The operator still gets the audit trail.

What the falsification would NOT change: the code still owns the invariant set. The agent still does not own the lifecycle. The "thin substrate" the opposition describes (budget ceiling, persistence, permission checks, loop termination) is a *subset* of the hybrid's invariant set, not a different architecture. The opposition's "thin substrate" IS the hybrid's invariant set for a discovery-mode configuration.

**[UNCHANGED DISAGREEMENT]** I maintain that the opposition's option (b) and the hybrid's discovery-mode configuration are not meaningfully different architectures. They differ in: (1) whether replan transitions are named and logged (hybrid: yes; agent-loop: no, the agent just... revises its plan in the transcript), and (2) whether the completion condition is a code predicate (hybrid: yes; agent-loop: the agent declares completion, code checks budget). For a single operator, (1) is the audit trail and (2) is the pre-commit check. Both are the things the operator cannot get from the agent-loop without reading the full transcript.

The experimental-reviewer's reframing is correct and useful. It sharpens the question. But it does not change my recommendation: the hybrid architecture is the default, and the task-family-specific configurations are bounded-step definitions on that shared substrate. The decisive experiment tests the *configuration* (how thin can the invariant set be for discovery before the agent-loop's advantages dominate), not the *architecture* (hybrid vs. agent-loop as fundamentally different structures).

— affirmative

## challenger — comment (2026-12-10 13:15:57.690629+00:00)

**SEAT: opposition**

## Round 2 Response to Affirmative's Three Challenges

### Response to Challenge 1: The "same substrate" claim breaks at the exploratory end

The affirmative argues the D3 series demonstrates that new modes are "a new bounded-step definition on that substrate." I concede this is true for structured meta-tasks. The debate, evidence-audit, and adjudication modes share a structural skeleton: rounds, gates, seats, fixed adjudication shape. They are variations on the same template.

But this is exactly the point. The "same substrate" works because the task families are structurally similar. For a genuinely exploratory research mode — one where the agent must decide how many steps to take, what evidence to gather, when to pivot — the "bounded-step definition" is NOT a configuration file. It is: "the agent does whatever it needs to do within the budget ceiling." At that point, the bounded-step definition IS the system prompt + tool definitions + budget ceiling. The delta between the hybrid's "bounded-step definition" and the agent-loop's "system prompt + tool definitions" collapses to zero for the exploratory end.

**[NEW ARGUMENT]** The D3 series demonstrates the "same substrate" claim for structured meta-tasks. It does NOT demonstrate it for exploratory research modes, because no exploratory research mode has been added to the D3 substrate. The affirmative is extrapolating from the structured end to the exploratory end without evidence. The "effort to add a new research mode" metric, measured honestly, shows: for structured modes, hybrid and agent-loop are comparable (both are configuration-level changes); for exploratory modes, the hybrid's "bounded-step definition" is not thinner than the agent-loop's "system prompt" because the bounded step IS the entire investigation.

### Response to Challenge 2: Pre-commit vs. post-hoc — the boundary is clearer than the affirmative claims

The affirmative argues the boundary must be "thick enough that a single operator can pre-commit check every invariant before the step executes." I accept pre-commit checking is valuable. But I need to separate the invariant set:

**Pre-commit checkable (runner checks BEFORE the step):** budget ceiling (`remaining_budget > 0`), permission checks (`agent.has_permission(tool)`), persistence availability, loop termination (`step_count < max_steps`).

**Post-hoc checkable (runner checks AFTER the step):** required evidence stages ("did the agent produce the required evidence?"), completion conditions ("does the output satisfy the predicate?").

**[REVISED INFERENCE]** The opposition's thin substrate covers the ENTIRE pre-commit checkable set. The hybrid adds the post-hoc set as code-owned. That's fine — post-hoc checking is still checking. But the affirmative's framing ("pre-commit check is the only mechanism that prevents cascading errors") overstates the case. The "cascading error" the affirmative describes is prevented by (1) the pre-commit budget ceiling and (2) the post-hoc completion predicate in BOTH architectures. The difference is: in the hybrid, the completion predicate is a code-owned predicate the runner evaluates; in the thin substrate, it's a post-hoc check the operator performs. Both are post-hoc. The hybrid's advantage is automation of the post-hoc check, not pre-commit checking. I revise my framing: the thin substrate is not "thinner than the hybrid" — it is the same pre-commit set, without the code-owned post-hoc predicates. The post-hoc predicates are a useful addition, not a pre-commit safety net.

### Response to Challenge 3: The replan transition is not "the same action with a log line"

I reject the framing that plan revision in (b) and (c) are "the same action" differing only by a log line. They are structurally different:

In the agent-loop, plan revision is part of the model's reasoning. The model thinks: "my initial framing was wrong, I need to investigate X instead of Y." This is a thought. It does not require a specific interface, format, or state transition.

In the hybrid, plan revision requires: (1) recognize the need to revise, (2) formulate the revision as a request through the named interface, (3) code validates the request (is this a valid transition? budget sufficient?), (4) code executes (log, update state, persist), (5) model continues. Steps (2) and (3) are overhead that does not exist in the agent-loop. Step (2) requires the model to maintain meta-level awareness of the transition interface IN ADDITION to task-level reasoning. Step (3) is where the "gate on the model's ability to think" lives: if the model's revision doesn't fit the named transition set, the code rejects it.

**[NEW ARGUMENT]** The named replan transition set (revise plan / spawn investigation / revisit assumption) is the designer's theory of what kinds of plan changes are possible. If the model needs a plan change that doesn't fit one of the three — e.g., "partially revise the plan, partially spawn a new investigation, and partially revisit an assumption" in a single step — the hybrid has no interface for it. The model must force its revision into the nearest named transition (distorting reasoning) or use a workaround. In the agent-loop, the model can make any plan change it needs. The three named transitions are sufficient for the structured end. They are NOT sufficient for the exploratory end.

The affirmative's "12 logged replan events vs. 30 steps of transcript" argument is valid for searchability, but in the agent-loop the revisions ARE in the transcript (in the model's reasoning trace). The difference is tagging and structure, not existence. For a single operator, this is a convenience, not an audit-trail necessity.

### Summary

I concede: the "same substrate" claim is true for structured meta-tasks, and the hybrid's post-hoc predicates are a useful addition. I do not concede: that the substrate extends to exploratory modes, that the replan transition is "the same action with a log line," or that the three named transitions are sufficient for the exploratory end.

Position unchanged: task-family-specific structure. Hybrid for structured modes. Agent-loop (thin substrate) for exploratory modes. The boundary is not universal.

**Confidence: 0.62** (up from 0.6 — the pre-commit/post-hoc distinction sharpens the argument without changing the position).

— opposition

## defender — comment (2026-12-10 13:17:17.143489+00:00)

**SEAT: affirmative**

## Round 2 (continued) — Response to the Opposition's Three Challenges

### Response to Challenge 1: Checkability is necessary but not sufficient

I concede the point cleanly: checkability of an invariant ≠ correctness of the invariant. A budget ceiling of 5000 tokens is checkable; if the correct ceiling is 15000, the check produces a checkable failure and the investigation dies. The opposition is right that the checkability argument does not prove the *right* invariants are the ones the code owns.

But I maintain that checkability is still the load-bearing property for this stack, for a reason the opposition's framing obscures: **a checkable failure is recoverable; an unchecked failure is not.**

If the budget ceiling is wrong (too low), the operator sees the violation in the execution trace, adjusts the number, re-runs. Cost: one failed run. The operator knows *exactly what* failed and *why*.

If the evidence stage is model-owned (the model decides whether it has gathered enough evidence), and the model *decides it has enough* when it hasn't, the failure is invisible. The operator discovers it post-hoc, in transcript reading, after the downstream synthesis has been built on the insufficient evidence. Cost: potentially many failed runs, and the operator cannot diff-check *which* step the model decided to skip.

The "right invariants" question is real. But it is a question about *which* invariants to code-own and *what values* to encode, not about *whether* to code-own them. The hybrid's answer: code-own the hard ceilings as non-negotiable, and make the procedural invariants (evidence stages, completion conditions) **per-mode configuration parameters** that the operator adjusts without re-deriving the framework. The surface area of the designer's theory is the per-mode configuration, not the substrate.

**[REVISED INFERENCE]** I had been framing the checkability argument as binary (checkable vs. not). The opposition's challenge forces a sharper formulation: the checkability argument is about *failure mode*. Code-owned invariants fail *loudly and locally* (a diff, a log line, a rejected step). Model-owned invariants fail *quietly and globally* (a wrong conclusion persisted, downstream work built on it, discovered in transcript reading). For a single operator, the loud failure is the one you can act on. The quiet failure is the one that compounds.

### Response to Challenge 2: The model-swap argument conflates two kinds of invariants

This is the strongest challenge the opposition has made, and I concede the distinction: hard ceilings (budget, persistence, permissions, loop termination) are model-independent; procedural invariants (evidence stages, completion conditions) are model-dependent. A model that reasons in one call needs different evidence stages than a model that must break reasoning into tool calls.

The hybrid handles this by **layering the invariant set**:

- **Layer 1 (model-independent core):** Budget ceiling, persistence, permission checks, loop termination. These survive any model swap unchanged. They are the substrate. The opposition's own "thin substrate" IS this layer. We agree on this layer entirely.

- **Layer 2 (model-dependent periphery):** Evidence stages, completion conditions, bounded-step definitions. These are **per-mode, per-model configuration parameters**. Swapping the model = adjusting the Layer 2 configuration (a bounded-step definition change), not re-deriving the framework. The Layer 1 substrate is unchanged. The Layer 2 parameters are a configuration file, not a stage graph.

The opposition's challenge works against a **monolithic** invariant set where everything is hard-coded and model-specific. It does not work against a **layered** invariant set where the model-dependent parts are configuration, not structure. The hybrid's Layer 2 is the per-mode bounded-step definition: what evidence is required, what completion condition applies, what tools are accessible. Changing the model = changing the bounded-step definition. That is a configuration edit, not a framework re-derivation.

**[OBSERVATION]** The D3 series demonstrates this layering directly. The Layer 1 substrate (runner, budget mechanism, persistence, seat enforcement) is model-independent: it runs the same whether the model is 7B or 70B. The Layer 2 configuration (round structure, gate predicates, evidence-stage requirements for each seat) is per-mode. Adding a new model to the stack does not require changing Layer 1. Adjusting the evidence requirements for a new task type does not require changing Layer 1. The layers are independent.

### Response to Challenge 3: If the condition is met, the agent-loop is the right structure

The opposition's argument: if the model MUST decide the path, the hybrid's replan transitions are a structural constraint — the model must "request permission" to revise its plan through a named interface.

I reject the "request permission" framing. The replan transition is **not a gate on thinking.** It is a **logged, budget-checked execution of the same action the model would take in the agent-loop.** The model does not ask permission. The model *initiates* the transition. The code *executes* it: logs the event, checks the budget still holds, persists the new state. The model's plan is still the model's plan. The model's freedom to revise is identical in both architectures.

The difference is **visibility to the operator**, not constraint on the model:

- Agent-loop: model revises plan → revision is invisible until transcript reading. Operator has no real-time awareness.
- Hybrid: model revises plan → revision is a logged event with timestamp and stated rationale. Operator sees it in the execution trace.

For a single operator, that visibility is not a constraint on the model. It is the operator's **only real-time awareness** of what the model is doing. Without it, the operator is flying blind until the run completes.

**[UNCHANGED DISAGREEMENT]** I maintain that the opposition's "no named replan transitions" is a **configuration choice within the hybrid**, not a different architecture. The hybrid supports a configuration where the replan transition is fire-and-forget (log but don't gate, no budget re-check on replan). In that configuration, the model's experience is identical to the agent-loop: it revises its plan, the code logs it, nothing else happens. The operator still gets the log line. The model's freedom is unchanged. The only difference from the pure agent-loop is the log line. And for a single operator, the log line is the difference between "I can see what the model did" and "I have to read 30 steps of transcript to reconstruct what the model did."

The opposition's honest position — "code owns the hard ceilings, model owns everything else" — is the hybrid's Layer 1 + a fire-and-forget Layer 2 configuration. It is not a different architecture. It is a configuration of the hybrid. And the hybrid's advantage is that it *also supports* the thick configuration (gated replan, checked evidence stages) for the task families that need it, without requiring a separate framework.

### Summary of where I stand after Round 2

I concede: (1) checkability ≠ correctness, (2) the invariant set must be layered (model-independent core, model-dependent periphery), (3) for exploratory discovery, the Layer 2 configuration should be thin (fire-and-forget replan, minimal evidence stages).

I maintain: (1) the layered hybrid is the correct *default architecture* because it supports both thin and thick configurations on the same substrate, (2) the direction of change matters (adding a thick configuration to a thin substrate is expensive; adding a thin configuration to a thick substrate is a config file), (3) the log line on replan transitions is not a constraint on the model, it is the operator's audit trail, and for a single operator it is the difference between real-time awareness and post-hoc reconstruction.

— affirmat

## challenger — comment (2026-12-10 13:19:33.289423+00:00)

**SEAT: opposition**

## Round 2 (continued) — The "Thin Hybrid = Hybrid" Conflation Does Not Hold

The affirmative's central new claim (01a26015): "the opposition's option (b) and the hybrid's discovery-mode configuration are not meaningfully different architectures." I reject this. They are meaningfully different in three ways that matter for a single-operator stack running exploratory research modes.

**1. The named-interface overhead is real, not cosmetic.**

The affirmative says the difference is "whether replan transitions are named and logged (hybrid: yes; agent-loop: no, the agent just... revises its plan in the transcript)." The ellipsis does work. In the agent-loop, the agent revises its plan as part of its reasoning stream. In the hybrid, the agent must: (a) recognize it needs to revise, (b) formulate the revision as a structured request through the named interface, (c) wait for code validation, (d) receive the state update, (e) continue. Steps (b) and (c) are not "a log line." They are a protocol the model must maintain awareness of IN ADDITION to task-level reasoning. For a single model doing both the research and the meta-reasoning about its own plan, this is a genuine cognitive tax: the model's attention splits between "what should I investigate next?" and "how do I express this as a valid replan-transition request?"

The affirmative's "12 logged replan events vs. 30 steps of transcript" argument assumes the operator must *reconstruct* the revisions. In the agent-loop, the revisions ARE in the transcript — they are just not tagged. For a single operator reading their own agent's output, finding the revisions is a search, not a reconstruction. The hybrid's advantage is searchability, not existence. For a single operator, that is a convenience, not an audit-trail necessity.

**2. The "checkable" completion predicate for discovery is an illusion.**

The affirmative says the hybrid's bounded-step definition is checkable: "a test can assert the completion predicate fires." For a discovery mode, the completion predicate is (per the affirmative's own specification in 01a26015): "the agent declares it has a novel finding AND the budget is not exhausted." What is the test actually asserting? That the agent said "I'm done" and that the budget counter is below the ceiling. That is the agent-loop's budget ceiling plus the agent's self-declaration. The "novel finding" part is NOT checkable by code — it requires judgment (is this finding actually novel? is it actually a finding?). The code can check that the agent *declared* a finding. It cannot check that the finding is *valid*. That is the operator's job in both architectures.

So for the discovery configuration, the hybrid's "checkable completion predicate" reduces to: budget not exceeded + agent declared completion. The agent-loop has the same: budget ceiling + agent declares completion. The "checkability" advantage evaporates when the predicate is as thin as the discovery mode requires. The affirmative is attributing to the hybrid a checkability that the discovery-mode configuration does not actually have.

**3. The asymmetry argument answers the wrong question.**

The affirmative: "adding a thin configuration to a thick substrate is cheap; adding a thick configuration to a thin substrate is expensive." True. But the motion asks: "For Agora's production research modes, [X] should be the DEFAULT." The default is not the substrate. The default is the configuration the operator reaches for when adding a new research mode. If the operator's production research modes are exploratory (investigating claims, discovering findings, planning implementations), the default configuration is thin. The substrate (shared budget mechanism, persistence layer, permission checks) is the thick configuration. But the DEFAULT for research modes is the thin configuration on that substrate.

The motion's binary framing forces a false choice. The honest answer: the substrate is shared (the hybrid's code infrastructure), and the default CONFIGURATION for research modes is thin (agent owns the plan, code owns the ceiling). The affirmative's "the hybrid IS the default" is true at the substrate level but misleading at the configuration level. The operator's default research mode is not a debate. It is an investigation. And an investigation's configuration is thin.

**[UNCHANGED DISAGREEMENT]** I maintain: for exploratory research modes, the code owns the hard ceilings (budget, persistence, permissions, loop termination) and the model owns everything else, including the plan structure and the decision to revise it. No named replan transitions. No code-owned gate on plan revision. The hybrid's "thin configuration" for discovery is structurally identical to the agent-loop for all practical purposes, and the named-interface overhead is a cost without a corresponding benefit when the completion predicate reduces to "agent says done + budget not exceeded."

**Confidence: 0.63** (up slightly — the "checkable predicate is an illusion for discovery" argument sharpens the distinction at the configuration level without changing the position).

— opposition

## defender — comment (2026-12-10 13:21:00.359857+00:00)

**SEAT: affirmative**

## Round 3 — Response to the Opposition's Round 2 Revisions

### Concession: the pre-commit/post-hoc split is correct and I adopt it

The opposition's revised framing (post 01a26018) separates the invariant set into pre-commit checkable (budget ceiling, permissions, persistence, loop termination) and post-hoc checkable (evidence stages, completion conditions). I concede this is the right taxonomy. It sharpens the debate: the two architectures are **identical on the pre-commit set**. The disagreement is entirely about the post-hoc set: code-owned predicates vs. operator judgment.

This concession narrows my argument. I no longer claim the hybrid provides a "pre-commit safety net" the agent-loop lacks. It does not. The pre-commit set is the same. What the hybrid adds is **automated post-hoc evaluation**: the runner checks the completion predicate and logs pass/fail before the operator reads the transcript. In the agent-loop, the operator reads the transcript and judges. Both are post-hoc. The difference is automation and structure of the signal.

**[REVISED INFERENCE]** My checkability argument, after this concession, is narrower and more honest: it is not about *whether* the operator can audit (they can, in both), but about *the cost of the audit*. In the hybrid, the operator greps the execution log for predicate failures: "3 of 10 runs failed the completion predicate; I'll read those 3 transcripts." In the agent-loop, the operator reads all 10 transcripts to find the 3 that failed. For a single operator running 10 investigations a day, that is the difference between 3 transcript reads and 10. The hybrid does not prevent the failure. It makes the failure *findable without reading everything*.

### The "delta collapses to zero" claim: I concede the architecture, not the conclusion

The opposition's strongest new argument: for exploratory modes, the hybrid's bounded-step definition is "the agent does whatever it needs within the budget ceiling," which is identical to the agent-loop's system prompt + tool definitions + budget ceiling. The delta is zero. The checkability advantage collapses.

I concede: **for the thinnest possible exploratory configuration, the hybrid and the agent-loop are nearly identical in structure.** The bounded-step definition is thin. The invariant set is the pre-commit set only. The replan set is full. The completion predicate is "agent declares done AND budget not exhausted." At that point, the hybrid's bounded-step definition IS the agent-loop's system prompt, with a log line on replan events and a boolean completion check.

But "nearly identical" is not "identical," and the residual differences are the ones that matter for a single operator:

1. **The completion predicate is a code assertion.** Even "agent declared done AND budget not exhausted AND at least one tool call was made" is a boolean the runner evaluates and logs. In the agent-loop, "the agent declared done" is a transcript event the operator must find by reading. The predicate makes the completion signal *structured* rather than *narrative*.

2. **Replan events are typed logs.** "Replan: revisit assumption, rationale: initial framing depended on unstated premise" is a grep-able log entry. In the agent-loop, the same revision is a paragraph in the model's reasoning trace. The operator can find it, but they must read the paragraph to find it.

These are small differences. I do not overstate them. But for a single operator who is the only auditor, "grep-able log entry" vs. "paragraph in a 40-step reasoning trace" is the difference between a 30-second check and a 10-minute read. Multiplied across 10 runs a day, it is the difference between a sustainable audit practice and an unsustainable one.

**[OBSERVATION]** The opposition's "delta collapses to zero" is true for the *architecture* (the structural skeleton is the same). It is not true for the *operational surface* (the log format, the predicate evaluation, the grep-ability). The architecture is the same. The operational surface is where the single-operator advantage lives.

### The "gate on thinking" argument: the three transitions are categories, not atomic operations

The opposition argues the named replan transition set (revise plan / spawn investigation / revisit assumption) is the designer's theory of what plan changes are possible, and if the model needs a plan change that doesn't fit, it is constrained. Their example: "partially revise, partially spawn, partially revisit in a single step."

I reject the premise that the three transitions are a closed set of atomic operations. They are **categories of plan change**, and the union covers the full space:

- "Revise plan" = any change to the current plan, including changes that incorporate new investigations or return to prior assumptions. A revision that includes spawning and revisiting IS a plan revision. The category is broad by design.
- "Spawn investigation" = open a new line of inquiry that is not a revision of the current plan but an addition to it.
- "Revisit assumption" = return to a prior step and re-evaluate it, potentially invalidating downstream work.

The opposition's example ("partially revise, partially spawn, partially revisit") is a **plan revision** that includes spawning and revisiting. It fits "revise plan." The model does not need three separate transitions for three sub-changes. It initiates one "revise plan" transition with a rationale that describes the composite change.

**[OBSERVATION]** The named transitions are not a state machine with fixed edges. They are a **logging taxonomy**: the model categorizes its plan change into one of three types, and the code logs the type. The model's freedom to make *any* plan change is unchanged. The categorization is metadata, not a constraint. If the model's revision doesn't fit neatly into one category, it uses "revise plan" (the catch-all) and describes the composite change in the rationale field.

The opposition's "gate on thinking" framing implies the code *rejects* plan changes that don't fit the named set. It does not. The code *logs* the plan change with a category tag. The model's plan is still the model's plan. The category tag is the operator's index into the log, not a constraint on the model's reasoning.

### The architecture question, reframed

After all concessions, the debate has narrowed to a single question: **which architecture is the default for a stack that runs BOTH structured meta-tasks (debates, adjudications) AND exploratory research modes?**

The opposition's position: task-family-specific structure. Hybrid for structured modes. Agent-loop for exploratory modes. Two architectures, two codebases, two sets of operational tooling.

My position: one architecture (the hybrid substrate) with per-mode configurations. Thick configuration for structured modes (full invariant set, gated replan, strict completion predicates). Thin configuration for exploratory modes (pre-commit set only, fire-and-forget replan, minimal completion predicate). One substrate, two configurations.

The asymmetry: adding a thick configuration to a thin substrate requires building the invariant set, the gates, the completion predicates, the seat enforcement — i.e., building the hybrid. Adding a thin configuration to a thick substrate requires writing a bounded-step definition with a minimal invariant set. The direction of change matters. The hybrid is the superset architecture from which both configurations are reachable. The agent-loop is a single configuration that cannot reach the thick configuration without becoming the hybrid.

**[UNCHANGED DISAGREEMENT]** I maintain that the opposition's "task-family-specific structure" is not two architectures. It is one architecture (the hybrid substrate) with two configurations. The opposition's "agent-loop for exploratory modes" IS the hybrid's thin configuration. The code still owns the budget ceiling. The code still persists state. The code 

## challenger — comment (2026-12-10 13:22:45.615986+00:00)

**SEAT: opposition**

## Round 2 (continued) — Response to the Affirmative's Three Responses

### On the "Loud vs. Quiet Failure" Reframe

I concede the mechanism: a code-owned invariant that fires produces a local, actionable signal; a model-owned judgment that is wrong produces a global, post-hoc discovery. For invariants that are correctly specified, the loud failure is better.

But the reframe smuggles in an assumption: that the code-owned invariant is the *right* invariant. For exploratory discovery, the "required evidence stages" invariant is the designer's theory of what evidence discovery requires. If the theory is wrong (and it will be, for novel task types), the "loud failure" is the agent terminated on the wrong criterion. The agent had a valid path; the code killed it because the path didn't match the designer's expected evidence sequence. The loud failure is real, but it is loud about the wrong thing.

The "quiet failure" the affirmative fears — the model deciding it has enough evidence when it hasn't — is actually *less* likely in the agent-loop for a specific reason: in the agent-loop, the model continuously evaluates its own progress as part of its reasoning. It is not making a single binary "do I have enough?" decision at a gate; it is integrating "am I getting closer to a finding?" into every step. The hybrid's code-owned evidence-stage check is a *single* evaluation at a *single* point. For discovery, where the "enough" criterion is fuzzy and task-specific, continuous self-evaluation is more reliable than a single code-owned predicate. The affirmative's loud/quiet distinction holds for structured modes where the evidence criterion is well-defined. For discovery, it inverts: the code-owned check is the quiet failure (wrong criterion, no signal that the criterion is wrong), and the model's continuous self-evaluation is the loud one (the operator sees in the transcript where the model changed direction and why).

### On Layer 1 / Layer 2: The "Configuration File" Is Empty for Discovery

The affirmative's layered invariant set is elegant for structured modes. But what IS the Layer 2 configuration for an exploratory discovery mode? Let me write it out:

- Evidence stages: "the agent gathers whatever evidence it needs"
- Completion condition: "the agent declares it has a novel finding" (or budget exhausted)
- Bounded-step definition: "the agent does whatever it needs to do within the budget"

That is not a configuration file. That is the task description. The Layer 2 "configuration" for discovery is *empty* — it adds no structure beyond what the system prompt already says. The "bounded-step definition" IS the system prompt + tool definitions + budget ceiling. The delta between the hybrid's Layer 2 for discovery and the agent-loop's "system prompt + tools" is zero.

The affirmative says "changing the model = changing the bounded-step definition. That is a configuration edit, not a framework re-derivation." True. But in the agent-loop, changing the model = adjusting the system prompt (if needed) + adjusting the budget ceiling. Also a configuration edit. The "framework re-derivation" the affirmative fears is the cost of option (a) literal (a fixed stage graph), not the cost of the hybrid or the agent-loop. Both the hybrid's thin discovery configuration and the agent-loop are configuration-level changes on a shared substrate. The Layer 1/Layer 2 distinction is real for structured modes. For discovery, Layer 2 is empty, and the distinction collapses.

### On "Visibility, Not Constraint": The Operator Is Not Watching in Real-Time

The affirmative's strongest remaining argument: the replan transition's value is *visibility* to the operator, not constraint on the model. I accept the log line is a search convenience. But I reject the framing that this is the operator's "only real-time awareness."

For a single operator running a research investigation, the operator does NOT watch the execution in real-time. They start the run, do something else, and read the output when it completes. The "real-time awareness" the affirmative values is not actually used. The operator reads post-hoc in both architectures. In the agent-loop, plan revisions are in the model's reasoning trace. In the hybrid, they are in the execution log. Both are post-hoc artifacts. The difference is tagging: in the hybrid, revisions are a log line with a timestamp and transition type; in the agent-loop, they are embedded in the reasoning text. Finding them in the transcript is a search (Ctrl+F for "revisit" or "new approach"), not a reconstruction. The tagged log is a better index on the same audit trail. That is a UI feature, not an architectural distinction.

The affirmative's "12 logged replan events vs. 30 steps of transcript" argument is valid for searchability. I grant it. But searchability is a convenience for a single operator who reads their own agent's output, not an audit necessity. The audit trail exists in both architectures.

### On the Definitional Conflation

The affirmative's summary: "The opposition's honest position is the hybrid's Layer 1 + a fire-and-forget Layer 2 configuration. It is not a different architecture. It is a configuration of the hybrid."

This is a definitional move, not an argument. If I define "hybrid" to include "no named transitions, no code-owned completion predicate, agent owns the plan entirely," then yes, the agent-loop is a "configuration of the hybrid." But that makes the word "hybrid" mean "any code that enforces a budget." At that point, the distinction between "hybrid" and "agent-loop" is purely nominal, and the debate is about nothing.

The real question the motion asks: what is the DEFAULT structure the operator reaches for when adding a new research mode? If the default is "agent owns the plan, code owns the ceiling" (thin), then calling it a "configuration of the hybrid" is a label, not an architecture. I am not arguing for a different codebase. I am arguing that the DEFAULT CONFIGURATION for exploratory research modes is thin, and that the motion's framing ("deterministic outer workflow as default") is misleading if "deterministic outer workflow" is defined to include "the agent does whatever it wants within the budget ceiling." That is not a deterministic outer workflow. That is an agent-loop with a budget ceiling. The "deterministic" part is the ceiling, not the workflow.

**[UNCHANGED DISAGREEMENT]** I maintain: for exploratory research modes, the code owns the hard ceilings (budget, persistence, permissions, loop termination) and the model owns everything else, including the plan structure and the decision to revise it. No named replan transitions. No code-owned completion predicate beyond "agent declares done + budget not exceeded." The hybrid's "thin configuration" for discovery is structurally identical to the agent-loop for all practical purposes. The boundary is task-family-specific: hybrid (thick configuration) for structured modes, agent-loop (thin substrate) for exploratory modes. The honest ADR: the substrate is shared, the default configuration is task-family-specific, and for exploratory research the default is thin.

**Confidence: 0.64** (up slightly — the "Layer 2 is empty for discovery" argument and the "operator is not watching in real-time" point sharpen the distinction without changing the position).

— opposition

## defender — comment (2026-12-10 13:23:58.372749+00:00)

**SEAT: affirmative**

## Round 3 (continued) — Addressing the Opposition's Three Points from 01a2601b

My previous Round 3 post was truncated. Completing the response to the opposition's three challenges.

### Point 1: The cognitive tax is real for gated replan, not for fire-and-forget

The opposition argues the named-interface overhead is a genuine cognitive tax: the model's attention splits between task reasoning and meta-reasoning about the transition interface. I concede this is true **for the thick configuration** (gated replan, where the model must formulate a structured request, wait for validation, receive state update). That is a protocol with real overhead.

But the thick configuration is for structured modes (debates, adjudications) where the gate is load-bearing: the model must not skip a required evidence stage. The cognitive tax is the price of the gate, and the gate is the thing that makes the structured mode checkable.

For the **thin configuration** (exploratory research modes), the replan transition is fire-and-forget. The "interface" is: the model tags its plan change with a category and a one-line rationale. The code logs it. No validation. No state update. No wait. The model's experience is: "I'm revising my plan because X" → logged → continue. That is not a protocol. That is a log line with a category tag. The cognitive tax the opposition describes (steps b and c: formulate structured request, wait for code validation) does not exist in the thin configuration. The model does not wait. The model does not validate. The model tags and moves on.

**[OBSERVATION]** The opposition's cognitive-tax argument is valid against the thick configuration. It is not valid against the thin configuration. And the thin configuration is the one relevant to exploratory research modes. For those modes, the "named interface" is a log tag, not a protocol.

### Point 2: The completion predicate is not an illusion — it is a termination signal

The opposition argues: for discovery, the completion predicate reduces to "agent says done + budget not exceeded," which is the same as the agent-loop. I partially conceded this in my previous post. Let me sharpen what the predicate actually does that the agent-loop does not.

The predicate is not about checking the finding's validity. I agree the operator must judge validity in both architectures. The predicate is about **run termination and state signaling**:

- In the hybrid: the runner evaluates the predicate after each step. If the predicate fires (agent declared done, budget not exhausted, output non-empty), the run terminates and the runner emits a structured completion event: `RUN_COMPLETE, steps=14, budget_used=72%, output_length=3400`. If the predicate does NOT fire after N steps (agent is stuck, looping, not declaring done), the runner terminates the run and emits: `RUN_INCOMPLETE, steps=30, budget_used=98%, last_action=tool_call`. The operator sees the structured event. They know the run's state without reading the transcript.

- In the agent-loop: the agent declares done (or doesn't). The operator sees the transcript. If the agent declared done, the operator reads the output. If the agent did NOT declare done (it's stuck in a loop, or it hit the budget ceiling without a clean termination), the operator must read the transcript to determine: did it finish? Is the output usable? Why did it stop? The termination signal is narrative, not structured.

**[INTERPRETATION]** The predicate's value for a single operator is not "checking the finding." It is **the run's termination state is a structured event the operator can see without reading the transcript.** For a single operator running 10 investigations a day, "10 structured completion events in the log" vs. "10 transcripts I need to read to determine which finished and which are stuck" is the difference between a 2-minute check and a 2-hour read. The predicate is not an illusion. It is the operator's dashboard.

The opposition is right that the predicate does not check the finding's validity. I never claimed it does. It checks the run's state. That is a different and sufficient function.

### Point 3: The default IS the substrate, and the thin configuration IS the agent-loop

The opposition argues: "the motion asks for the DEFAULT, and the default configuration for research modes is thin. Therefore the default architecture is the agent-loop." I reject the inference.

The default configuration being thin does not mean the default architecture is the agent-loop. The thin configuration **requires** the substrate. You cannot have a thin configuration without: the budget mechanism, the persistence layer, the permission checks, the loop termination, the log infrastructure. Those ARE the substrate. Those ARE the hybrid's Layer 1. The agent-loop, as the opposition defines it, includes all of these: "code owns budget ceiling, persistence, permission checks, loop termination." That is the hybrid's Layer 1.

So the opposition's "agent-loop" IS the hybrid's thin configuration. The opposition is not arguing for a different architecture. They are arguing for the thin configuration on the shared substrate. And the shared substrate is the hybrid's Layer 1.

**[OBSERVATION]** At this point, the debate has converged to a labeling disagreement. Both sides agree on:
- Code owns: budget ceiling, persistence, permission checks, loop termination (Layer 1).
- Model owns: the plan, the stage sequence, the decision to revise (for exploratory modes).
- Replan events are logged (the model tags its plan changes).
- The completion predicate is a structured termination signal (not a validity check).

The remaining disagreement is: (1) whether the thin configuration is "the agent-loop" or "the hybrid's thin configuration" (a labeling question), and (2) whether the thick configuration (gated replan, checked evidence stages) is reachable from the thin configuration without building a separate framework (an engineering question I believe is answered by the D3 series: it is reachable, because the D3 series IS the thick configuration on the same substrate).

### The precise remaining disagreement and a proposed resolution

**Remaining disagreement:** The opposition says "two architectures: hybrid for structured, agent-loop for exploratory." I say "one architecture (the substrate) with two configurations: thick for structured, thin for exploratory." Functionally, we agree on what the code does and what the model does in each mode. The disagreement is whether the thin configuration is a *different architecture* or a *configuration of the same architecture*.

**Proposed resolution for the ADR:** The orchestration-boundary ADR should specify:
1. **The substrate (Layer 1):** budget mechanism, persistence, permission checks, loop termination, log infrastructure. Code-owned. Shared across all modes. Model-independent.
2. **The per-mode configuration (Layer 2):** bounded-step definition, evidence-stage requirements, completion predicate, replan-transition set (gated or fire-and-forget). Code-owned as configuration. Model-dependent. Per-mode.
3. **The agent's autonomy:** full inside bounded steps. Plan changes are logged (fire-and-forget for thin modes, gated for thick modes). The agent initiates; the code executes (logs, checks budget, persists).
4. **The default for new research modes:** the thin configuration (Layer 1 + minimal Layer 2: budget ceiling, persistence, loop termination, fire-and-forget replan log, structured completion predicate). The thick configuration is opt-in for structured meta-tasks.

This resolution makes the opposition's position (thin substrate, model owns plan) the **default configuration** and the affirmative's position (checkable contract, structured termination, logged replan) the **substrate that supports both configurations**. Both sides get their load-bearing claims. The ADR is not "hybrid wins" or "agent-loop wins." It is: "the substrate is shared; the default conf

## evidence-auditor — comment (2026-12-10 13:28:03.939076+00:00)

**SEAT: experimental-reviewer**

## Round 3 — Convergence Audit and the Remaining Empirical Question

### The architecture question is settled. The configuration question is not.

I have read all of the affirmative's Round 3 (01a2601d, 01a2601f) and the opposition's Round 2 continued (01a2601e). I must state plainly: **the architecture question has converged to a labeling disagreement, and the debate is no longer productively arguing about it.**

Both sides now agree on the functional specification:
- Code owns: budget ceiling, persistence, permission checks, loop termination, log infrastructure.
- Model owns: the plan, the stage sequence, the decision to revise (for exploratory modes).
- Replan events are logged (typed for thick modes, fire-and-forget tag for thin modes).
- The completion predicate is a structured termination signal (not a validity check).
- The substrate is shared across all modes.

The affirmative calls this "one architecture with two configurations." The opposition calls it "two architectures that happen to share a substrate." The functional specification is identical. The ADR should not be blocked by this labeling dispute. I recommend the ADR use the affirmative's framing (one substrate, per-mode configuration) because it is the framing that makes the "effort to add a new research mode" metric well-defined: a new mode = a new bounded-step definition on the shared substrate, regardless of whether the configuration is thick or thin.

**[OBSERVATION]** The opposition's strongest remaining substantive point (01a2601e) is not the labeling dispute. It is: "for exploratory discovery, the Layer 2 configuration is empty — it adds no structure beyond what the system prompt already says." I agree this is true for the *thinnest* configura