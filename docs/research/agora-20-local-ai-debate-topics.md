# Agora Research Debate Dossier
## 20 evidence-grounded motions for local-first AI systems

Prepared: December 6, 2026  
Coverage: agentic architecture and design; retrieval-augmented generation; GUI/UX; autonomous coding agents; Python engineering.  
Deliverable: a human-readable research and debate agenda, not an asserted Agora import schema.

## Executive summary

The most useful debates for Agora are conditional engineering decisions that can end in an experiment, an architecture decision record, or a falsified hypothesis—not merely a persuasive winning speech. This dossier supplies exactly 20 motions, four per requested domain. Every topic includes an affirmative case, an opposition case, research grounding, limitations, and an experiment suitable for a local research platform.

The agenda is tailored to your stated local-inference constraint, replaceable kernel-and-extension architecture, research commons, comparative RAG work, persistent workflows, repository-level coding evaluation, and observable browser console. These are design assumptions drawn from your research context, not claims that a particular Agora feature is already implemented. No private repository or application was inspected.

Five recommended opening debates, selected by engineering judgment rather than an empirical ranking:

1. Topic 02: independent investigations before shared debate—because it tests Agora's own epistemic design.
2. Topic 05: retrieval versus long context—because it determines the context and inference budget.
3. Topic 03: durable execution versus conversational state—because recovery affects every long-running experiment.
4. Topic 15: independent verification versus agent self-judgment—because apparent coding success needs external checks.
5. Topic 09: evidence workspace versus chat-first UI—because useful oversight requires more than readable conversation.

The evidence does not establish a universally best architecture. Anthropic distinguishes predefined workflows from model-directed agents and recommends adding complexity only when needed. Agentless supplies an important counterexample to the assumption that more autonomous control must improve software repair. SWE-agent, conversely, shows why a carefully designed agent-computer interface can matter. These are different interventions and task settings, not directly interchangeable leaderboard comparisons. [web:37][web:62][web:64]

Likewise, a long-context comparison found higher average quality for sufficiently resourced long-context systems but lower cost for RAG; GraphRAG's motivating evidence concerns global corpus sensemaking rather than every retrieval task. The appropriate conclusion is to compare workload-specific frontiers, not declare RAG obsolete or graph retrieval universally superior. [web:94][web:92]

## Scope, evidence quality, and research method

This is a targeted international literature and engineering-source review, not an exhaustive systematic review or meta-analysis. Searches covered research papers, conference publication records, official language documentation, retrieval-model documentation, human–AI interaction research, and workflow-system documentation. The evidence base includes North American academic and industrial research, multilingual retrieval research spanning 18 languages, and BAAI's multilingual retrieval work. This provides broader technical coverage than a US-vendor-only survey, but does not establish equal geographic representation or validate these choices for every language and culture. [web:93][web:108]

Source selection prioritizes primary papers and official documentation over aggregators. Full-page checks were made for the RAG/long-context comparison, the human–AI design guideline poster, and a recent multiagent-coordination study. Other claims are restricted to what the retrieved primary publication records or documentation support. Historical results are labeled by their original setting; this dossier makes no claim to a current model leaderboard.

Evidence labels used below:

- Research finding: an empirical result or design evaluation reported by the cited work; external validity remains bounded by its tasks, models, and methods.
- Engineering documentation: a mechanism or API contract described by its maintainers; not an independent comparative benchmark.
- Proposed hypothesis: this dossier's suggested decision, mechanism, or experiment; not an established result.

Important limits:

- Closed-model agent results do not prove the same behavior on your quantized local models or inference runtime.
- A benchmark improvement does not isolate a causal factor unless model, tools, budget, task distribution, and scoring are controlled.
- Larger context capacity does not automatically imply better context use; earlier research found substantial position sensitivity. Retest this behavior on the actual local models rather than assuming it persists unchanged. [web:65]
- Human–AI guidelines support design principles, not a proven best layout for Agora. The CHI study evaluated guidelines with 49 practitioners across 20 AI-infused products; that is not an Agora usability trial. [web:111]
- Official Python documentation and package documentation are living sources. Pin interpreter and dependency versions before translating these motions into implementation requirements.

## The 20-topic agenda at a glance

| ID | Domain | Debate motion, shortened | Decision unlocked |
|---|---|---|---|
| 01 | Architecture | Deterministic outer workflow, autonomous inner steps | Orchestration boundary |
| 02 | Architecture | Independent inquiry before shared debate | Communication protocol |
| 03 | Architecture | Durable execution state over transcript authority | Recovery and state ownership |
| 04 | Architecture | Structural diversity over persona proliferation | Single-model agent design |
| 05 | RAG | Retrieval first, long context by escalation | Context routing |
| 06 | RAG | Hybrid retrieval and reranking as the baseline | Retrieval investment |
| 07 | RAG | GraphRAG as a specialist, not the default | Graph-index adoption |
| 08 | RAG | Bounded agentic retrieval over unrestricted search | Retrieval stopping policy |
| 09 | GUI/UX | Evidence workspace over chat-first console | Primary navigation and layout |
| 10 | GUI/UX | Risk-tiered autonomy over uniform approvals | Approval policy |
| 11 | GUI/UX | Progressive disclosure over maximal trace exposure | Observability presentation |
| 12 | GUI/UX | User-controlled adaptation over silent personalization | Persistent UX behavior |
| 13 | Coding | Inspect-and-localize tools before semantic code RAG | Repository navigation |
| 14 | Coding | Incremental verified slices over unconstrained builds | Long-horizon coding harness |
| 15 | Coding | Independent validation over self-declared completion | Completion gates |
| 16 | Coding | Local repeated evaluation over headline rankings | Agent selection methodology |
| 17 | Python | Typed boundaries over validation everywhere | Contract and schema design |
| 18 | Python | Structured concurrency over detached task spawning | Cancellation and task lifetime |
| 19 | Python | Idempotent operations over blanket exactly-once claims | Retry safety |
| 20 | Python | Stateful property tests over coverage-led assurance | Reliability testing |

# I. Agentic architecture and design

## 01. Deterministic outer workflows versus unrestricted agent orchestration

Motion: For Agora's production research modes, a deterministic outer workflow with autonomous agents inside bounded steps should be the default, rather than allowing an LLM to control the entire execution lifecycle.

Affirmative case:
- Make budgets, required evidence stages, completion conditions, permissions, and persistence explicit in code.
- Give agents flexibility inside research and critique steps without letting them silently bypass essential validation.
- Preserve a stable execution contract while swapping models, tools, or orchestration adapters.

Opposition case:
- Open-ended research may require revising the plan, spawning new investigations, or returning to earlier assumptions.
- A rigid stage graph can embed the designer's mistaken theory of how research should proceed.
- Excessive orchestration code can become a bespoke framework that is harder to evolve than a small agent loop.

Evidence and uncertainty: Anthropic's workflow/agent distinction supports separating predictable code paths from dynamic model-directed behavior, but it does not prove that workflows win all research tasks. Its automated research account describes settings where prescriptive workflows constrained autonomous researchers. These support a genuine conditional dispute, not a settled hierarchy. [web:37][web:43]

Agora experiment: Compare a fixed staged pipeline, an unconstrained planner, and a hybrid with explicit replan transitions. Use identical local model weights, tools, evidence snapshots, and inference budgets on factual synthesis, exploratory discovery, and implementation planning.

Judge on: verified task success, evidence quality, budget violations, unrecoverable runs, and effort to add a new research mode.

Decision artifact: an orchestration-boundary ADR identifying which transitions are code-owned and which agents may propose changing.

## 02. Independent investigation before deliberation versus collaboration from the start

Motion: Agora should require independently recorded initial findings before agents may read one another's arguments.

Affirmative case:
- Preserve initial hypotheses and expose whether later agreement reflects evidence or social influence.
- Reduce premature anchoring on the first fluent answer.
- Make unique discoveries, shared mistakes, and belief changes auditable.

Opposition case:
- Independent agents may duplicate expensive searches and miss opportunities to divide labor.
- Early communication can reveal missing context and prevent parallel work on a mistaken premise.
- Strict isolation may be inappropriate for tasks whose evidence is naturally distributed across specialists.

Evidence and uncertainty: Anthropic's multiagent study reports conformity and hidden-profile failures, including difficulty surfacing decisive privately held facts. It also reports useful cooperation on parallelizable vulnerability work. Its comparison had differences in search scope and token budget; it is not clean proof that either isolation or collaboration universally wins. [web:35]

Agora experiment: Compare immediate shared commons, complete isolation until final aggregation, and sealed initial reports followed by evidence exchange. Seed cases in which one investigator receives decisive contradictory evidence. Include a compute-matched single-agent baseline and independent voting.

Judge on: final factual accuracy, survival of valid minority evidence, correlated errors, duplicated retrieval, and accuracy lost after initially correct answers.

Decision artifact: a protocol specifying when private findings become visible and how disagreements survive synthesis. Do not equate unanimity with truth.

## 03. Durable execution state versus the transcript as system authority

Motion: A durable execution store should own Agora's run status and recovery, while conversation transcripts remain evidence and context rather than authoritative workflow state.

Affirmative case:
- Recovery should depend on explicit checkpoints and state transitions, not asking a model to infer what happened.
- Browser reconnects and worker restarts should not create fresh executions of already completed operations.
- Execution records can be queried independently of how any UI renders the conversation.

Opposition case:
- Durability adds migration, retention, replay, and compatibility obligations.
- Short exploratory runs may be easier to reason about as disposable sessions.
- A checkpoint store does not guarantee replay compatibility after code or schema changes.

Evidence and uncertainty: DBOS documents workflow recovery from completed steps and deterministic workflow requirements. Its architecture is one implementation option, not proof it is the best persistence layer for Agora. Anthropic separately describes a session log, harness, and sandbox as distinct components, reinforcing the usefulness of separating concerns. [web:81][web:56]

Agora experiment: Kill workers before and after checkpoint writes, interrupt database access, reconnect browsers, and restart during tool execution. Compare persisted workflow state with transcript-derived reconstruction. Test upgrades separately from identical-version recovery.

Judge on: lost work, duplicate effects, recovery time, inconsistent statuses, and operator repair time.

Decision artifact: a state-ownership map separating workflow truth, append-only evidence, derived UI projections, and model context.

## 04. Structural diversity versus multiplying personas on one local model

Motion: On a single local model, Agora should prioritize different evidence access, tools, task decompositions, and verification procedures over creating many differently named personas.

Affirmative case:
- Behavioral labels alone may leave the same underlying blind spots intact.
- Separate evidence paths and independent tests create inspectable differences in what agents actually do.
- A smaller number of functionally distinct agents may use scarce local inference capacity more productively.

Opposition case:
- Role prompts are inexpensive and may elicit useful distinctions without additional infrastructure.
- Tool and evidence asymmetry can make agents less informed rather than more capable.
- Structural diversity adds configuration complexity and can prevent fair comparison between agents.

Evidence and uncertainty: The multiagent study documents similar behavior among agents with similar models, contexts, and scaffolding. Context-engineering guidance also argues for focused tools and subagents. Neither establishes that persona prompting is useless or quantifies the best diversity mechanism for a local model. [web:35][web:42]

Agora experiment: Factorially vary role prompts, evidence partitions, tool permissions, and decomposition while holding total inference budget constant. Keep a plain repeated-sampling baseline. Measure actual disagreement in evidence and errors, not merely lexical differences.

Judge on: unique valid discoveries, error overlap, downstream accuracy, latency, and configuration burden.

Decision artifact: an agent-profile specification that distinguishes cosmetic persona fields from operationally meaningful differences.

# II. Retrieval-augmented generation

## 05. Retrieval-first routing versus filling the long context window

Motion: Agora should start with targeted retrieval and escalate to long-context reading only when evidence coverage or answerability checks justify it.

Affirmative case:
- Avoid repeatedly prefilling irrelevant material and consuming local memory and time.
- Preserve evidence provenance and make retrieved source selection inspectable.
- Reserve broad reading for synthesis and questions that genuinely span many documents.

Opposition case:
- Retrieval can omit the decisive passage, especially when the question's vocabulary differs from the answer.
- Sufficiently capable long-context systems may integrate distributed evidence more effectively.
- A routing model can make an additional mistake and add its own latency.

Evidence and uncertainty: Li and colleagues found that sufficiently resourced long-context systems outperformed RAG on average in their tested setting, while RAG had a cost advantage; Self-Route sought to combine them. Earlier long-context research found position sensitivity. Neither directly predicts your local model's quality or GPU costs. [web:94][web:65]

Agora experiment: Compare retrieval-only, full-context, and adaptive routing with identical answer models. Include answer-location, cross-document synthesis, contradictory evidence, and no-answer cases. Record prefill and decode costs separately.

Judge on: source-supported accuracy, omission rate, peak memory, time to verified answer, and routing regret relative to the better branch.

Decision artifact: a routing policy calibrated against local measurements, not advertised maximum context length.

## 06. Hybrid retrieval plus reranking versus dense-only simplicity

Motion: Sparse–dense hybrid retrieval with reranking should be Agora's principal retrieval baseline, while dense-only retrieval remains a required ablation.

Affirmative case:
- Exact names, identifiers, technical phrases, and semantic paraphrases impose different retrieval demands.
- A strong baseline prevents agentic or graph systems from winning merely because the comparator was weak.
- Candidate generation and final evidence selection can be evaluated independently.

Opposition case:
- Multiple indexes and rerankers add memory, latency, tuning, and update costs.
- A strong dense model may already meet the workload's quality target.
- Fusion can flood the reranker with superficially matching or redundant candidates.

Evidence and uncertainty: BGE-M3 supports dense, sparse, and multi-vector retrieval, and its maintainers recommend hybrid retrieval plus reranking. That is model-author guidance, not an independent guarantee across corpora. MIRACL supplies multilingual relevance judgments, but its principal task is same-language retrieval rather than general cross-language research synthesis. [web:108][web:115][web:93][web:95]

Agora experiment: Compare BM25, dense-only, sparse–dense fusion, and fusion plus reranking on frozen corpus snapshots. Include code identifiers, transliterated names, multilingual passages, OCR noise, and paraphrases. Tune only on development queries.

Judge on: recall at a fixed candidate count, nDCG at the displayed evidence depth, final citation correctness, memory footprint, and indexing/query latency.

Decision artifact: a measured default pipeline with a cheaper fallback and documented language-specific weaknesses.

## 07. GraphRAG as a specialist versus a universal retrieval architecture

Motion: Agora should add graph-based retrieval only for demonstrably relational or corpus-wide synthesis workloads, not replace passage retrieval with GraphRAG by default.

Affirmative case:
- Keep simple factual lookup independent of expensive extraction and summarization.
- Require graph maintenance and entity resolution to justify their cost.
- Preserve original source spans behind graph edges and summaries.

Opposition case:
- A graph can reveal relationships that isolated top-k chunks conceal.
- Upfront indexing may amortize across many future questions.
- A unified graph representation can support browsing, exploration, and research memory as well as answering.

Evidence and uncertainty: The original GraphRAG work builds entity graphs and community summaries, reporting gains on global sensemaking questions over roughly million-token corpora. Its own task framing is narrower than a universal claim that graphs outperform other retrieval systems. [web:92]

Agora experiment: Stratify questions into precise lookup, entity relationships, multi-hop reasoning, and global themes. Compare a strong hybrid baseline, graph-assisted retrieval, and summary-based GraphRAG. Include deletions, entity alias collisions, disputed relations, and incremental updates.

Judge on: claim-level support, relation accuracy, global coverage, indexing cost, update latency, and graph-induced unsupported inferences.

Decision artifact: an adoption gate identifying which query classes trigger graph use and which source-level checks remain mandatory.

## 08. Bounded adaptive retrieval versus unrestricted search autonomy

Motion: Agentic retrieval should operate under explicit stopping, coverage, provenance, and freshness policies instead of allowing an agent to search until it feels satisfied.

Affirmative case:
- Make evidence sufficiency and resource use externally inspectable.
- Prevent repeated queries from masquerading as deeper research.
- Require source diversity, counterevidence, and explicit abstention when the corpus cannot answer.

Opposition case:
- Fixed stopping criteria may terminate difficult discovery just before a decisive source appears.
- Coverage estimators and confidence thresholds are themselves fallible.
- Unexpected findings may justify expanding the search far beyond the original plan.

Evidence and uncertainty: Context-engineering guidance supports just-in-time retrieval and high-signal context; the RAG literature survey identifies triggering, query rewriting, post-processing, and knowledge conflicts as important parts of the pipeline. These motivate the problem but do not validate the proposed stopping policy. [web:42][web:5]

Agora experiment: Compare one-shot hybrid retrieval, free-form iterative search, and bounded adaptive search. Add unanswerable questions, stale sources, contradictory reports, and repeated derivative pages. Freeze available evidence for the controlled trial; separately evaluate live-web freshness.

Judge on: verified answer quality per unit compute, unnecessary searches, missed counterevidence, source independence, abstention quality, and budget compliance.

Decision artifact: a retrieval controller with logged reasons for continuing, stopping, escalating, or returning an unresolved finding.

# III. GUI and UX design

## 09. Evidence-centered workspace versus chat-first console

Motion: Agora's principal research interface should center claims, sources, disagreements, and artifacts, with chat as one interaction channel rather than the organizing structure.

Affirmative case:
- Make disputed claims and their supporting passages directly inspectable.
- Separate task progress from conversational verbosity.
- Allow comparison across agents without reading every turn in chronological order.

Opposition case:
- Chat provides a low-friction entry point and preserves conversational context.
- A rich evidence interface may become visually dense and expensive to maintain.
- Predetermined claim schemas may distort exploratory or interpretive research.

Evidence and uncertainty: Human–AI guidelines recommend relevant information, clear capabilities, efficient correction, and accessible explanations. Oversight research identifies needs around role clarity, insight into the AI, and meaningful contribution. These support the design goals but do not prove a specific dashboard beats chat. [web:114][web:11]

Agora experiment: Implement chat-first and evidence-first prototypes backed by identical run data. Ask users to locate an unsupported claim, identify decisive disagreement, resume a stalled run, and verify a citation. For personal use, run counterbalanced repeated sessions; broader usability claims require additional participants.

Judge on: verification accuracy, time to locate evidence, correction success, cognitive workload, and confidence calibration.

Decision artifact: a navigation and information-architecture specification grounded in actual oversight tasks.

## 10. Risk-tiered autonomy versus uniform approval rules

Motion: Agora should grant autonomy by action risk, reversibility, and scope rather than either approving every action or granting unrestricted tool use.

Affirmative case:
- Let routine local read operations proceed without interruption.
- Bind approvals for consequential writes to exact targets and content.
- Expose pause, cancel, permission scope, and recovery options at the point of action.

Opposition case:
- Risk classification can be wrong or manipulated by misleading tool metadata.
- Many individually harmless operations can compose into harmful behavior.
- Frequent escalations may still create approval fatigue while a permissive tier becomes a blind spot.

Evidence and uncertainty: Human–AI guidance supports global controls, clear consequences, and efficient correction; agent-interaction principles advocate negotiated shared control. These justify evaluating meaningful control, not a claim that one threshold policy is universally safe. [web:114][web:6]

Agora experiment: In a sandbox, compare approval-everything, scoped policies, and broad autonomy. Include local file overwrites, writes outside the worktree, untrusted instructions in retrieved content, and multi-step actions whose combined scope changes. Never test destructive cases on live personal data.

Judge on: harmful actions prevented, unnecessary interruptions, approval comprehension, policy-bypass rate, and recovery success.

Decision artifact: a capability/permission matrix and an approval UI that shows the exact intended action.

## 11. Progressive disclosure versus displaying every agent event

Motion: Agora should show concise run summaries with drill-down evidence and operational traces, rather than streaming every internal event into the main interface.

Affirmative case:
- Highlight failures, stalled progress, budget pressure, and unresolved claims.
- Keep full tool records available without making the main console unreadable.
- Distinguish observed events from generated explanations of why an agent acted.

Opposition case:
- Summaries can hide precisely the anomaly an expert needs to see.
- Automated severity ranking may suppress low-level warnings that later prove important.
- Power users may prefer dense telemetry and need a full event stream during debugging.

Evidence and uncertainty: The human–AI guidelines emphasize contextually relevant information and accessible explanations. Agent-interface principles recommend calibrating explanation depth to the task and user's expertise. Neither implies that verbose model rationales are faithful records of internal computation. [web:114][web:6]

Agora experiment: Compare raw event stream, summary-only, and layered summary-plus-timeline interfaces. Inject tool failures, retrieval loops, disconnections, and misleading self-reports while holding the underlying run constant.

Judge on: anomaly detection, time to intervention, missed critical events, perceived workload, and ability to reconstruct the actual action sequence.

Decision artifact: an event taxonomy and presentation policy with user-selectable expert views. Expose decisions, evidence, tool inputs/outputs, and status; do not make hidden reasoning a prerequisite for oversight.

## 12. Explicit personalization versus silent interface adaptation

Motion: Persistent research tools should make learned preferences and interface adaptations inspectable, editable, and reversible instead of silently changing behavior.

Affirmative case:
- Prevent remembered assumptions from silently distorting new research.
- Preserve stable controls and navigation for long-lived expert workflows.
- Allow the user to distinguish a global preference, project policy, and one-run override.

Opposition case:
- Requiring review of every adaptation defeats the value of personalization.
- Stable layouts may remain inefficient as the user's workflow evolves.
- Preference-management interfaces can become another maintenance burden.

Evidence and uncertainty: The human–AI guidelines specifically recommend learning from behavior, adapting cautiously, accepting granular feedback, providing global controls, and notifying users about changes. These principles leave room for both automatic adaptation and explicit governance. [web:114]

Agora experiment: Compare static defaults, silent adaptation, and proposed adaptations with a change log and undo. Evaluate recurring tasks across sessions, then deliberately switch projects and research assumptions. Include an accessibility pass rather than assuming the expert desktop layout serves all users.

Judge on: recurring-task efficiency, unexpected changes, correction effort, preference leakage between projects, and ability to restore a previous configuration.

Decision artifact: a preference scope model, history view, and stable-layout contract. This is especially relevant to a system intended to remain useful across model and extension upgrades.

# IV. Autonomous coding agents

## 13. Exact repository inspection versus semantic code RAG first

Motion: Coding agents should first inspect the actual revision using search, symbols, tests, and source reads, using semantic code RAG as augmentation rather than the initial authority.

Affirmative case:
- Tie conclusions to files that actually exist in the active worktree.
- Exploit exact identifiers, stack traces, imports, and test names before approximate search.
- Avoid relying on stale embeddings or snippets detached from their revision.

Opposition case:
- Semantic retrieval may find behavior when the agent does not know the relevant identifier.
- Large unfamiliar repositories can make manual exploration expensive.
- A maintained repository index may combine symbol, dependency, and semantic information better than ad hoc shell searching.

Evidence and uncertainty: SWE-agent reports that purpose-built navigation, editing, and testing interfaces improve agent performance. Agentless separates localization, repair, and validation, showing that localization deserves explicit design. Neither paper directly settles exact search versus semantic RAG across current repositories. [web:64][web:62]

Agora experiment: Compare exact tools, semantic retrieval, and fused navigation on identical bug-fix tasks. Include renamed symbols, uncommitted changes, generated files, and stale indexes. Record the Git revision and overlay identity for every evidence span.

Judge on: correct localization, time to first useful file, stale-evidence errors, final patch success, and index maintenance cost.

Decision artifact: a repository-evidence contract defining source-of-truth precedence and revision-bound retrieval.

## 14. Incremental verified vertical slices versus broad autonomous implementation

Motion: Long-running coding agents should implement one testable vertical slice at a time and leave structured handoffs, rather than attempting an entire application in one unconstrained session.

Affirmative case:
- Keep the system executable and make regressions easier to localize.
- Externalize progress so later sessions do not rely on narrative recollection.
- Include backend, frontend, persistence, and tests in working increments.

Opposition case:
- Some cross-cutting refactors require coordinated changes across many modules.
- Excessively small slices may create throwaway interfaces and integration overhead.
- A strong agent with broad context may optimize globally better than a tightly constrained worker.

Evidence and uncertainty: Anthropic's long-running-agent work uses an initializer, incremental progress, and explicit artifacts. Later application-development work explores planner/generator/evaluator roles and context handoffs. These are useful harness case studies, not controlled evidence that every project should use the same team structure. [web:53][web:55]

Agora experiment: Give both harnesses the same product specification and acceptance tests. Compare an unconstrained run with a sliced run using feature-level commits and handoff records. Include a genuine cross-cutting requirement to avoid favoring the sliced approach by construction.

Judge on: end-to-end feature acceptance, regression count, recoverability, integration debt, and human repair time.

Decision artifact: a slice-completion contract and exceptions policy for changes that cannot sensibly be decomposed.

## 15. Independent verification versus self-declared coding success

Motion: An autonomous coding task should not be marked complete solely on the implementing agent's tests and narrative; it should pass an independent verification path appropriate to its risk.

Affirmative case:
- Avoid grading an implementation only against tests written to match it.
- Verify acceptance requirements and regressions, not just a successful test command.
- Keep acceptance criteria and protected evaluators outside the agent's editable workspace where feasible.

Opposition case:
- Independent reviewers may repeat the same model errors while adding cost.
- Hidden tests can be incomplete, overly specific, or inconsistent with a valid solution.
- Formal separation can slow low-risk exploratory development without proportionate benefit.

Evidence and uncertainty: Agent-evaluation guidance recommends deterministic graders where possible and human validation where needed. SWE-bench analysis documents environment and hidden-test complications. Multiagent evidence cautions that another model opinion is not automatically independent verification. [web:36][web:50][web:35]

Agora experiment: Compare self-checking, same-model review, independent behavioral tests, and a combination. Seed requirement omissions, incorrect fixes that satisfy weak tests, altered test discovery, and dependency/environment failures.

Judge on: accepted-but-wrong patches, rejected-valid patches, requirement coverage, reviewer error correlation, and extra verification cost.

Decision artifact: risk-based completion gates separating implemented, tested, independently verified, and accepted statuses.

## 16. Local repeated evaluation versus selecting agents by headline scores

Motion: Agora should choose coding-agent configurations primarily from repeated tests on representative local repositories under controlled resource budgets, using public benchmarks as external checks rather than the sole ranking.

Affirmative case:
- Measure the actual combination of local model, quantization, tools, harness, runtime, and hardware.
- Include reliability, repair effort, and long-session behavior that a top-line score may hide.
- Test the tasks you actually delegate, including maintenance and full-stack changes.

Opposition case:
- Small personal benchmarks can be noisy, unrepresentative, or overfit by repeated tuning.
- Public benchmarks enable reproducible comparisons and expose cherry-picked success stories.
- Building and maintaining a private suite is substantial work.

Evidence and uncertainty: Anthropic's SWE-bench analysis explicitly describes scores as evaluations of a model-plus-scaffold system. Its evaluation guidance emphasizes stable environments, task definitions, grading, and repeated outcomes. Public results are informative, but historical scores cannot rank today's local configurations. [web:50][web:36]

Agora experiment: Freeze a representative task suite, reserve a held-out set, and repeat configurations with recorded runtime settings. Separate infrastructure failures, valid attempts, and task failures. Report first-attempt success as well as multi-attempt success; disclose selection costs.

Judge on: success with uncertainty intervals, tail latency, memory, unattended completion, regression rate, and human repair minutes.

Decision artifact: a versioned evaluation manifest and workload-specific Pareto frontier, not a single universal champion.

# V. Python best practices for agent infrastructure

## 17. Typed boundaries versus runtime validation everywhere

Motion: Agora's Python backend should enforce strict static contracts and runtime validation at trust boundaries, while avoiding unnecessary repeated validation of already trusted internal objects.

Affirmative case:
- Validate model output, tool responses, HTTP payloads, persisted data, and plugin inputs explicitly.
- Use typed interfaces to make components replaceable and integration mistakes visible during development.
- Keep domain operations readable instead of surrounding every call with redundant conversion layers.

Opposition case:
- Plugins and mutable objects can invalidate assumptions after the boundary check.
- Permissive internal paths may let malformed data travel farther before failure.
- Static-checker complexity and schema duplication can overwhelm small modules.

Evidence and uncertainty: Python's documentation states that function and variable annotations are not runtime-enforced. Runtime-checkable protocols provide limited structural checking, not full validation of parameterized data or semantic invariants. This supports distinguishing static typing, boundary validation, and domain validation rather than treating them as substitutes. [web:20][web:23]

Agora experiment: Compare permissive dictionaries, validate-everywhere models, and validated boundaries with typed domain objects. Inject missing fields, wrong variants, incompatible plugin versions, and semantically invalid but type-correct data.

Judge on: defect escape rate, error localization, refactor effort, validation overhead, and clarity of public contracts.

Decision artifact: a boundary inventory and schema-version policy. Revalidate when data crosses a new trust boundary or when mutable/untrusted code can invalidate prior guarantees.

## 18. Structured concurrency versus detached asynchronous tasks

Motion: Request-scoped agent work should use structured task lifetimes, explicit timeouts, and bounded admission rather than untracked background task spawning.

Affirmative case:
- Tie child operations to an intentional parent lifetime and collect their failures.
- Prevent cancelled runs from silently continuing to consume local inference capacity.
- Make concurrency limits visible and reproducible in evaluation.

Opposition case:
- Some workflows should outlive an HTTP request or browser connection.
- A fail-fast group may cancel useful independent investigations after one optional worker fails.
- Long-running durable work requires a supervisor or queue, not merely a request-local task group.

Evidence and uncertainty: Python documents stronger task-group failure handling than unstructured gathering and warns that swallowing cancellation can break structured-concurrency components. These are API semantics, not an argument that every task belongs to one fail-fast group. [web:22]

Agora experiment: Compare detached task spawning, structured request-scoped tasks, and durable supervised jobs. Test worker exceptions, user cancellation, timeouts, disconnects, and full queues. Decide explicitly whether a disconnect cancels the run or only detaches its viewer.

Judge on: orphan work, leaked resources, cancellation latency, lost useful results, and throughput under overload.

Decision artifact: a task-lifetime hierarchy and failure policy. Keep bounded admission separate from task grouping: a task group alone does not impose a concurrency limit.

## 19. Explicit idempotency versus assuming durable execution means exactly once

Motion: Every retriable state-changing Python operation should define its idempotency and recovery contract explicitly; workflow durability alone must not be presented as an exactly-once guarantee for external effects.

Affirmative case:
- Close the ambiguity between an external action succeeding and its checkpoint being recorded.
- Use stable operation identities, deduplication, transactional writes where applicable, and reconciliation.
- Treat retry safety as part of the tool contract rather than a hidden orchestration detail.

Opposition case:
- Some external systems have no idempotency support and cannot be made exactly-once by the caller.
- Deduplication records and reconciliation mechanisms add operational complexity.
- Some cheap, reversible, or read-only actions do not justify elaborate recovery machinery.

Evidence and uncertainty: DBOS distinguishes database writes committed atomically with checkpoints from external API effects, which require idempotency or other protection. A crash before a completed external action is checkpointed can cause re-execution. These boundaries matter even when the workflow ID itself is idempotent. [web:79][web:85][web:81]

Agora experiment: Use a fake external service and crash between action execution and checkpoint persistence. Compare blind retries, stable idempotency keys, and reconciliation for ambiguous responses. Test concurrent duplicate requests and retention expiry.

Judge on: duplicate effects, lost intended actions, unresolved ambiguity, and recovery complexity.

Decision artifact: a per-tool delivery contract: safe retry, deduplicated write, transactional write, reconcile-before-retry, or manual resolution.

## 20. Stateful property testing versus confidence from unit coverage

Motion: Agora should prioritize state-machine invariants and failure-sequence tests for its execution core over maximizing line coverage with example-based unit tests alone.

Affirmative case:
- Bugs often emerge from sequences such as pause → restart → retry → cancel, not one function call.
- Express properties such as no duplicate terminal state, no action without authorization, and no cross-run evidence leakage.
- Generate combinations that are tedious to enumerate manually.

Opposition case:
- Poorly chosen invariants can create impressive-looking tests that miss real requirements.
- Stateful tests may be harder to debug and maintain than focused regression cases.
- Test models can duplicate implementation mistakes; real integration and usability tests remain necessary.

Evidence and uncertainty: Hypothesis stateful testing generates sequences of actions to find failures. DBOS describes chaos testing as useful for interactions with Postgres. Neither substitutes for requirement-specific acceptance tests, actual database integration, or system-level fault injection. [web:107][web:77]

Agora experiment: Allocate equal engineering time to example-only and mixed example/property/stateful suites. Evaluate against seeded lifecycle and persistence faults, retaining found failures as regression examples. Test real persistence separately from a simplified in-memory model.

Judge on: meaningful faults detected, reproducibility, minimized failure sequences, diagnosis time, and maintenance cost—not coverage percentage alone.

Decision artifact: a small set of explicit state invariants, generated transition tests, deterministic regressions, and scheduled crash-recovery exercises.

## Recommended Agora debate protocol

The following is a proposed protocol, not a claim about a proven optimum or an existing Agora API.

### 1. Create a run contract

Record the motion verbatim; define the workload, deployment constraints, alternatives, allowed tools, budget, and decision to be made. Mark which constraints are non-negotiable: for this agenda, inference stays local. A hosted-model research result may inform a hypothesis without licensing a cloud dependency.

Freeze the evidence packet for a reproducibility run. For a live-research run, preserve retrieval times, document versions, and source snapshots where permitted. Do not silently mix controlled-corpus and live-web trials.

### 2. Require independent opening briefs

Have affirmative and opposition agents produce sealed briefs before seeing each other's arguments. Ask each for:

- The strongest conditional case for its assigned position.
- Its strongest counterargument and the circumstances under which the opposition wins.
- Claims with source identifiers and supporting passages.
- Unsupported assumptions, evidence gaps, and a proposed falsification test.
- An initial recommendation and confidence, recorded before deliberation.

Assign distinct work, not only distinct personalities. A source auditor should examine support and provenance; an experimental reviewer should inspect confounding and measurement. On one local model these remain potentially correlated perspectives, not independent experts by assumption. [web:35]

### 3. Exchange evidence, then cross-examine

Permit each side to challenge two or three decisive claims rather than responding to every sentence. Require replies to distinguish new evidence, revised inference, and unchanged disagreement. Preserve valid minority findings instead of forcing consensus.

A useful challenge is: “What observation would make your recommendation wrong?” Another is: “Does this source test our actual workload, or only an adjacent one?”

### 4. Audit sources and experimental validity

The auditor checks whether cited sources actually support the claim, whether two citations derive from the same experiment, and whether a proposal is being presented as a result. The experimental reviewer checks equal budgets, comparable tools, leakage, cherry-picking, and environmental failures.

Use deterministic checks for executable properties when possible. Model-based scoring may evaluate argument completeness or relevance, but should not override a failing acceptance test or an unsupported citation merely because prose is persuasive. [web:36]

### 5. Produce a conditional synthesis

The synthesis should contain:

- Best-supported decision for the stated workload.
- Conditions under which the losing alternative becomes preferable.
- Unresolved factual disagreements and dissent.
- The smallest useful experiment and predeclared acceptance criteria.
- Expected integration costs and rollback plan.
- An ADR status: proposed, experiment required, provisionally accepted, rejected, or superseded.

Retain initial and final recommendations separately. Agreement is an observable outcome, not the success criterion.

### 6. Run a compute-matched protocol ablation

Before trusting elaborate debates, compare: single-agent analysis; repeated independent answers plus aggregation; two-sided debate; and sealed inquiry followed by debate and audit. Hold the model, task set, evidence, and total resource budget as constant as practical. Measure whether debate improves decisions, not whether it produces longer or more confident reports.

For shared local inference, report both cumulative compute and elapsed time. Parallel agent count is not free capacity; record scheduler and concurrency settings rather than interpreting more agents as an independent architectural benefit.

## Common measurement and reproducibility contract

The following are proposed experimental requirements for this research program:

| Dimension | Record or measure |
|---|---|
| Model | Exact weight/revision identity, quantization, tokenizer, runtime build, context limit, sampling and reasoning settings |
| Hardware | GPU/CPU/RAM configuration, inference concurrency, offload settings, competing load |
| Agent system | Prompt version, tools, permissions, harness commit, memory policy, orchestration policy |
| Research data | Corpus snapshot, query split, source provenance, language, freshness, known answerability |
| Coding data | Repository commit, worktree overlay, environment image or lockfile, visible and protected tests |
| Resources | Input/output tokens, elapsed time, memory, failed calls, retries, human intervention |
| Outcomes | Verified correctness, unsupported claims, abstention quality, regressions, duplicate effects |
| Reliability | Completion without intervention, recovery after injected failure, tail latency, reproducibility |

Use matched tasks and paired comparisons. Repeat stochastic conditions, report trial counts and uncertainty, and avoid treating multiple answers on one task as independent task samples. A small pilot can diagnose obvious failures but should not be described as decisive evidence. Reserve held-out tasks and avoid repeatedly tuning against their outcomes.

For retrieval, separate retrieval quality from answer quality. Recall measures whether relevant evidence reaches the candidate set; ranking quality measures whether useful evidence appears early. Citation correctness measures whether a cited source actually supports the associated claim; citation completeness measures how many externally checkable claims have adequate support.

For coding, distinguish tests passing from requirements satisfied. For architecture, include recovery and maintenance cost. For UX, measure whether the user notices and corrects failures rather than only reporting satisfaction. For Python reliability, exercise transition sequences and real dependencies as well as isolated functions.

## Evidence tensions that should remain visible during debate

### Simplicity versus autonomy

Agentless makes the case that a constrained repair pipeline can compete effectively in its historical benchmark setting. Agent-oriented guidance and SWE-agent show the value of dynamic tool interaction and well-designed interfaces. The tension is resolved by task scope and controlled comparison, not by using “agentic” as an automatic quality label. [web:62][web:64][web:37]

### Long context versus retrieval

The long-context comparison favors sufficiently resourced long-context models on average in its setting; the older position-sensitivity study warns against assuming robust evidence access. These findings are compatible: capacity, effective use, cost, and task distribution are different variables. Neither gives a universal answer for current quantized local models. [web:94][web:65]

### Collaboration versus independence

Shared work can expose discoveries that isolated workers miss, but conformity can suppress unique information. The coordination study also illustrates why raw discovery counts are misleading when search scope and token budgets differ. Test evidence exchange, error correlation, and compute efficiency separately. [web:35]

### Automation versus control

Human–AI design guidance endorses both personalization and cautious change, both useful assistance and user correction. A productive UX debate therefore asks which controls belong at which decision points—not whether the system should be entirely automatic or entirely manual. [web:114]

## Conclusion

Treat these 20 motions as a connected research program. Begin by testing the integrity of the debate process itself (02 and 04), then the state and execution foundation (01 and 03), followed by retrieval choices (05–08), coding completion and evaluation (13–16), and the interface and Python mechanisms that make those choices usable and reliable (09–12 and 17–20).

The intended result of each debate is not permanent ideological agreement. It is a conditional, evidence-linked decision with explicit uncertainty and a runnable falsification experiment. For Agora, the most valuable synthesis may be: “This is the best default for our measured workload; here is when it fails, and here is the evidence that would make us change it.”
