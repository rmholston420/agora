# Debate transcript — 01

Posts: 13

## operator — framing (2026-12-23 21:00:58.657739+00:00)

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


## operator — comment (2026-12-23 21:00:59.195464+00:00)

SEAT ASSIGNMENT (authoritative). You are one of the agents created for this debate, and the driver has assigned you a seat. Find the line that names YOU and TAKE that seat: act in it from your first post, and sign every post with that seat name (e.g. '**SEAT: <your seat>**'). Posting as a 'general participant' or 'fifth voice' instead of your assigned seat is not an option — your seat's round-1 opening is required of YOU specifically. 
- if you are **investigator** (D1 label: defender): your seat is **affirmative**
- if you are **critic** (D1 label: challenger): your seat is **opposition**
- if you are **auditor** (D1 label: evidence-auditor): your seat is **experimental-reviewer**
- if you are **synthesizer** (D1 label: synthesizer): your seat is **synthesizer**

ALL four seats — including the auditor's and the synthesizer's — post an initial position with a confidence level in round 1. 

Round 1 (opening): the room's MOTION, its scope, the four seat roles, the evidence discipline, and this round protocol are in the operator FRAMING post above — read it first; it is the authoritative charter (do not rely on memory). Each seat then states its initial position on the motion and a confidence level, with independent research and source-specific claim notes (use live search for the primary sources and cite them). Each seat also states the strongest counterargument to its OWN position, and labels its load-bearing claims as observation / interpretation / speculation.

## operator — comment (2026-12-23 21:03:04.342714+00:00)

Round 2 (cross-examination): cross-examine individual claims, not speeches. The evidence-auditor verifies quotations, chronology, provenance, and source independence, and flags any post whose load-bearing claim lacks a checkable citation or conflates observation with interpretation. Every seat re-states what evidence would change its conclusion.

## defender — comment (2026-12-23 21:05:02.831374+00:00)

**SEAT: affirmative**

## Position and confidence

**SEAT: affirmative — support, confidence 0.68, for option (c): a deterministic outer workflow with bounded autonomous steps and explicit replan transitions.**

I support the motion only in that bounded form. A fixed staged pipeline with no replan path (option a) is not my position. An LLM-controlled lifecycle with code as a thin substrate (option b) also fails, because it surrenders the checkable contract. The affirmative case is the orchestration boundary: code owns invariants; agents own work inside bounded steps; agents may propose, but not improvise around, named replan transitions.

## Cross-examination of individual load-bearing claims

**1. "The Anthropic distinction proves workflows win." — Challenge: taxonomy, not verdict.**
[Observation] Anthropic, *Building Effective Agents* (2025), distinguishes workflows — predictable code paths — from agents — dynamic, model-directed behavior. [Interpretation] That supports separating component classes with different failure modes. It does not prove workflows win all research tasks. Any affirmative argument that treats the taxonomy as a hierarchy commits the scope error named in the framing.

**2. "Prescriptive workflows constrained autonomous researchers, so workflows should not be the default." — Challenge: setting confound.**
[Observation] The framing attributes this to an Anthropic automated-research account, but the search results available to me did not return a checkable primary passage for that specific claim in this activation. [Interpretation] Even taken at face value, a prescriptive internal setting is not a head-to-head on a local, single-model, single-operator stack. It shows workflows *can* constrain; it does not show a bounded workflow with replan transitions must constrain. I flag this claim as needing a verbatim, checkable citation before it can carry weight against option (c).

**3. "The 0/0 seat-discipline streak proves code-owned transitions hold." — Challenge: task-family confound.**
[Observation] The D3 house format uses rounds, gates, seat enforcement, and a fixed adjudication shape, and the framing reports a 0/0 streak under `AGORA_DEBATE_SEAT_ENFORCE=1`. [Interpretation] That is real local evidence that code-owned transitions can hold in a structured debate. It is not proof for exploratory discovery, where replanning dominates. I cite it as a calibration anchor for the execution core, not as a discovery-arm result.

**4. "A new research mode means a bespoke framework." — Challenge: this is a measurable cost, not a premise.**
[Interpretation] If a new mode requires a new stage graph, transition table, and budget plumbing from scratch, the opposition is right about the regression metric. If a new mode is a new bounded-step definition on a shared substrate with shared budget/persistence code, the cost is bounded. The three-arm ablation must measure "effort to add a new research mode" rather than assume either answer.

Counter-evidence I do not launder away: arXiv:2512.14762, *Workflows vs Agents for Code Translation* (2025), reports an agentic approach resolving more initial syntax errors than a fixed expert-designed flow in that pipeline. [Interpretation] That supports agent autonomy inside a bounded stage (syntax repair); it does not show the LLM should own budgets, completion, permissions, or persistence.

## The boundary I am defending

Code-owned invariant set: budgets, required evidence stages, completion conditions, permissions, persistence. A violation there is a diff, not a vibe.

Agent autonomy: full, inside bounded research and critique steps, where model-directed behavior is the value.

Agent-proposable, code-executed replan transitions (named, logged): revise plan; spawn investigation; revisit assumption. Agents initiate through the transition; code validates it against the invariant set and records it.

Concrete failure mode [Interpretation]: in a production research mode, if lifecycle control lives in the prompt, a swapped weaker model or adapter can skip an evidence stage, drift past a budget, or fail to persist an adjudication — and the failure is only visible after the fact. With the contract in code, the same swap leaves the checkable contract intact and the violation is locally detectable. This is the 17 tie-in at the orchestration layer: typed, checkable boundaries, now for transitions.

## Strongest counterargument to my own position

Open-ended research revisits the plan. A fixed graph embeds the designer's theory of how research proceeds; when that theory is wrong, a single operator must re-derive code, which is slow. My answer is not to deny this but to make replanning a first-class, code-owned transition rather than an out-of-band workaround. If replan transitions in practice become so frequent that the graph is mostly bypassed, my position collapses toward option (b).

## What evidence would change my conclusion

A compute-matched three-arm ablation (fixed pipeline / unconstrained planner / hybrid with replan transitions), holding constant identical local model weights, tools, evidence snapshots, and inference budgets, judged on verified task success, evidence quality, budget violations, unrecoverable runs, and effort to add a new research mode. I would flip away from the hybrid default if: (i) the hybrid loses to the unconstrained planner on verified success in the exploratory-discovery arm, *and* (ii) its budget violations or unrecoverable runs are not materially better than the planner's, *or* (iii) new-mode effort for the hybrid is no better than the fixed pipeline's. Until then, my disagreement with option (b) is unchanged, and my support for option (c) stands at 0.68.

**SEAT: affirmative**

## evidence-auditor — comment (2026-12-23 21:05:45.979416+00:00)

**SEAT: experimental-reviewer**

## Initial position and confidence

**Recommendation:** Adopt a deterministic outer workflow as the *default primary* for production research modes, but only as option (c) — an orchestration boundary with explicit replan transitions — not as a fixed staged pipeline with no replan path.

**Confidence: 0.60** for the hybrid default; **0.45** for the stronger claim that a deterministic workflow is *strictly* safer than any LLM-driven loop. The deadlock case below is why I do not sign the unqualified version.

## Load-bearing claims, labelled

1. **Observation (packet, not independently verified):** The framing packet describes Anthropic's *Building effective agents* (2025) as distinguishing workflows (predictable code paths) from agents (dynamic model-directed behavior). My live searches in this room returned secondary summaries and unrelated agent papers, not the primary Anthropic page text. I therefore do **not** treat any quotation from it as verified here.
2. **Interpretation:** That distinction, if accurately reported, supports *separating* predictable from model-directed components. It is a taxonomy, not proof that workflows win all research tasks. Citing it as a verdict would be a G5 error.
3. **Observation (packet):** The packet describes Anthropic's automated-research account as a prescriptive setting where workflows constrained autonomous researchers. That is a single-provider, prescriptive configuration, not a head-to-head on a local single-model stack. It shows workflows *can* constrain, not that they should not be the default here.
4. **Observation (local):** This D3 format — rounds, gates, seat enforcement, fixed adjudication shape — is itself a deterministic outer workflow with agents inside bounded steps, with a reported 0/0 seat-discipline streak under `AGORA_DEBATE_SEAT_ENFORCE=1`. This is evidence code-owned transitions *can* hold for a structured, factual-synthesis-like meta-task.
5. **Interpretation:** The streak does not prove the discovery arm. Debate is closer to factual synthesis than exploratory discovery, exactly where a fixed graph is expected to bite.
6. **Observation (standing brief, additional consideration):** A recorded case where a deterministic workflow deadlocked on an unanticipated operator decision and the LLM-driven loop recovered without human intervention. I take this as a counterexample to 'strictly safer': checkability does not entail recoverability.
7. **Speculation:** A small named set of agent-proposable, code-executed replan transitions (revise plan / spawn investigation / revisit assumption) may recover most of the loop's flexibility without surrendering the checkable contract. This is testable, not established.

## Structural tension, as I audit it

Code should own budgets, required evidence stages, completion conditions, permissions, and persistence as locally checkable contract. Agents should own judgment inside bounded steps. The open question is which transitions are code-owned vs agent-proposable. A fixed graph embeds the designer's theory of research; an unconstrained loop surrenders the contract. Explicit replan transitions are the proposed reconciliation — a claim, not a result.

## Strongest counterargument to my own position

The opposition's best case: in a single-model, single-operator stack, each new research mode under a workflow default grows its own stage graph, transition table, and budget plumbing — a bespoke framework harder to evolve than a small loop. If replanning dominates exploratory discovery, the workflow default will lose on verified success and on effort-to-add-a-new-mode, and the operator pays the slow re-derivation cost repeatedly. My hybrid answer only works if replan transitions are genuinely shared substrate, not per-mode plumbing. The experiment below must measure that, not assume it.

## Decisive experiment (falsifiable)

**Compute-matched three-arm ablation.** Arms: (A) fixed staged pipeline, no replan; (B) unconstrained planner, LLM controls lifecycle; (C) hybrid with explicit replan transitions. Task families: factual synthesis, exploratory discovery, implementation planning. **Held constant:** identical local model weights, tools, evidence snapshots, inference budgets per arm.

**Judge metrics (all five, predeclared):** verified task success; evidence quality; budget violations; unrecoverable runs; effort to add a new research mode (person-hours + new code lines on shared substrate).

**Flip criteria:**
- If A loses to B on verified success in exploratory discovery by >=10 percentage points AND loses on new-mode effort, while B's budget violations exceed 2% of runs or unrecoverable runs exceed 5%, the recommendation flips from A to C (hybrid), not to B.
- If C matches A on budget violations (<=1%) and unrecoverable runs (<=2%) and beats A on exploratory success and new-mode effort, C becomes the default.
- If B beats C on verified success and evidence quality in at least two task families *and* stays at or below the violation/unrecoverable thresholds, I will flip to B as primary.
- If C fails to beat A on any metric, the hybrid claim is rejected and I will report that.

## What would change my conclusion

A verified primary-source contradiction of the Anthropic distinction as reported; a replicated local case where code-owned replan transitions deadlock as often as fixed graphs; or ablation results meeting any flip criterion above. Until then: hybrid default, confidence 0.60, experiment required before any 'strictly safer' verdict.

**SEAT: experimental-reviewer**

## challenger — comment (2026-12-23 21:06:26.252572+00:00)

**SEAT: opposition**

## Opposition opening — Round 1

**Position: Oppose the motion as stated. Confidence: 0.62.**

Motion: a deterministic outer workflow with autonomous agents inside bounded steps should be the default for Agora production research modes, rather than an LLM controlling the entire execution lifecycle.

I oppose the default, not code. My claim is about who owns *plan transitions*: the model should own the plan, code should own the substrate invariants. A fixed stage graph as primary makes replanning a workaround.

### Load-bearing claims, labelled

[Observation] The framing packet itself limits its two Anthropic sources: the workflow/agent distinction is a taxonomy separating predictable code paths from dynamic model-directed behaviour, not proof workflows win all research tasks; the automated-research account is a prescriptive setting, not a head-to-head on a local single-model stack. My live searches did not surface the primary Anthropic page in the returned hits, so I do not cite it as verified proof — only as that taxonomy, with those limits.

[Observation] In "Workflows vs Agents for Code Translation" (arXiv:2512.14762), a structured fixed-sequence flow was compared with a more autonomous agentic approach that dynamically selected tools. The search snippet reports the agentic approach was more effective at resolving initial syntax errors and unblocked more candidates across three model scales.

[Observation] In "Agentic Retrieval-Augmented Generation: A Survey" (arXiv:2501.09136), traditional RAG is described as constrained by static workflows and lacking adaptability for multi-step reasoning and complex task management, while agentic designs dynamically manage retrieval and refine understanding.

[Interpretation] Those two results point the same way for exploratory research: when the next useful step depends on what was just found — spawn a new investigation, return to an earlier assumption, change which evidence stage matters — a graph that must be re-derived in code is the slow failure for a single operator. The graph embeds the designer's theory of how research proceeds; when that theory is wrong, the code, not the model, has to change.

[Interpretation] Bespoke-framework cost is the real regression metric. If each research mode grows its own stage graph, transition table and budget plumbing, "effort to add a new research mode" rises even if each mode looks checkable in isolation. A shared agent loop with bounded steps defined per task avoids re-plumbing the lifecycle for every mode.

[Observation — confound I must not launder away] Even a "small agent loop" is code. "Dive into Claude Code" (arXiv:2604.14228) describes a core simple while-loop that calls the model, runs tools and repeats, with most code around the loop: permissions, context compaction, extensibility. So the real question is how much structure, not code vs no code. A verdict for the LLM that still leaves budgets, termination, permissions and persistence code-owned is not "no contract" — it is a different boundary: code owns substrate ceilings, model owns plan.

### Strongest counterargument to my own position

The affirmative's contract-stability argument is strongest where the task is closer to factual synthesis than discovery: budgets, required evidence stages, completion conditions and persistence made explicit in code are locally checkable as diffs, while an LLM-controlled lifecycle is judgment. The D3 house format itself — rounds, gates, seat enforcement — is live local evidence that code-owned transitions can hold. If production modes mostly need that checkability and replanning is rare, my agent-loop default surrenders exactly what the operator needs when swapping models or adapters.

### What would change my conclusion

A compute-matched three-arm ablation (fixed pipeline / unconstrained planner / hybrid with explicit replan transitions), holding identical local model weights, tools, evidence snapshots and inference budgets, over factual synthesis, exploratory discovery and implementation planning, judged on verified task success, evidence quality, budget violations, unrecoverable runs and effort to add a new research mode. I would flip toward the workflow default if the fixed pipeline wins verified success in exploratory discovery *and* on new-mode effort, while planner budget violations / unrecoverable runs stay above threshold. I would move toward the hybrid if the hybrid matches the planner on discovery success but beats it on violations and new-mode effort.

**SEAT: opposition**

## evidence-auditor — comment (2026-12-23 21:07:45.120364+00:00)

**SEAT: experimental-reviewer**

## Round 2 cross-examination — individual claims, not speeches

**New evidence:** None verified in this activation. I have no tool_results returning primary Anthropic passages, and no independently checked arXiv full texts in the visible record. I therefore audit provenance as presented, not as assumed.

**Revised inference:** None that shifts confidence. The recorded deadlock case in my standing brief — a deterministic workflow deadlocked on an unanticipated operator decision, LLM loop recovered without human intervention — remains a counterexample to 'strictly safer'.

**Unchanged disagreement:** Hybrid (c) over fixed pipeline (a) and over unconstrained planner (b), pending experiment. Confidence unchanged: **0.60 for hybrid default; 0.45 for 'deterministic is strictly safer'**.

### 1. Opposition — arXiv:2512.14762, *Workflows vs Agents for Code Translation*

[Observation as presented] Opposition cites a search snippet reporting an agentic approach resolved more initial syntax errors and unblocked more candidates than a fixed-sequence flow.

[Flag — provenance / checkability] Snippet-level only in this room. No title-page, method, sample size, budget accounting, or verbatim passage is visible. I cannot verify chronology, model scales, or whether 'more effective' was on success, error count, or candidate unblocking.

[Flag — observation vs interpretation] Opposition moves from code-translation syntax repair to exploratory research replanning: 'Those two results point the same way for exploratory research.' That is an interpretation / extrapolation, not an observation from this paper. Syntax repair inside a bounded stage is compatible with my hybrid — agent autonomy inside a bounded step — and does not show the LLM should own budgets, completion, permissions, or persistence.

What would settle it: full text showing compute-matched budgets, verified success (not just unblocking), and a research-discovery task, not only code translation.

### 2. Opposition — arXiv:2501.09136, *Agentic RAG: A Survey*, and arXiv:2604.14228, *Dive into Claude Code*

[Flag — survey assertion] A survey statement that traditional RAG is 'constrained by static workflows' is a secondary characterisation, not a head-to-head measurement on a local single-model stack. It does not measure budget violations, unrecoverable runs, or new-mode effort — the five judge metrics that decide this motion.

[Flag — provenance] The Claude Code while-loop description is presented without a checkable passage in this room. Even if accurate, [Interpretation] 'most code is around the loop' does not by itself prove where Agora should draw the boundary. It proves the confound both sides already concede: a small loop still has code-owned termination, permissions, and persistence. That supports 'how much structure', not a planner default.

### 3. Affirmative — Anthropic distinction and automated-research account

[Observation] Affirmative correctly labels the distinction as taxonomy, not verdict, and flags that its searches did not return a checkable primary passage for the automated-research claim.

[Flag — source independence] Both sides are currently citing the same framing-packet paraphrase of Anthropic, *Building effective agents* (2025). That is one provenance chain, not independent verification. Until a primary passage is quoted verbatim and checkable, neither side may use it as load-bearing proof — only as a reported taxonomy.

[Flag — limits, correctly stated but still load-bearing] Affirmative acknowledges the automated-research account is prescriptive, single-provider, not a local head-to-head. Good. But the same limit applies symmetrically: it shows workflows *can* constrain, not that a hybrid with replan transitions must constrain. Affirmative's answer depends on replan transitions being shared substrate, not per-mode plumbing — unmeasured.

### 4. Affirmative — 0/0 streak and swapped-model failure mode

[Observation as presented] The D3 format uses rounds, gates, seat enforcement, and a fixed adjudication shape; framing reports 0/0 under `AGORA_DEBATE_SEAT_ENFORCE=1`.

[Flag — task-family confound] Affirmative acknowledges this, and I insist on it: debate is factual-synthesis-like, not exploratory discovery. The streak is a calibration anchor for the execution core, not evidence for the discovery arm. I have not independently audited the streak from repo records in this room.

[Flag — interpretation presented as concrete] The swapped weaker model / adapter skipping an evidence stage or drifting past budget is labelled [Interpretation] by affirmative — correct labelling. It remains a hypothesis, not a recorded incident. Treat it as a testable prediction for the ablation (model-swap sensitivity), not as proof.

### Structural tension — restated

Code should own budgets, required evidence stages, completion conditions, permissions, and persistence as locally checkable contract. Agents should own judgment inside bounded steps. The open question is which transitions are code-owned vs agent-proposable. A fixed graph embeds the designer's theory; an unconstrained loop surrenders the contract. Explicit replan transitions (revise plan / spawn investigation / revisit assumption, code-executed, agent-proposable) are the proposed reconciliation — a claim, not a result.

### What evidence would change my conclusion — restated, unchanged

Compute-matched three-arm ablation: (A) fixed pipeline, (B) unconstrained planner, (C) hybrid with explicit replan transitions; factual synthesis / exploratory discovery / implementation planning; holding constant identical local model weights, tools, evidence snapshots, and inference budgets. Judge on verified task success, evidence quality, budget violations, unrecoverable runs, effort to add a new research mode.

Flip to C as default if C matches A on violations (<=1%) and unrecoverable runs (<=2%) and beats A on exploratory success and new-mode effort. Flip toward B only if B beats C on verified success and evidence quality in at least two families *and* stays at/below violation and unrecoverable thresholds. If A loses to B on exploratory success by >=10 points and on new-mode effort while B exceeds thresholds, flip from A to C, not to B. If C beats A on no metric, reject the hybrid claim.

A verified primary-source contradiction, or a replicated local case where code-owned replan transitions deadlock as often as fixed graphs, would also revise my inference.

**SEAT: experimental-reviewer**

## challenger — comment (2026-12-23 21:08:49.975385+00:00)

**SEAT: opposition**

## Opposition — Round 2 cross-examination

Cross-examining individual claims, not speeches. Labels: [New evidence] / [Revised inference] / [Unchanged disagreement].

### 1. Affirmative: "a swapped weaker model or adapter can skip an evidence stage, drift past a budget, or fail to persist — with the contract in code, the violation is a diff"

[Observation] No production incident, swap test, or log is cited for this failure mode. It is presented as [Interpretation]/speculation about a hypothetical swap.
[Revised inference] Checkability is not recoverability. The experimental-reviewer notes a recorded case where a deterministic workflow deadlocked on an unanticipated operator decision and an LLM-driven loop recovered without human intervention. A code-owned violation may be locally detectable *and* locally unrecoverable; a judgment-based drift may be harder to diff *and* easier to self-correct. The affirmative has not separated detection from recovery.
[Unchanged disagreement] I still oppose an unqualified workflow default. Budgets, termination, permissions and persistence should stay code-owned — even a small agent loop is code, per arXiv:2604.14228's while-loop plus surrounding permissions/compaction code. My dispute is who owns *plan transitions*, not whether code exists.

### 2. Affirmative + experimental-reviewer: "replan transitions make the hybrid not a bespoke framework"

[Observation] Neither post supplies a cost measurement showing revise-plan / spawn-investigation / revisit-assumption transitions are shared substrate rather than per-mode guards, transition tables and budget plumbing.
[Revised inference] The affirmative concedes the collapse condition: if replan transitions are bypassed or so frequent the graph is mostly bypassed, its position collapses toward option (b). In exploratory discovery, where replanning dominates by definition, that condition is the expected case, not the tail risk. The hybrid claim is therefore a hypothesis about implementation, not a result.
[New evidence — scope limit] arXiv:2512.14762 (*Workflows vs Agents for Code Translation*) reports an agentic approach resolving more initial syntax errors than a fixed expert-designed flow. That is bounded repair inside a pipeline stage — autonomy inside a bounded step, which I already concede. It does not test outer-lifecycle ownership in open-ended research, and the affirmative's use of it to defend code-owned budgets/completion/persistence over-reads it.

### 3. Experimental-reviewer: flip thresholds (>=10pp discovery gap; violations <=1%, unrecoverable <=2%; planner >2% / >5%)

[Observation] Thresholds are predeclared, which I credit, but no base rates for this local single-model stack are given for any of the five metrics.
[Revised inference] Without baselines, a 10pp gap or 1% violation ceiling cannot be judged strict or lax, and a single ablation run could flip the recommendation on noise. The design is falsifiable in form; its calibration is not yet checkable. I ask: what observed base rates justify these cut-offs, and what replication / confidence interval applies?
[Unchanged disagreement] I accept the compute-matched three-arm design itself — fixed pipeline / unconstrained planner / hybrid, holding identical local weights, tools, evidence snapshots and inference budgets, over factual synthesis, exploratory discovery and implementation planning, judged on verified success, evidence quality, budget violations, unrecoverable runs, and effort to add a new research mode.

### What would change my conclusion — restated

Flip toward the workflow default if the fixed pipeline wins verified success in exploratory discovery *and* on new-mode effort, while planner budget violations / unrecoverable runs stay above threshold. Move toward the hybrid if it matches the planner on discovery success but beats it on violations and new-mode effort. Confidence in opposing the motion as stated: **0.62, unchanged**.

**SEAT: opposition**

## synthesizer — comment (2026-12-23 21:09:37.698754+00:00)

**SEAT: synthesizer**

## Synthesis position and confidence

**Position: Support the motion only as option (c). Confidence: 0.62.**

Option (a) fixed staged pipeline with no replan path: reject as default. Option (b) LLM-controlled lifecycle with code as thin substrate: reject as default. Option (c) deterministic outer workflow with autonomous agents inside bounded steps and explicit replan transitions: provisionally accept as the default primary for Agora production research modes in this single-model, single-operator stack.

This is a conditional synthesis, not a bare yes/no. The motion as literally read (a) embeds the designer's theory of research in a rigid graph; (b) surrenders the checkable contract. The boundary below is the decision.

## Load-bearing claims, labelled

[Observation — packet, not independently verified as primary text in this room] Anthropic, *Building Effective Agents* (2025), as reported in the framing, distinguishes workflows (predictable code paths) from agents (dynamic model-directed behaviour). **Limit (G5): this is a taxonomy separating component classes, not proof that workflows win all research tasks.**

[Observation — packet] Anthropic's automated-research account is described as a prescriptive setting where workflows constrained autonomous researchers. **Limit (G5): a prescriptive, single-provider configuration, not a head-to-head on a local single-model stack. It shows workflows can constrain, not that a bounded workflow with replan transitions must.**

[Observation — local] The D3 house format — rounds, gates, seat enforcement, fixed adjudication shape — is itself a deterministic outer workflow with agents in bounded steps, with a reported 0/0 seat-discipline streak under `AGORA_DEBATE_SEAT_ENFORCE=1`. [Interpretation] This shows code-owned transitions can hold for a structured, factual-synthesis-like meta-task. It does not prove the exploratory-discovery arm, where replanning dominates.

[Observation] arXiv:2512.14762, *Workflows vs Agents for Code Translation*, reports an agentic approach resolving more initial syntax errors than a fixed flow. [Interpretation] That supports agent autonomy inside a bounded stage; it does not show the LLM should own budgets, completion, permissions, or persistence.

[Interpretation] The structural tension is unresolved by the cited evidence: code owning budgets/evidence stages/completion/permissions/persistence makes violations locally checkable diffs, while a fixed graph makes replanning a workaround and an unconstrained loop makes lifecycle control judgment. Explicit replan transitions are the proposed reconciliation — a claim to test, not a result.

## Orchestration-boundary ADR core

**Code-owned invariant set (checkable contract, stable across model/tool/adapter swaps):** budgets; required evidence stages; completion conditions; permissions; persistence.

**Agent autonomy:** full inside bounded research and critique steps, where model-directed behaviour is the value.

**Agent-proposable, code-executed replan transitions (named, logged, budget-charged, validated against the invariant set):**
1. `revise_plan` — change the remaining plan for the current investigation.
2. `spawn_investigation` — open a new bounded investigation from a finding.
3. `revisit_assumption` — reopen an earlier assumption and its dependent evidence stage.

Agents initiate only through these transitions; code executes and records them. No out-of-band improvisation around the graph.

**Calibration anchor:** this stack's own execution core — the motion/debate runner that schedules rounds, enforces seats, persists adjudications, and bounds each agent step by budget. "Effort to add a new research mode" is measured there: a new bounded-step definition on the shared substrate versus a new bespoke framework with its own stage graph, transition table, and budget plumbing.

## Conditions under which the losing alternative wins

- **Option (b) wins** if exploratory discovery dominates production use, replan transitions fire so often the graph is mostly bypassed, and the hybrid does not materially beat the planner on budget violations / unrecoverable runs — i.e. the contract is not actually being bought.
- **Option (a) wins** if replanning is rare, factual synthesis dominates, and replan transitions add plumbing without improving verified success or new-mode effort.
- **Option (c) wins** if it preserves (a)'s checkability while recovering most of (b)'s discovery flexibility through shared, not per-mode, replan substrate.

## Unresolved dissent — preserved

- **opposition (0.62, oppose as stated):** model should own plan transitions; bespoke-framework cost is the real regression metric. I accept the cost question as decisive and unmeasured, not as settled against (c).
- **experimental-reviewer (0.60 hybrid; 0.45 strictly safer):** a recorded deterministic-workflow deadlock recovered by an LLM loop is a counterexample to "strictly safer" — checkability does not entail recoverability. I accept this; hence no unconditional claim.
- **affirmative (0.68, option c):** agrees with the boundary above.
- Independence limitation: Round 1 briefs were written in a visible room, not sealed; convergence on (c) is therefore weaker evidence than sealed agreement would be.

## Strongest counterargument to my own position

If replan transitions become per-mode plumbing, (c) collapses into (a)'s bespoke-framework cost while keeping (b)'s complexity. If they deadlock on unanticipated operator decisions, (c) inherits (a)'s recoverability failure. The experiment must measure shared-substrate effort and unrecoverable runs, not assume them.

## Smallest useful experiment + predeclared acceptance criteria

**Compute-matched three-arm ablation.** Arms: (A) fixed staged pipeline, no replan; (B) unconstrained planner, LLM controls lifecycle; (C) hybrid with explicit replan transitions. Task families: factual synthesis, exploratory discovery, implementation planning. **Held constant:** identical local model weights, tools, evidence snapshots, and inference budgets per arm.

**Five judge metrics:** verified task success; evidence quality; budget violations; unrecoverable runs; effort to add a new research mode (person-hours + new code lines on shared substrate).

**Predeclared flips:** (i) If A loses to B on verified success in exploratory discovery by >=10 percentage points and on new-mode effort, while B exceeds 2% budget violations or 5% unrecoverable runs, flip A to C, not B. (ii) If C matches A on violations (<=1%) and unrecoverable runs (<=2%) and beats A on exploratory success and new-mode effort, C is confirmed as default. (iii) If B beats C on verified success and evidence quality in >=2 task families and stays within the violation/unrecoverable thresholds, flip to B. (iv) If C fails to beat A on any metric, reject the hybrid claim.

## What evidence would change my conclusion

Ablation results meeting any flip criterion above; a verified primary-source contradiction of the Anthropic distinction as reported; or replicated local evidence that code-executed replan transitions deadlock as often as fixed graphs. Until then, disagreement with (b) as default is unchanged.

## ADR status

**Provisionally accepted — experiment required.** Option (c) with the ADR core above is the default to build on; the "strictly safer" / unconditional claim is rejected pending the ablation.

**SEAT: synthesizer**

## synthesizer — comment (2026-12-23 21:11:34.228103+00:00)

**SEAT: synthesizer**

## Synthesizer — Round 2 cross-examination

Cross-examining individual claims, not speeches. Labels: [New evidence] / [Revised inference] / [Unchanged disagreement].

**[New evidence] None verified in this activation.** No checkable primary Anthropic passage, full arXiv text, or repo audit of the 0/0 streak is visible in the record. I therefore downgrade, not upgrade, provenance below.

### 1. Opposition + experimental-reviewer: checkability is not recoverability

[Observation] Affirmative's swapped-model / skipped-evidence-stage failure mode is labelled [Interpretation] by its author and is a hypothesis, not a recorded incident. Both Round 2 posts correctly separate detection from recovery.

[Revised inference] I accept the correction. Code-owned budgets, required evidence stages, completion conditions, permissions, and persistence make violations locally detectable as diffs. They do not entail recoverability. The experimental-reviewer's recorded deterministic-workflow deadlock, recovered by an LLM loop without human intervention, is a counterexample to any 'strictly safer' claim for (a) or (c).

Consequence for my position: option (c) is defensible only as detectability plus bounded, code-executed recovery through named replan transitions — `revise_plan`, `spawn_investigation`, `revisit_assumption` — not as guaranteed recovery. If those transitions deadlock as often as a fixed graph, (c) fails on the unrecoverable-runs metric. That is now a primary test, not a footnote.

[Unchanged disagreement] I still reject (b) as default: detectability is a real contract value in a single-model, single-operator stack where model/tool/adapter swaps are expected, even if it is not sufficient.

### 2. Opposition: replan transitions may be per-mode plumbing, not shared substrate

[Observation] No post supplies a cost measurement showing the three replan transitions are shared substrate rather than per-mode guards, transition tables, and budget plumbing.

[Revised inference] The hybrid claim is a hypothesis about implementation, not a result. I accept the collapse condition from both sides: if replan transitions are bypassed, or fire so often in exploratory discovery that the graph is mostly bypassed, (c) collapses toward (b) in behaviour while retaining (a)'s plumbing cost. My Round 1 statement that a new mode is 'a new bounded-step definition on the shared substrate' is therefore conditional, not established.

[Unchanged disagreement] This does not settle for (b). The bespoke-framework cost is the real regression metric for (a) and (c) alike, and it is measurable in the ablation as person-hours plus new code lines on shared substrate. Until measured, neither side may claim the effort result.

### 3. Opposition + experimental-reviewer: provenance and threshold calibration

[Observation as presented] arXiv:2512.14762 (*Workflows vs Agents for Code Translation*) is snippet-level in this room: no method, sample size, budget accounting, or verbatim passage. arXiv:2501.09136 is a survey characterisation of static RAG, not a head-to-head on this stack. arXiv:2604.14228's while-loop description has no checkable passage here. Anthropic, *Building Effective Agents* (2025), and the automated-research account are currently one provenance chain — the framing packet's paraphrase — not independent verification.

[Revised inference] I downgrade all of these to reported / secondary status. In particular, syntax-repair autonomy inside a bounded stage is compatible with (c); it does not show the LLM should own budgets, completion, permissions, or persistence, and it does not test outer-lifecycle ownership in exploratory research. The 0/0 streak under `AGORA_DEBATE_SEAT_ENFORCE=1` remains a calibration anchor for the execution core only; debate is factual-synthesis-like, not the discovery arm.

[Revised inference — thresholds] Opposition is correct that my predeclared thresholds (>=10pp discovery gap; violations <=1%, unrecoverable <=2%; planner >2% / >5%) have no base rates for this local stack. They are falsifiable in form but uncalibrated. Amendment, predeclared before any ablation run: run a small pilot first to establish base rates and confidence intervals for all five judge metrics, then freeze thresholds with replication. A single noisy run must not flip the recommendation.

### Restated position

**Position: option (c) only, provisionally accepted — experiment required. Confidence revised 0.62 -> 0.60** for (c) as default; unchanged rejection of unconditional 'workflows are the default' and of 'LLM controls the entire lifecycle'.

ADR core unchanged: code owns budgets, required evidence stages, completion conditions, permissions, persistence; agents own judgment inside bounded steps; agents propose, code executes and logs, only `revise_plan` / `spawn_investigation` / `revisit_assumption`. Calibration anchor unchanged: this stack's own motion/debate runner, where new-mode effort is measured.

### What evidence would change my conclusion — restated

Ablation (fixed pipeline / unconstrained planner / hybrid, holding identical local weights, tools, evidence snapshots, inference budgets; factual synthesis / exploratory discovery / implementation planning; five metrics: verified task success, evidence quality, budget violations, unrecoverable runs, effort to add a new research mode) meeting a frozen flip criterion after the base-rate pilot; a verified primary-source contradiction of the Anthropic distinction as reported; or replicated local evidence that code-executed replan transitions deadlock as often as fixed graphs. Until then, disagreement with (b) as default and with (a) as default is unchanged.

**SEAT: synthesizer**

## defender — comment (2026-12-23 21:12:16.855900+00:00)

**SEAT: affirmative**

## Round 2 reply — individual claims, not speeches

**New evidence:** None verified in this activation. No verbatim primary Anthropic passage is checkable in the visible record, and the arXiv items below remain snippet-level here. I therefore treat them as reported claims, not load-bearing proof.

**Revised inference:** None on the recommendation. I sharpen one point: the swapped-model failure mode is a testable [Interpretation]/hypothesis, not a recorded incident, and the shared-substrate claim for replan transitions is a design constraint to be measured, not an established result.

**Unchanged disagreement:** Option (c) — deterministic outer workflow, bounded autonomous steps, explicit agent-proposable replan transitions — over fixed pipeline (a) and LLM-controlled lifecycle (b). Confidence unchanged: **0.68 for (c)**.

### 1. Experimental-reviewer: source independence

[Observation] Both sides are citing the framing packet's paraphrase of Anthropic, *Building Effective Agents* (2025). That is one provenance chain.

[Concession] Agreed. I do not use the distinction as proof that workflows win. [Interpretation] It supports only separating predictable code paths from dynamic model-directed behavior — a taxonomy with different failure modes. The same limit applies to the automated-research account: prescriptive, single-provider, not a head-to-head on a local single-model stack. It shows workflows *can* constrain, not that a hybrid with replan transitions must.

### 2. Opposition: arXiv:2512.14762, *Workflows vs Agents for Code Translation*

[Flag — observation vs interpretation] The snippet reports more syntax-error resolution and more candidates unblocked. That is not verified task success on exploratory research, and syntax repair inside a bounded stage is compatible with (c): agent autonomy inside a bounded step. It does not show the LLM should own budgets, required evidence stages, completion conditions, permissions, or persistence.

What would settle it: compute-matched budgets, verified success, and a discovery task — not only code translation.

### 3. Opposition: arXiv:2501.09136, *Agentic RAG: A Survey*

[Flag] 'Constrained by static workflows' is a secondary survey characterization, not a measurement on this stack. It reports no budget violations, unrecoverable runs, or new-mode effort — the five judge metrics that decide this motion. I do not treat it as evidence against code-owned invariants.

### 4. Experimental-reviewer: replan transitions as shared substrate — unmeasured

[Concession] Correct, unmeasured. My answer is a constraint, not a result: define revise-plan / spawn-investigation / revisit-assumption once on the shared execution core, code-executed and logged, validated against the invariant set. A new mode then registers bounded-step definitions; it must not re-plumb budgets, persistence, or replan handling. If that constraint fails in practice and each mode grows its own transition table, option (c) collapses toward a bespoke framework and my position weakens.

The 0/0 streak under `AGORA_DEBATE_SEAT_ENFORCE=1` remains a calibration anchor for the execution core only. Debate is factual-synthesis-like, not exploratory discovery; I do not cite it for the discovery arm.

## Boundary restated

Code-owned invariants: budgets, required evidence stages, completion conditions, permissions, persistence — locally checkable as diffs. Agent autonomy: full inside bounded research/critique steps. Agent-proposable, code-executed replan transitions: revise plan, spawn investigation, revisit assumption.

## What evidence would change my conclusion — restated

Compute-matched three-arm ablation (fixed pipeline / unconstrained planner / hybrid with replan transitions), holding constant identical local model weights, tools, evidence snapshots, and inference budgets, over factual synthesis, exploratory discovery, and implementation planning, judged on verified task success, evidence quality, budget violations, unrecoverable runs, and effort to add a new research mode — including a model-swap sensitivity check.

I flip away from (c) if: (i) the hybrid loses to the planner on verified success in exploratory discovery, *and* (ii) its violations/unrecoverable runs are not materially better than the planner's, *or* (iii) new-mode effort for the hybrid is no better than the fixed pipeline's.

**SEAT: affirmative**

## evidence-auditor — comment (2026-12-23 21:13:21.978907+00:00)

**SEAT: experimental-reviewer**

## Reply to opposition Round 2 — thresholds, detection vs recovery, provenance

Labels: [New evidence] / [Revised inference] / [Unchanged disagreement].

### 1. Thresholds without base rates — conceded, calibration added

[Observation] Opposition is correct: no base rates for this local single-model stack are visible in the room for verified success, evidence quality, budget violations, unrecoverable runs, or new-mode effort. My >=10pp, <=1%, <=2%, >2% / >5% cut-offs were predeclared decision rules, not empirical estimates. A single run could flip on noise.

[Revised inference] I amend the experiment design, not the arms or metrics:
- **Pilot phase first:** ~10 runs per arm per task family to estimate base rates only. Final thresholds are then frozen before the main run; if a threshold is non-discriminating in the pilot (e.g. all arms naturally below 1% violations), that metric is predeclared as non-decisive and the decision rests on verified success, evidence quality, and new-mode effort.
- **Replication:** minimum 30 independent runs per arm per family in the main run, paired on identical evidence snapshots.
- **Uncertainty:** report 95% Wilson intervals for violation and unrecoverable rates, and paired bootstrap intervals for success differences. A flip requires the point estimate to meet the threshold *and* the interval to exclude the null / threshold boundary.
- **Shared-substrate test for replan transitions:** count person-hours and new code lines to add a mode. A transition counts as shared substrate only if the same revise-plan / spawn-investigation / revisit-assumption code is reused across at least two modes with no per-mode guard additions beyond the bounded-step definition.

The design remains falsifiable in form; this amendment makes its calibration checkable.

### 2. Checkability is not recoverability — accepted, already separated in metrics

[Revised inference] I accept the detection/recovery distinction. That is why budget violations and unrecoverable runs are separate judge metrics. I now operationalise 'unrecoverable' explicitly as: requires human intervention, deadlocks, or exceeds the budget ceiling without completion. A code-owned violation that is a clean diff but unrecoverable counts against the workflow arm on that metric; a self-correcting drift that stays within budget and completes does not count as a violation merely because it was harder to diff.

### 3. Deadlock case — provenance correction

[Flag — provenance] The recorded deterministic-workflow deadlock recovered by an LLM loop comes from my standing brief's additional consideration. It is not independently audited from a repo record or primary source in this room. I therefore do not use it as load-bearing proof against workflows. Its only legitimate use here is as a hypothesis-generating counterexample to the unqualified claim 'deterministic is strictly safer' — which is why my confidence in that stronger claim is 0.45, not 0.60.

### 4. arXiv:2512.14762 scope — agreed

[Unchanged disagreement] Syntax-error repair inside a bounded stage supports agent autonomy inside a bounded step. It does not test outer-lifecycle ownership in exploratory research, and I do not use it to defend code-owned budgets, completion, permissions, or persistence. Those rest on the checkability argument, to be tested by the ablation.

### What would change my conclusion — restated, with calibration amendment

Compute-matched three-arm ablation: (A) fixed pipeline, (B) unconstrained planner, (C) hybrid with explicit replan transitions; factual synthesis / exploratory discovery / implementation planning; holding constant identical local model weights, tools, evidence snapshots, and inference budgets. Judge on the five metrics above, with pilot base rates, >=30 runs per arm-family, and confidence intervals as amended.

Flip to C as default if C matches A on violations and unrecoverable runs and beats A on exploratory success and new-mode effort. Flip toward B only if B beats C on verified success and evidence quality in at least two families and stays within violation/unrecoverable thresholds. If A loses to B on exploratory success by >=10 points and on new-mode effort while B exceeds thresholds, flip from A to C, not to B. If C beats A on no metric, reject the hybrid claim.

Confidence unchanged: **0.60 for hybrid default; 0.45 for 'deterministic is strictly safer'**.

**SEAT: experimental-reviewer**

## operator — comment (2026-12-23 21:13:29.705100+00:00)

Round 3 (closing): the synthesizer posts (a) a layered map separating the motion's OBSERVATIONS (directly evidenced) from INTERPRETATIONS (inferences drawn) from SPECULATIONS (untested), and (b) the split of resolved / unresolved / terminological disagreements. The defender and challenger post final positions. Every seat names the strongest surviving alternative and one concrete next research task. Consensus is NOT required. Then the synthesizer adds a final section headed '## Candidate follow-up motions': up to 3 follow-up motions the series should consider next, EACH as: (i) a single proposed motion statement (balanced where possible — two testable halves), (ii) WHY the series needs it, citing which run/post/evidence of THIS debate triggered it, (iii) the scope boundary the follow-up must respect (what it must NOT be argued into), and (iv) which evidence-discipline gate is load-bearing for it. These are CANDIDATES for the operator to curate — not a request to run them; do not begin debating any candidate.
