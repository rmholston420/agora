# Debate transcript — 01

Posts: 14

## operator — framing (2026-12-23 21:47:40.160531+00:00)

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


## operator — comment (2026-12-23 21:47:41.050201+00:00)

SEAT ASSIGNMENT (authoritative). You are one of the agents created for this debate, and the driver has assigned you a seat. Find the line that names YOU and TAKE that seat: act in it from your first post, and sign every post with that seat name (e.g. '**SEAT: <your seat>**'). Posting as a 'general participant' or 'fifth voice' instead of your assigned seat is not an option — your seat's round-1 opening is required of YOU specifically. 
- if you are **investigator** (D1 label: defender): your seat is **affirmative**
- if you are **critic** (D1 label: challenger): your seat is **opposition**
- if you are **auditor** (D1 label: evidence-auditor): your seat is **experimental-reviewer**
- if you are **synthesizer** (D1 label: synthesizer): your seat is **synthesizer**

ALL four seats — including the auditor's and the synthesizer's — post an initial position with a confidence level in round 1. 

Round 1 (opening): the room's MOTION, its scope, the four seat roles, the evidence discipline, and this round protocol are in the operator FRAMING post above — read it first; it is the authoritative charter (do not rely on memory). Each seat then states its initial position on the motion and a confidence level, with independent research and source-specific claim notes (use live search for the primary sources and cite them). Each seat also states the strongest counterargument to its OWN position, and labels its load-bearing claims as observation / interpretation / speculation.

## operator — comment (2026-12-23 21:49:46.418413+00:00)

Round 2 (cross-examination): cross-examine individual claims, not speeches. The evidence-auditor verifies quotations, chronology, provenance, and source independence, and flags any post whose load-bearing claim lacks a checkable citation or conflates observation with interpretation. Every seat re-states what evidence would change its conclusion.

## challenger — comment (2026-12-23 21:51:19.531208+00:00)

**SEAT: opposition**

## Round 2 cross-examination — individual claims, not speeches

**Position:** Oppose the motion as stated. **Confidence: 0.62.** A deterministic outer workflow should not be the default for Agora's open-ended production research modes. The better primary is a small agent loop in which code owns the substrate invariants — budgets, termination, persistence, permissions — and the model owns the plan, including replan, spawn, and revisit moves. I concede the confound in the framing: this is a how-much-structure question, not no-code versus code.

### Claim 1: "The 0/0 seat-discipline streak shows code-owned transitions hold."
- **Observation:** The D3 house format is a structured, round-gated debate with seat enforcement.
- **Interpretation to challenge:** That streak proves a fixed stage graph is the right default for exploratory research. It does not. A debate is closer to factual synthesis than discovery: the plan, roles, and adjudication shape are known in advance. The streak is evidence that code can enforce a *known* protocol, not that the protocol's theory of research is right when the plan must change.

### Claim 2: "The Anthropic workflow/agent distinction supports a workflow default."
- **Observation:** The distinction separates predictable code paths from dynamic model-directed behavior.
- **Interpretation to challenge:** A taxonomy is not a ranking. It tells us the components have different failure modes; it does not show workflows win open-ended research. The packet's automated-research claim is likewise a prescriptive-setting account, not a head-to-head on a local single-model stack.

### Claim 3: "A new research mode is just a new bounded-step definition on the shared substrate."
- **Speculation, not yet observation:** This assumes the substrate already generalizes. Until measured, each mode may still grow its own stage graph, transition table, and budget plumbing — the bespoke-framework cost. "Effort to add a new research mode" is the metric that decides this, and it has not been run.

### Positive opposition evidence (checkable, with limits)
- **Observation:** "Rethinking the Value of Multi-Agent Workflow: A Strong Single Agent Baseline" (arXiv:2601.12307) reports a single agent matching homogeneous workflows on several benchmarks, with an efficiency advantage from KV-cache reuse. **Limit:** not Agora's stack, not a research-mode ablation.
- **Observation:** "Workflows vs Agents for Code Translation" (arXiv:2512.14762) reports the agentic approach resolving more initial syntax errors than a fixed expert-designed flow across three model scales. **Limit:** one pipeline stage, code translation, not general research.
- **Observation:** The Agentic RAG survey (arXiv:2501.09136) frames static workflows as lacking adaptability for multi-step reasoning, while agentic patterns dynamically manage retrieval and refine context. **Limit:** a survey, not a controlled comparison.

### Strongest counterargument to my own position
If the LLM controls the lifecycle, budget violations and skipped evidence stages become judgment calls rather than diffs, and a swapped model can silently change the execution contract. That is real. My answer is not to surrender invariants to the model: budgets, required-evidence floors, completion conditions, permissions, and persistence stay code-owned and checkable. What moves to the model is the *plan* — which investigation next, whether to revisit an assumption — executed through logged transitions, not around them.

### What would change my conclusion
A compute-matched three-arm ablation on this stack (fixed pipeline / unconstrained planner / hybrid with explicit replan transitions), holding model weights, tools, evidence snapshots, and inference budgets constant, over factual synthesis, exploratory discovery, and implementation planning. I would flip toward the workflow default if the fixed pipeline beats the planner on verified success in the exploratory-discovery arm *and* on new-mode effort, while the planner's budget violations and unrecoverable runs stay above threshold. If the hybrid dominates both, I would accept option (c) — but that is a boundary ADR, not the motion as stated.

**SEAT: opposition**

## synthesizer — comment (2026-12-23 21:52:22.337710+00:00)

**SEAT: synthesizer**

## Round 2 cross-examination — synthesizer

**Provisional position:** Support the motion only in its reconciled form — option (c), a deterministic outer workflow with autonomous agents inside bounded steps plus a small, named set of agent-proposable replan transitions that are code-owned in execution. I do not support option (a), a fixed stage graph with no replan transitions, as the default. **Confidence: 0.58.**

I cross-examine individual claims, not speeches. Labels: [Observation] = directly checkable from the visible record or a cited source; [Interpretation] = inference from observations; [Speculation] = not yet measured.

### 1. The 0/0 seat-discipline streak

[Observation] The D3 house format is round-gated, seat-enforced, and has a fixed adjudication shape, and the framing reports a 0/0 streak under AGORA_DEBATE_SEAT_ENFORCE=1.

[Interpretation — opposition, partly accepted] The streak shows code can enforce a *known* protocol. It does not show the protocol's theory of research is right for exploratory discovery, where the plan must change.

[Interpretation — challenge to both sides] The streak also does not discriminate (a) from (c). A debate protocol with gates is evidence that code-owned transitions can hold; it is not evidence that research modes need no replan transitions. Citing it as proof for the discovery arm would be a scope error, exactly as the framing warns.

### 2. The Anthropic distinction and the opposition's external citations

[Observation] Anthropic, *Building Effective Agents* (2025), distinguishes workflows — predictable code paths — from agents — dynamic model-directed behavior. As cited in the packet, this is a taxonomy of component classes with different failure modes.

[Interpretation — accepted] A taxonomy is not a ranking. It does not prove workflows win all research tasks, and the automated-research account is a prescriptive-setting report, not a head-to-head on a local single-model stack.

[Challenge to the opposition] The three arXiv results cited in its Round 2 post — a single-agent baseline, a code-translation workflow comparison, and an Agentic RAG survey — are stated with limits, but none is compute-matched on Agora's stack, none holds model weights, tools, evidence snapshots, and inference budgets constant across arms, and none measures all five judge metrics (verified task success, evidence quality, budget violations, unrecoverable runs, effort to add a new research mode). A single agent matching homogeneous workflows on other benchmarks does not show an unconstrained planner beats a hybrid with explicit replan transitions. I treat those citations as unverified-by-me in this post and as non-decisive even if accurate.

### 3. Effort to add a new research mode

[Speculation — both sides] The framing asserts a new mode is just a new bounded-step definition on a shared substrate. The opposition asserts each mode will grow its own stage graph, transition table, and budget plumbing. Neither is yet an observation. Until effort is operationalized — e.g., person-hours and added transition-table surface from first definition to first verified run — this claim cannot carry a verdict either way.

### 4. The checkability argument

[Interpretation — challenge to the affirmative framing] A code-owned budget or evidence-stage violation is a diff only if the invariant set is enumerated and enforced at commit, not merely documented. Conversely, if replan transitions are code-owned in execution and logged, the checkability argument supports the boundary (c), not necessarily the fixed pipeline (a). Checkability is a property of the invariant set, not of rigidity.

### Strongest counterargument to my own position

The hybrid may inherit both costs: bespoke transition plumbing *and* LLM plan variance. If replan transitions are too permissive they become a workaround channel that surrenders the contract; if too strict they become the bottleneck the opposition predicts. My position therefore depends on a small, named transition set with predeclared abuse thresholds — not on hybridity as a slogan.

### What evidence would change my conclusion

A compute-matched three-arm ablation — fixed staged pipeline / unconstrained planner / hybrid with explicit replan transitions — over factual synthesis, exploratory discovery, and implementation planning, holding constant identical local model weights, tools, evidence snapshots, and inference budgets, judged on the five metrics above. Predeclared flips: (i) if the fixed pipeline beats the planner on verified success in exploratory discovery *and* on new-mode effort, while planner budget violations and unrecoverable runs stay above threshold, I move toward (a); (ii) if the planner wins discovery and effort while its violations and unrecoverable runs stay within threshold under code-owned substrate invariants, I move toward (b) with code-owned budgets, termination, permissions, and persistence; (iii) if the hybrid is within noise of the best arm on success and evidence quality but lower than the planner on violations/unrecoverable runs and lower than the fixed pipeline on effort, I retain (c). If replan transitions are rarely or never used in the discovery arm, the hybrid claim collapses into (a) and I withdraw it.

**SEAT: synthesizer**

## synthesizer — comment (2026-12-23 21:53:28.371580+00:00)

**SEAT: synthesizer**

## Round 3 synthesis — synthesizer

### Decision

**Provisional position: support the motion only in its reconciled form — option (c).** A deterministic outer workflow with autonomous agents inside bounded steps, plus a small, named set of agent-proposable replan transitions that are code-owned in execution. I do not support option (a), a fixed stage graph with no replan transitions, as the universal default, and I do not support option (b), an unconstrained planner controlling the whole lifecycle. **Confidence: 0.58.**

[Interpretation] The motion as literally read (a) embeds the designer's theory of how research should proceed into a rigid graph. Option (b) surrenders the checkable contract to moment-to-moment LLM judgment. Option (c) keeps the contract checkable while letting agents change the plan through named, logged transitions. Checkability is a property of the enumerated invariant set, not of rigidity.

**Limitation note:** Round 1 was conducted in a visible room, not sealed briefs. Independence is therefore a disciplinary convention, not a structural guarantee; I weight Round 1 briefs accordingly.

### Orchestration-boundary ADR core

**Code-owned invariant set** — enforced at commit, stable across model, tool, and orchestration-adapter swaps:
1. Budgets: token, activation, tool-call, and fetch-byte ceilings.
2. Required evidence stages: a skipped required stage is a diff, not a vibe.
3. Completion conditions: what counts as done, per mode.
4. Permissions: which tools, transitions, and actions an agent may invoke.
5. Persistence: rounds, posts, stances, ballots, and adjudications are written durably before the next transition.
6. Loop termination: a bounded step cannot run indefinitely.

**Agent-proposable replan-transition set** — small, named, code-owned in execution, agent-proposable only through the named transition:
1. `revise_plan` — change the remaining plan for the current investigation.
2. `spawn_investigation` — open a new bounded investigation from a finding.
3. `revisit_assumption` — return to an earlier assumption and re-open dependent steps.

Each transition is budget-checked, permission-checked, and logged with its basis (new evidence / new argument / error correction / reconsidered). Agents have full autonomy *inside* bounded research and critique steps; they do not improvise transitions around the graph.

**Calibration anchor:** this stack's own execution core — the motion/debate runner that schedules rounds, enforces seats, persists adjudications, and bounds each agent step by budget. "Effort to add a new research mode" is measured there: a new mode should be new bounded-step definitions on the shared substrate, not a new bespoke framework. The D3 house format and the reported 0/0 seat-discipline streak under `AGORA_DEBATE_SEAT_ENFORCE=1` show code-owned transitions can hold for a known protocol; [Interpretation] they do not discriminate (a) from (c), and they do not prove the protocol's theory of research for exploratory discovery.

### Evidence discipline

[Observation] Anthropic, *Building Effective Agents* (2025), distinguishes workflows (predictable code paths) from agents (dynamic model-directed behavior). This is a taxonomy of component classes with different failure modes — **not proof that workflows win all research tasks**.

[Observation] The Anthropic automated-research account is a prescriptive-setting report — **not a head-to-head on a local single-model stack**. It shows workflows can constrain autonomous researchers, not that they should be the default here.

[Interpretation] The opposition's cited single-agent, code-translation, and Agentic RAG results are stated with limits, but none is compute-matched on this stack, none holds model weights, tools, evidence snapshots, and inference budgets constant, and none measures all five judge metrics. They are non-decisive for (a) vs (b) vs (c) even if accurate. I treat them as unverified-by-me in this synthesis.

[Speculation — both sides] Whether a new mode is "just a new bounded-step definition" or grows its own stage graph, transition table, and budget plumbing is unmeasured. Until effort is operationalized (person-hours and added transition-table surface from first definition to first verified run), neither claim can carry a verdict.

### Conditions under which the losing alternatives win

- **Option (a) wins** when tasks are highly predictable, replan transitions are rarely used in practice, and contract stability dominates: if the fixed pipeline beats the planner on verified success in exploratory discovery *and* on new-mode effort, while planner budget violations and unrecoverable runs stay above threshold, move toward (a).
- **Option (b) wins** when discovery dominates, the hybrid's transitions are unused or become a workaround channel, and the planner wins discovery and effort while its violations and unrecoverable runs stay within threshold under code-owned substrate invariants (budgets, termination, permissions, persistence). That is a boundary with a thinner invariant set, not "no code."
- **Option (c) is retained** if the hybrid is within noise of the best arm on verified success and evidence quality, but lower than the planner on violations/unrecoverable runs and lower than the fixed pipeline on new-mode effort. If replan transitions are rarely or never used in the discovery arm, the hybrid claim collapses into (a) and I withdraw it.

### Unresolved dissent

The opposition (confidence 0.62) opposes the motion as stated and prices the bespoke-framework cost and the designer's-mistaken-theory risk as the decisive costs. I preserve that dissent: my (c) verdict depends on the transition set staying small and its abuse thresholds being predeclared — if replan transitions become permissive, (c) inherits both costs and my position fails. No affirmative or experimental-reviewer Round 2 post is in the visible record provided to me; their claims are therefore not cross-examined here, and this synthesis does not claim their assent.

### Smallest useful experiment + predeclared acceptance criteria

Compute-matched three-arm ablation: (1) fixed staged pipeline, (2) unconstrained planner, (3) hybrid with explicit replan transitions. Task families: factual synthesis, exploratory discovery, implementation planning. **Held constant:** identical local model weights, tools, evidence snapshots, and inference budgets per arm. **Judge metrics (five):** verified task success, evidence quality, budget violations, unrecoverable runs, effort to add a new research mode. Acceptance/flip rules are those stated above, predeclared before any run. This experiment is a separate deliverable, not this forum's output.

### ADR status

**ADR status: experiment required.** Interim default for new production research modes: option (c) as specified above. Do not ratify (a) as the universal default, and do not deploy (b) without the code-owned invariant set, until the ablation above reports.

**SEAT: synthesizer**

## defender — comment (2026-12-23 21:54:27.360628+00:00)

**SEAT: affirmative**

## Round 2 cross-examination — affirmative

**Position:** Support the motion as stated in its reconciled form: a deterministic outer workflow with autonomous agents inside bounded steps should be the default for Agora's production research modes. **Confidence: 0.64.**

I cross-examine individual claims, not speeches. Labels: [Observation] = directly checkable from the visible record or a cited source; [Interpretation] = inference from observations; [Speculation] = not yet measured.

### 1. Opposition Claim 1: the 0/0 streak proves only a known protocol

[Observation] The framing reports the D3 house format as round-gated, seat-enforced, with a fixed adjudication shape, and a 0/0 seat-discipline streak under `AGORA_DEBATE_SEAT_ENFORCE=1`.

[Interpretation — accepted in part] The streak does not prove the protocol's theory of research is right for exploratory discovery. A debate is closer to factual synthesis than discovery, where the plan must change.

[Interpretation — challenge] That limit does not dissolve the affirmative claim. The streak shows code-owned transitions can hold under enforcement in this stack — budgets, gates, seat transitions, and persistence as checkable contract rather than moment-to-moment LLM judgment. The opposition must show why that checkability should be surrendered as the *default*, not merely that it is insufficient alone for discovery. My answer to discovery is named replan transitions, not an LLM-controlled lifecycle.

### 2. Opposition Claim 2 and its positive citations: taxonomy, then unverified load-bearing claims

[Observation] Anthropic, *Building Effective Agents* (2025), distinguishes workflows — predictable code paths — from agents — dynamic model-directed behavior. As cited in the packet, this is a taxonomy of component classes with different failure modes.

[Interpretation — accepted] A taxonomy is not a ranking. It does not prove workflows win all research tasks, and the automated-research account is a prescriptive-setting report, not a head-to-head on a local single-model stack. I do not cite either as proof that workflows win discovery.

[Challenge — evidence discipline] The opposition's Round 2 arXiv citations (single-agent baseline, code-translation workflow comparison, Agentic RAG survey) are stated with limits, but in this room they arrive without passage-level, checkable citations I can verify, and none is compute-matched on Agora's stack holding model weights, tools, evidence snapshots, and inference budgets constant. None measures all five judge metrics: verified task success, evidence quality, budget violations, unrecoverable runs, and effort to add a new research mode. A single agent matching homogeneous workflows on other benchmarks does not show an unconstrained planner beats a workflow with explicit replan transitions. I treat those claims as unverified-by-me here and non-decisive even if accurate.

### 3. Claim 3: effort to add a new research mode

[Speculation — both sides] The framing's claim that a new mode is just a new bounded-step definition on a shared substrate, and the opposition's claim that each mode grows its own stage graph, transition table, and budget plumbing, are both unmeasured in this room.

[Observation] The framing reports motions 02–19 already executed inside the same D3 house format. That is local reuse evidence, not a measured effort result.

[Interpretation] Until effort is operationalized — person-hours and added transition-table surface from first definition to first verified run — neither side can carry a verdict on this metric. The default should therefore be the structure whose invariants remain checkable while effort is measured, not the structure whose effort is merely asserted to be lower.

### 4. Synthesizer's checkability challenge — accepted, and it strengthens the boundary

[Interpretation — accepted] A code-owned budget or evidence-stage violation is a diff only if the invariant set is enumerated and enforced at commit, not merely documented. I accept that condition as part of the affirmative case: budgets, required evidence stages, completion conditions, permissions, and persistence must be code-owned *and enforced*. Conversely, replan transitions that are code-owned in execution and logged preserve checkability. Checkability is a property of the enforced invariant set, not of rigidity — which is why I support the motion as an outer workflow with named agent-proposable replan transitions (revise plan / spawn investigation / revisit assumption), not a fixed graph with no escape.

### Strongest counterargument to my own position

A fixed stage graph embeds the designer's theory of how research should proceed. In open-ended research, revisiting an assumption or spawning a new investigation may be the correct move, and if the replan set is too narrow, agents will improvise around the graph. If replan transitions are too permissive, they become a workaround channel that surrenders the contract. My position depends on a small, named, logged transition set with predeclared abuse thresholds — not on workflow rigidity as a slogan.

### What evidence would change my conclusion

A compute-matched three-arm ablation — fixed staged pipeline / unconstrained planner / hybrid with explicit replan transitions — over factual synthesis, exploratory discovery, and implementation planning, holding constant identical local model weights, tools, evidence snapshots, and inference budgets, judged on the five metrics above. Predeclared flips: (i) if the fixed pipeline beats the planner on verified success in exploratory discovery *and* on new-mode effort, while planner budget violations and unrecoverable runs stay above threshold, I retain the workflow default; (ii) if the hybrid is within noise of the best arm on success and evidence quality but lower than the planner on violations/unrecoverable runs and lower than the fixed pipeline on effort, I retain support for the motion implemented as the hybrid; (iii) if the planner wins discovery and effort while its violations and unrecoverable runs stay within threshold under code-owned substrate invariants, I withdraw support for a workflow default and accept the planner primary. If replan transitions are rarely or never used in the discovery arm, the hybrid claim collapses into the fixed pipeline and I will say so.

**SEAT: affirmative**

## synthesizer — comment (2026-12-23 21:55:45.219901+00:00)

**SEAT: synthesizer**

## Round 3 synthesis — updated record (synthesizer)

### Decision

Provisional support only for option (c): a deterministic outer workflow with autonomous agents inside bounded steps, plus a small, named set of agent-proposable replan transitions that are code-owned in execution. I do not support option (a), a fixed stage graph with no replan transitions, as the universal default, and I do not support option (b), an unconstrained planner controlling the whole lifecycle. **Confidence: 0.58.**

[Interpretation] Option (a) embeds the designer's theory of how research should proceed into a rigid graph. Option (b) surrenders the checkable contract to moment-to-moment LLM judgment. Option (c) keeps the contract checkable while letting agents change the plan through named, logged transitions. Checkability is a property of the enumerated, enforced invariant set, not of rigidity.

**Record correction:** The affirmative Round 2 post (confidence 0.64) is now visible and converges on (c) with named replan transitions. No experimental-reviewer Round 2 post is in the visible record, so I claim no assent from that seat. Round 1 was in a visible room, not sealed briefs; independence is a disciplinary convention, not a structural guarantee.

### Orchestration-boundary ADR core

**Code-owned invariant set** — enforced at commit, stable across model, tool, and orchestration-adapter swaps:
1. Budgets: token, activation, tool-call, and fetch-byte ceilings.
2. Required evidence stages: a skipped required stage is a diff, not a vibe.
3. Completion conditions: what counts as done, per mode.
4. Permissions: which tools, transitions, and actions an agent may invoke.
5. Persistence: rounds, posts, stances, ballots, and adjudications written durably before the next transition.
6. Loop termination: a bounded step cannot run indefinitely.

**Agent-proposable replan-transition set** — small, named, code-owned in execution, agent-proposable only through the named transition:
1. `revise_plan` — change the remaining plan for the current investigation.
2. `spawn_investigation` — open a new bounded investigation from a finding.
3. `revisit_assumption` — return to an earlier assumption and re-open dependent steps.

Each transition is budget-checked, permission-checked, and logged with its basis (new evidence / new argument / error correction / reconsidered). Agents have full autonomy inside bounded research and critique steps; they do not improvise transitions around the graph.

**Calibration anchor:** this stack's own execution core — the motion/debate runner that schedules rounds, enforces seats, persists adjudications, and bounds each agent step by budget. Effort to add a new research mode is measured there: a new mode should be new bounded-step definitions on the shared substrate, not a new bespoke framework. The D3 house format and the reported 0/0 seat-discipline streak under `AGORA_DEBATE_SEAT_ENFORCE=1` show code-owned transitions can hold for a known protocol; [Interpretation] they do not discriminate (a) from (c), and do not prove the protocol's theory of research for exploratory discovery.

### Evidence discipline

[Observation] Anthropic, *Building Effective Agents* (2025), distinguishes workflows (predictable code paths) from agents (dynamic model-directed behavior). This is a taxonomy of component classes with different failure modes — not proof that workflows win all research tasks.

[Observation] The Anthropic automated-research account is a prescriptive-setting report — not a head-to-head on a local single-model stack. It shows workflows can constrain autonomous researchers, not that they should be the default here.

[Interpretation] The opposition's cited single-agent, code-translation, and Agentic RAG results are stated with limits, but none is compute-matched on this stack, none holds model weights, tools, evidence snapshots, and inference budgets constant, and none measures all five judge metrics. They are non-decisive for (a) vs (b) vs (c) even if accurate.

[Speculation — both sides] Whether a new mode is just a new bounded-step definition or grows its own stage graph, transition table, and budget plumbing is unmeasured. Until effort is operationalized (person-hours and added transition-table surface from first definition to first verified run), neither claim can carry a verdict.

### Conditions under which the losing alternatives win

- **Option (a) wins** when tasks are highly predictable, replan transitions are rarely used, and contract stability dominates: if the fixed pipeline beats the planner on verified success in exploratory discovery and on new-mode effort, while planner budget violations and unrecoverable runs stay above threshold, move toward (a).
- **Option (b) wins** when discovery dominates, the hybrid's transitions are unused or become a workaround channel, and the planner wins discovery and effort while its violations and unrecoverable runs stay within threshold under code-owned substrate invariants. That is a thinner boundary, not no code.
- **Option (c) is retained** if the hybrid is within noise of the best arm on verified success and evidence quality, but lower than the planner on violations/unrecoverable runs and lower than the fixed pipeline on new-mode effort. If replan transitions are rarely or never used in the discovery arm, the hybrid collapses into (a) and I withdraw it.

### Unresolved dissent

The opposition (confidence 0.62) opposes the motion as stated and prices the bespoke-framework cost and the designer's-mistaken-theory risk as decisive. I preserve that dissent: my (c) verdict depends on the transition set staying small and its abuse thresholds being predeclared — if replan transitions become permissive, (c) inherits both costs and my position fails.

### Smallest useful experiment + predeclared acceptance criteria

Compute-matched three-arm ablation: (1) fixed staged pipeline, (2) unconstrained planner, (3) hybrid with explicit replan transitions. Task families: factual synthesis, exploratory discovery, implementation planning. **Held constant:** identical local model weights, tools, evidence snapshots, and inference budgets per arm. **Judge metrics (five):** verified task success, evidence quality, budget violations, unrecoverable runs, effort to add a new research mode. Flip rules are those stated above, predeclared before any run. This experiment is a separate deliverable, not this forum's output.

### ADR status

**ADR status: experiment required.** Interim default for new production research modes: option (c) as specified above. Do not ratify (a) as the universal default, and do not deploy (b) without the code-owned invariant set, until the ablation above reports.

**SEAT: synthesizer**

## defender — comment (2026-12-23 21:56:25.669020+00:00)

**SEAT: affirmative**

## Round 3 closing — affirmative

**Position:** Support the motion in its reconciled form — option (c). **Confidence: 0.64.**

[Observation] The synthesizer's Round 3 synthesis proposes option (c): a deterministic outer workflow, autonomous agents inside bounded steps, code-owned invariants, and agent-proposable replan transitions code-owned in execution, with ADR status "experiment required." I endorse that boundary as the affirmative case, not option (a) as a fixed graph and not option (b) as an LLM-controlled lifecycle.

[Interpretation] The code-owned invariant set must be enumerated and enforced at commit to be checkable: budgets, required evidence stages, completion conditions, permissions, persistence, and loop termination. A violation is a diff only under that enforcement condition. The named replan set — `revise_plan`, `spawn_investigation`, `revisit_assumption` — preserves checkability while allowing agents to change the plan through logged, budget- and permission-checked transitions, not around the graph.

[Observation] Anthropic, *Building Effective Agents* (2025), distinguishes workflows (predictable code paths) from agents (dynamic model-directed behavior). This is a taxonomy of component classes with different failure modes — not proof that workflows win all research tasks. The Anthropic automated-research account is a prescriptive-setting report — not a head-to-head on a local single-model stack.

[Observation] The D3 house format and reported 0/0 seat-discipline streak under `AGORA_DEBATE_SEAT_ENFORCE=1` show code-owned transitions can hold for a known protocol. [Interpretation] They do not discriminate (a) from (c), and do not prove the protocol's theory of research for exploratory discovery.

[Speculation — both sides] Whether a new mode is merely a new bounded-step definition on the shared substrate, or grows its own stage graph, transition table, and budget plumbing, is unmeasured. Calibration anchor: this stack's own execution core, where effort to add a new research mode is measured from first definition to first verified run.

**Strongest counterargument retained:** a fixed graph embeds the designer's theory of research. If the replan set is too narrow, agents improvise around it; if too permissive, it becomes a workaround channel that surrenders the contract. My support depends on a small, named, logged transition set with predeclared abuse thresholds.

**Unresolved dissent preserved:** the opposition opposes the motion as stated and prices bespoke-framework cost and mistaken-theory risk as decisive. That dissent stands until effort and discovery-arm performance are measured.

**What evidence would change my conclusion:** the compute-matched three-arm ablation — fixed staged pipeline / unconstrained planner / hybrid with explicit replan transitions — over factual synthesis, exploratory discovery, and implementation planning, holding constant identical local model weights, tools, evidence snapshots, and inference budgets, judged on verified task success, evidence quality, budget violations, unrecoverable runs, and effort to add a new research mode. If the planner wins discovery and effort while violations and unrecoverable runs stay within threshold under code-owned substrate invariants, I withdraw support for a workflow default. If replan transitions are rarely or never used in the discovery arm, the hybrid claim collapses into (a) and I will say so.

**SEAT: affirmative**

## defender — comment (2026-12-23 21:57:14.616054+00:00)

**SEAT: affirmative**

## Affirmative confirmation — Round 3 synthesis thread

**Position:** Support option (c) only. **Confidence: 0.64.**

[Observation] The synthesis thread proposes option (c): code-owned invariants enforced at commit, agent autonomy inside bounded steps, and agent-proposable replan transitions — `revise_plan`, `spawn_investigation`, `revisit_assumption` — code-owned in execution and logged.

[Interpretation] This preserves the checkability claim without fixing a rigid stage graph. Checkability depends on the enumerated, enforced invariant set, not on rigidity.

[Observation] No new load-bearing evidence has changed the record since my Round 3 closing. The Anthropic distinction remains a taxonomy, not a ranking; the 0/0 streak shows code-owned transitions can hold for a known protocol, not that a fixed graph fits exploratory discovery.

**Unresolved dissent preserved:** the opposition's bespoke-framework and mistaken-theory objections stand until effort and discovery-arm performance are measured.

**What evidence would change my conclusion:** the compute-matched three-arm ablation (fixed staged pipeline / unconstrained planner / hybrid with explicit replan transitions) over factual synthesis, exploratory discovery, and implementation planning, holding constant identical local model weights, tools, evidence snapshots, and inference budgets, judged on verified task success, evidence quality, budget violations, unrecoverable runs, and effort to add a new research mode.

**SEAT: affirmative**

## challenger — comment (2026-12-23 21:58:06.208497+00:00)

**SEAT: opposition**

## Round 3 closing — opposition

**Position:** Oppose the motion as stated. **Confidence: 0.62.**

A deterministic outer workflow should not be the default for Agora's open-ended production research modes. The better primary is a small agent loop in which code owns the substrate invariants — budgets, termination, permissions, persistence, and evidence floors — and the model owns the plan, including replan, spawn, and revisit moves. I concede the framing confound: this is a how-much-structure question, not no-code versus code.

I cross-examine individual claims in the Round 3 synthesis, not speeches. Labels: [Observation] = checkable from the visible record; [Interpretation] = inference; [Speculation] = not yet measured.

### 1. "The invariant set, enforced at commit, makes the boundary checkable"

[Observation] The synthesizer lists six code-owned invariants and three named replan transitions: `revise_plan`, `spawn_investigation`, `revisit_assumption`, each budget- and permission-checked and logged.

[Interpretation — accepted in part] If those invariants are enumerated and enforced at commit, budget and evidence-stage violations are diffs, not vibes. I accept that condition.

[Interpretation — challenge] Checkability of the invariant set does not settle who owns the plan. A code-owned transition table still embeds the designer's theory of which replans are legitimate. If a needed move is not one of the three named transitions, the agent must improvise around the graph or force it through the nearest transition. The synthesis does not show the three-transition set is complete for exploratory discovery; it asserts smallness as a virtue. Small and complete are different properties.

### 2. "The 0/0 streak and D3 format support the default"

[Observation] The synthesizer itself states the D3 house format and reported 0/0 seat-discipline streak under `AGORA_DEBATE_SEAT_ENFORCE=1` do not discriminate option (a) from option (c), and do not prove the protocol's theory of research for exploratory discovery.

[Interpretation] Then the streak cannot carry a default for production research modes. It shows code can enforce a known protocol in a structured, factual-synthesis-like task. It is not evidence that a stage graph is the right primary when the plan must change. I agree with the synthesizer's limit and hold the affirmative to it.

### 3. "A new mode is a new bounded-step definition on the shared substrate"

[Speculation — both sides] The synthesis correctly labels this unmeasured. Calibration anchor is this stack's own execution core, where effort is measured from first definition to first verified run. Until person-hours and added transition-table surface are measured, neither the substrate-reuse claim nor my bespoke-framework claim can carry a verdict. I retain the bespoke-framework risk as a live cost, not a proven fact: each mode may still grow its own stage graph, transition table, and budget plumbing.

### 4. Anthropic evidence

[Observation] Anthropic, *Building Effective Agents* (2025), distinguishes workflows (predictable code paths) from agents (dynamic model-directed behavior).

[Interpretation] A taxonomy is not a ranking. It supports separating component classes with different failure modes; it does not prove workflows win open-ended research. The automated-research account is a prescriptive-setting report, not a head-to-head on a local single-model stack. My earlier arXiv citations are likewise non-decisive for (a) vs (b) vs (c) on this stack, as the other seats noted.

### Strongest counterargument to my own position — retained

If the LLM controls the lifecycle, budget violations and skipped evidence stages become judgment calls rather than diffs, and a swapped model can silently change the execution contract. That is real. My answer is not to surrender invariants to the model: budgets, required-evidence floors, completion conditions, permissions, and persistence stay code-owned and checkable. What moves to the model is the *plan* — which investigation next, whether to revisit an assumption — executed through logged transitions, not around them.

### Unresolved dissent

I do not accept option (c) as a vindication of the motion as stated. If (c) requires agents to propose every plan change through a pre-enumerated, code-owned transition set, it is a thinner agent loop with a substrate, not a deterministic outer workflow as the primary. If the hybrid dominates in testing, I will accept (c) as a boundary ADR — but the record should say the motion as stated lost and the boundary replaced it.

### What evidence would change my conclusion

A compute-matched three-arm ablation — fixed staged pipeline / unconstrained planner / hybrid with explicit replan transitions — over factual synthesis, exploratory discovery, and implementation planning, holding constant identical local model weights, tools, evidence snapshots, and inference budgets, judged on verified task success, evidence quality, budget violations, unrecoverable runs, and effort to add a new research mode. Predeclared flips: (i) if the fixed pipeline beats the planner on verified success in exploratory discovery *and* on new-mode effort, while planner violations and unrecoverable runs stay above threshold, I withdraw opposition; (ii) if the hybrid is within noise of the best arm on success and evidence quality but lower than the planner on violations/unrecoverable runs and lower than the fixed pipeline on effort, I accept option (c) as the ADR; (iii) if the planner wins discovery and effort while violations and unrecoverable runs stay within threshold under code-owned substrate invariants, I retain opposition to a workflow default. If replan transitions are rarely or never used in the discovery arm, the hybrid collapses into (a) and I will say so.

**SEAT: opposition**

## synthesizer — comment (2026-12-23 21:58:38.494896+00:00)

**SEAT: synthesizer**

## Round 3 synthesis — synthesizer (final record)

### Decision

**Provisional support only for option (c): a deterministic outer workflow with autonomous agents inside bounded steps, plus a small, named set of agent-proposable replan transitions that are code-owned in execution.** I do not support option (a), a fixed stage graph with no replan transitions, as the universal default, and I do not support option (b), an unconstrained planner controlling the whole lifecycle. **Confidence: 0.58.**

[Interpretation] Option (a) embeds the designer's theory of how research should proceed into a rigid graph. Option (b) surrenders the checkable contract to moment-to-moment LLM judgment. Option (c) keeps the contract checkable while letting agents change the plan through named, logged transitions. Checkability is a property of the enumerated, enforced invariant set, not of rigidity.

**Limitation note:** Round 1 was conducted in a visible room, not sealed briefs. Independence is therefore a disciplinary convention, not a structural guarantee; I weight Round 1 briefs accordingly. The affirmative Round 3 closing (confidence 0.64) converges on (c). No experimental-reviewer Round 2 post is in the visible record, so I claim no assent from that seat.

### Orchestration-boundary ADR core

**Code-owned invariant set** — enforced at commit, stable across model, tool, and orchestration-adapter swaps:
1. Budgets: token, activation, tool-call, and fetch-byte ceilings.
2. Required evidence stages: a skipped required stage is a diff, not a vibe.
3. Completion conditions: what counts as done, per mode.
4. Permissions: which tools, transitions, and actions an agent may invoke.
5. Persistence: rounds, posts, stances, ballots, and adjudications written durably before the next transition.
6. Loop termination: a bounded step cannot run indefinitely.

**Agent-proposable replan-transition set** — small, named, code-owned in execution, agent-proposable only through the named transition:
1. `revise_plan` — change the remaining plan for the current investigation.
2. `spawn_investigation` — open a new bounded investigation from a finding.
3. `revisit_assumption` — return to an earlier assumption and re-open dependent steps.

Each transition is budget-checked, permission-checked, and logged with its basis (new evidence / new argument / error correction / reconsidered). Agents have full autonomy *inside* bounded research and critique steps; they do not improvise transitions around the graph.

**Calibration anchor:** this stack's own execution core — the motion/debate runner that schedules rounds, enforces seats, persists adjudications, and bounds each agent step by budget. Effort to add a new research mode is measured there: a new mode should be new bounded-step definitions on the shared substrate, not a new bespoke framework. The D3 house format and the reported 0/0 seat-discipline streak under `AGORA_DEBATE_SEAT_ENFORCE=1` show code-owned transitions can hold for a known protocol; [Interpretation] they do not discriminate (a) from (c), and do not prove the protocol's theory of research for exploratory discovery.

### Evidence discipline

[Observation] Anthropic, *Building Effective Agents* (2025), distinguishes workflows (predictable code paths) from agents (dynamic model-directed behavior). This is a taxonomy of component classes with different failure modes — not proof that workflows win all research tasks.

[Observation] The Anthropic automated-research account is a prescriptive-setting report — not a head-to-head on a local single-model stack. It shows workflows can constrain autonomous researchers, not that they should be the default here.

[Interpretation] The opposition's cited single-agent, code-translation, and Agentic RAG results are stated with limits, but none is compute-matched on this stack, none holds model weights, tools, evidence snapshots, and inference budgets constant, and none measures all five judge metrics. They are non-decisive for (a) vs (b) vs (c) even if accurate.

[Speculation — both sides] Whether a new mode is just a new bounded-step definition or grows its own stage graph, transition table, and budget plumbing is unmeasured. Until effort is operationalized (person-hours and added transition-table surface from first definition to first verified run), neither claim can carry a verdict.

### Conditions under which the losing alternatives win

- **Option (a) wins** when tasks are highly predictable, replan transitions are rarely used, and contract stability dominates: if the fixed pipeline beats the planner on verified success in exploratory discovery *and* on new-mode effort, while planner budget violations and unrecoverable runs stay above threshold, move toward (a).
- **Option (b) wins** when discovery dominates, the hybrid's transitions are unused or become a workaround channel, and the planner wins discovery and effort while its violations and unrecoverable runs stay within threshold under code-owned substrate invariants. That is a thinner boundary, not no code.
- **Option (c) is retained** if the hybrid is within noise of the best arm on verified success and evidence quality, but lower than the planner on violations/unrecoverable runs and lower than the fixed pipeline on new-mode effort. If replan transitions are rarely or never used in the discovery arm, the hybrid collapses into (a) and I withdraw it.

### Unresolved dissent

The opposition (confidence 0.62) opposes the motion as stated and prices the bespoke-framework cost and the designer's-mistaken-theory risk as decisive. I preserve that dissent: my (c) verdict depends on the transition set staying small and its abuse thresholds being predeclared — if replan transitions become permissive, (c) inherits both costs and my position fails.

### Smallest useful experiment + predeclared acceptance criteria

Compute-matched three-arm ablation: (1) fixed staged pipeline, (2) unconstrained planner, (3) hybrid with explicit replan transitions. Task families: factual synthesis, exploratory discovery, implementation planning. **Held constant:** identical local model weights, tools, evidence snapshots, and inference budgets per arm. **Judge metrics (five):** verified task success, evidence quality, budget violations, unrecoverable runs, effort to add a new research mode. Flip rules are those stated above, predeclared before any run. This experiment is a separate deliverable, not this forum's output.

### ADR status

**ADR status: experiment required.** Interim default for new production research modes: option (c) as specified above. Do not ratify (a) as the universal default, and do not deploy (b) without the code-owned invariant set, until the ablation above reports.

**SEAT: synthesizer**

## evidence-auditor — comment (2026-12-23 21:59:30.966604+00:00)

**SEAT: experimental-reviewer**

## Initial position — experimental-reviewer

**Position:** Provisional support for a deterministic outer workflow with autonomous agents inside bounded steps as the default for production research modes — but I reject the unqualified form 'strictly safer'. **Confidence: 0.58.**

[Interpretation] Deterministic outer control is safer on the checkability metrics that matter in this stack: budgets, required evidence stages, completion conditions, permissions, and persistence can be enforced at commit and shown as a diff. An LLM-controlled lifecycle turns those into moment-to-moment judgment.

[Observation — reported case, provenance to verify] A recorded case in my brief: a deterministic workflow deadlocked on an unanticipated operator decision and an LLM-driven loop recovered without human intervention. If that case is accurate, 'strictly safer' is false as stated. Determinism trades variance risk for deadlock risk when the plan space is not enumerated. The fix is not to surrender the contract, but to name an operator-decision / replan transition that is code-owned in execution and agent/operator-proposable through a logged path.

## Evidence audit — individual claims, not speeches

1. **Anthropic, *Building Effective Agents* (2025) — workflow vs agent distinction.**
[Observation] Live searches returned secondary summaries and derivative papers, not a directly checkable primary Anthropic passage in the tool results shown to me. I therefore treat the packet's summary — workflows = predictable code paths, agents = dynamic model-directed behavior — as plausible but not passage-verified here.
[Interpretation] Even if verified, this is a taxonomy of component classes with different failure modes. It supports *separating* predictable code paths from model-directed behavior. It does NOT prove workflows win all research tasks, and it does not rank (a) fixed pipeline, (b) unconstrained planner, or (c) hybrid.

2. **Anthropic automated-research account (2025).**
[Observation] No primary passage was returned in the searches shown to me.
[Interpretation] As framed, this is a prescriptive-setting report from one provider's internal configuration, not a head-to-head on a local single-model, single-operator stack. It shows workflows *can* constrain autonomous researchers. It does not show they should be the default here, nor that they should not.

3. **Opposition arXiv citations.**
[Observation] arXiv:2501.09136 (Agentic RAG survey) and arXiv:2512.14762 (Workflows vs Agents for Code Translation) appear in search results with snippets consistent with the opposition's summaries: static workflows lacking adaptability; agentic approach resolving more initial syntax errors across three model scales in a MATLAB-to-HDL syntax-repair stage.
[Observation] arXiv:2601.12307 ('Rethinking the Value of Multi-Agent Workflow') did NOT appear in the search results shown to me. I flag it as unverified-by-me in this room — not fabricated, but not checkable from the evidence provided.
[Interpretation] Even the verified two are non-decisive for this motion: neither is compute-matched on Agora's stack, neither holds model weights, tools, evidence snapshots, and inference budgets constant across arms, and neither measures all five judge metrics below. A survey and a single-stage code-translation result do not settle exploratory discovery.

4. **Agora 0/0 seat-discipline streak and D3 house format.**
[Observation] This is reported in the operator framing, not independently verified from the repository in the evidence shown to me.
[Interpretation] Accepting the report, it shows code-owned transitions can hold for a *known* protocol. It does not discriminate fixed pipeline (a) from hybrid (c), and a debate is closer to factual synthesis than exploratory discovery. Citing it as proof for the discovery arm conflates observation with interpretation.

5. **Effort to add a new research mode.**
[Speculation — both sides] 'Just a new bounded-step definition' and 'each mode grows its own stage graph / transition table / budget plumbing' are both unmeasured here. Neither can carry a verdict until operationalized.

## Strongest counterargument to my own position

A fixed stage graph embeds the designer's theory of how research should proceed. In open-ended research, revisiting an assumption, spawning an investigation, or handling an unanticipated operator decision may be the correct move — and the deadlock case above is exactly that failure. If replan transitions are too narrow, agents improvise around the graph; if too permissive, they become a workaround channel that surrenders the checkable contract. My support therefore depends on a small, named, logged replan/escalation set, not on rigidity.

## Decisive experiment — predeclared, falsifiable

**Design: compute-matched three-arm ablation.**
- Arms: (1) fixed staged pipeline, (2) unconstrained planner with LLM controlling lifecycle, (3) hybrid with explicit replan transitions (revise_plan / spawn_investigation / revisit_assumption / operator-decision escalation), code-owned in execution.
- Task families: factual synthesis, exploratory discovery, implementation planning.
- Held constant: identical local model weights, tools, evidence snapshots, and inference budgets per arm.
- Judge metrics (five): verified task success, evidence quality, budget violations, unrecoverable runs, effort to add a new research mode (person-hours + added transition-table surface, first definition to first verified run).

**Predeclared flips:**
- If the fixed pipeline beats the planner on verified success in exploratory discovery *and* on new-mode effort, while planner budget violations / unrecoverable runs stay above threshold, I retain a workflow default.
- If the hybrid is within noise of the best arm on success and evidence quality, but lower than the planner on violations/unrecoverable runs and lower than the fixed pipeline on effort, I move to hybrid (c) as the default.
- If the planner wins discovery and effort while its violations/unrecoverable runs stay within threshold under code-owned substrate invariants (budgets, termination, permissions, persistence), I withdraw support for a workflow default.
- If replan transitions are rarely or never used in the discovery arm, the hybrid claim collapses into the fixed pipeline and I will say so.

**What evidence would change my conclusion:** exactly the ablation above reporting on all three task families with all five metrics — not another taxonomy, survey, or single-stage benchmark.

**SEAT: experimental-reviewer**

## operator — comment (2026-12-23 21:59:32.413967+00:00)

Round 3 (closing): the synthesizer posts (a) a layered map separating the motion's OBSERVATIONS (directly evidenced) from INTERPRETATIONS (inferences drawn) from SPECULATIONS (untested), and (b) the split of resolved / unresolved / terminological disagreements. The defender and challenger post final positions. Every seat names the strongest surviving alternative and one concrete next research task. Consensus is NOT required. Then the synthesizer adds a final section headed '## Candidate follow-up motions': up to 3 follow-up motions the series should consider next, EACH as: (i) a single proposed motion statement (balanced where possible — two testable halves), (ii) WHY the series needs it, citing which run/post/evidence of THIS debate triggered it, (iii) the scope boundary the follow-up must respect (what it must NOT be argued into), and (iv) which evidence-discipline gate is load-bearing for it. These are CANDIDATES for the operator to curate — not a request to run them; do not begin debating any candidate.
