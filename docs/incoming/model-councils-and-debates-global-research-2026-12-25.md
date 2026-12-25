# Model Councils and Model Debates
## A global research synthesis, newest papers first

Research cutoff: December 25, 2026  
Prepared for: a technically advanced, local-first AI and autonomous-agent builder  
Format: standalone Markdown research report

## Reading and evidence conventions

This report starts with the most recently located papers, then develops an executive synthesis, the historical foundations, a comparative taxonomy, engineering implications, and an evaluation program. It covers model councils, multi-agent debate, multi-model deliberation, ensemble aggregation, debate-based evaluation, and debate as scalable oversight. These are related but not interchangeable research programs.

Inline source markers such as [web:32] resolve through the source audit ledger at the end of this document. The ledger contains titles and original URLs so that this file remains useful outside the originating conversation. Claims labeled “reported” describe the source authors’ findings, not an independent replication. Recommendations and proposed experiments are identified as synthesis rather than established results.

Scope limitation: this is an extensive, targeted international literature synthesis, not a preregistered systematic review or an exhaustive census of every language, repository, or December submission. Searches used English terminology, including multilingual and cultural-debate research. Primary paper pages, selected full-text passages, proceedings records, and first-party software documentation received priority. Not every paper was read in full, code was not executed, and no new benchmark was run. Dates distinguish initial arXiv submission from later versions and conference publication when the retrieved records permit it.

# 1. The newest research: December 2026, in reverse chronological order

## 1.1 December 24: GCL-MAD—localize disagreements before spending verification compute

Paper: *GCL-MAD: Graph-Guided Conflict Localization for LLM Multi-Agent Debate*, Qiqi Wan and colleagues. First arXiv submission: December 24, 2026. The retrieved record is a new preprint; conference acceptance was not established. [web:32]

The central change is the unit of communication. Instead of repeatedly exchanging complete candidate solutions, agents produce structured epistemic components: answers, assumptions, skeptical points, and boundary conditions. A graph-construction agent identifies relationships and explicit conflicts between these components. Verification is routed to selected conflicts rather than entire discussions. [web:32][web:80]

The paper evaluates two backbone models over six principal reasoning benchmarks and includes additional challenging-reasoning experiments. Its appendix reports positive final-answer correction gains in four analyzed settings, ranging from +0.73 to +5.80 percentage points. These are local results, not a general expected improvement for arbitrary councils. [web:80]

Important qualifications from the authors’ limitations section:

- Evaluation focuses on objective problems with short, verifiable answers; applicability to open-ended research remains unresolved.
- Graph nodes are structured fields, not necessarily atomic factual claims.
- The graph routes verification; it does not implement graph propagation or path-based inference.
- The routing comparison does not isolate the graph representation from the LLM conflict-review process.
- Conflict confidence is ordinal model judgment, not a calibrated probability.
- Overall token cost is not uniformly lower than competing debate methods.
- Some gains are within run-to-run variance on moderate-size benchmark subsets. [web:80]

Research significance: the promising idea is selective, inspectable verification, not the mere presence of a graph. For a research application, this motivates a claim-and-evidence layer, but does not yet validate a general knowledge-graph council.

## 1.2 December 20: Socratic questioning as an alternative to adversarial argument

Paper: *Socratic Elenchus-Inspired Multi-Agent Debate for Mitigating Hallucinations in Large Language Models*, Jiacheng Huang, Tao Han, Ning Yu, and Xiaoyin Yi. The arXiv deposit is dated December 20, 2026; its metadata identifies an accepted manuscript and a journal version in *Expert Systems with Applications*. The arXiv date should not be mistaken for the original journal-publication date. [web:33]

The protocol has three phases: initial answers, iterative Socratic questioning, and final judgment. Its intended mechanism is to expose assumptions, clarify ambiguous definitions, and resolve inconsistencies rather than reward rhetorical victory. The authors report factual-accuracy improvements on both open-source and commercial models relative to strong baselines. Exact improvement magnitudes and complete budget accounting were not established from the retrieved abstract. [web:33]

Practical interpretation: “What assumption makes this answer work?” and “What observation would falsify it?” are more diagnostically useful interventions than repeatedly asking an agent to defeat another agent. Whether that advantage survives matched-budget evaluation in a particular application remains a question to test.

## 1.3 December 17: optimize the single agent before assuming a council is necessary

Paper: *What Do Additional Agents Buy? A Controlled Comparison of Single- & Multi-Agent Systems*, Max Ruiz Luyten, Rahul Duggal, Tomas Pfister, Mihaela van der Schaar, and Jinsung Yoon. First submitted December 17, 2026. This is broader multi-agent research, not a debate-only study. [web:21]

The study compares optimized single-agent and multi-agent systems across reasoning, business automation, document research, and software engineering. On the newest backbones tested in that paper, the optimized single-agent systems match or beat all compared multi-agent systems, with reported cost and median-latency advantages reaching threefold in some comparisons. The authors also report that reproducing the same workflow in one context removes the multi-agent advantage when test-time compute is matched. [web:21]

The exceptions matter: gains from additional agents appear with older or weaker backbones, where fresh contexts can counteract early stopping or long-trajectory accuracy plateaus. This is particularly relevant to local models: frontier cloud-model findings cannot simply be projected onto a smaller locally hosted model. Conversely, “small models need teams” is not established without a controlled local comparison. [web:21]

Research significance: the baseline must be an optimized single agent with comparable resources, not a weak one-shot prompt. Multiple contexts are an architectural resource, not proof of superior collective reasoning.

## 1.4 December 15: ArguSway—stance change can track priors rather than argument quality

Paper: *ArguSway: Priors, Not Arguments, Drive Stance Change in Multi-Agent Political Debate Between Large Language Models*, Adib Sakhawat, Tahsin Islam, and Takia Farhin. First submitted December 15, 2026. [web:34]

The authors study four OpenAI models, 84 political statements, and ten-turn debates across model pairings: 1,008 debates and 20,160 speeches. Three decision models rate speeches. Ten argument features explain only 0.6% of the variance in an opponent’s next stance movement. Model identity and assigned side are much more predictive. Concessions occur in 96% of speeches even though substantive stances move little. [web:34]

This is evidence about the tested political setting, not proof that all factual debate is insensitive to evidence. It does establish a serious warning for applications that interpret polite concessions or consensus as successful deliberation. The design also depends on model-based judgments of argument features and political positioning. [web:34]

Engineering consequence: record the specific claim changed, its previous and new status, and the evidence responsible. A courteous acknowledgment is not a belief revision.

## 1.5 December 13: verification ability determines whether discussion adds value

Paper: *Consensus Without Verification: When Does Multi-Agent Debate Outperform Majority Voting?*, Qiaohong Zhang, Jialong Chen, Zhihai Hu, and Chuan Chen. First submitted December 13, 2026; the record states acceptance to AAAI 2027, a future conference relative to this report’s cutoff. [web:31]

The study evaluates fourteen models—seven instruction-tuned and seven reasoning models—from seven model families on six datasets. Debate is compared with the initial majority vote. Instruction-tuned models have negligible or negative average improvements; the evaluated reasoning models have positive, but highly variable, gains. More rounds increase consensus without reliably increasing accuracy. [web:81]

A useful model-specific example is Qwen3-30B-A3B: mean accuracy rises from 74.69% for the initial majority vote to 82.48% after standard debate, a 7.79-percentage-point difference in the study’s configuration. In contrast, the corresponding change for Qwen2.5-32B is approximately zero. These comparisons are not themselves a claim of superiority over equal-budget private revision. [web:81]

The paper’s selective-debate procedure restricts discussion to uncertain initial group decisions and models with useful verification behavior. Across its seven reasoning models, the authors report a mean 4.05-percentage-point improvement over compute-matched majority voting while using 65.7% fewer inference tokens than standard debate. These are two different baselines and must remain distinct. [web:81]

The mechanism is more important than the headline: correction must exceed both correct-evidence loss and harmful social influence. The authors’ controlled peer-support tests distinguish sensitivity to the majority from the ability to identify a correctly reasoned answer. [web:81]

## 1.6 December 11: incentives can produce free riders

Paper: *When Debaters Are Self-Interested: Free-Riders Emerge in Multi-Agent Debate*, Yifei Zou and colleagues. First submitted December 11, 2026; the record states acceptance to AAAI 2027. [web:82]

In the authors’ experimental setting, a single free rider among four debaters reduces its own inference cost by 64.7–79.2% while retaining approximately one quarter of total reward. The paper models debate as a public-goods game and studies a deposit-refund mechanism under formal assumptions. [web:82]

This concerns agents operating under the study’s cost-and-reward incentives. It does not show that an ordinary, centrally orchestrated council spontaneously optimizes its own money. Its relevance is strongest for marketplaces, independently operated agents, reward-trained participation, and systems that score visible contribution without measuring independent work.

Design interpretation: require an independent initial submission before exposing peer answers, and distinguish original evidence acquisition from copied agreement. Treat financial mechanism designs as research proposals requiring their own validation, not a turnkey governance solution.

## 1.7 December 2: the strongest recent methodological challenge

Paper: *Does Multi-Agent Debate Beat Sampling? Correction, Dependence and Measurement Error*, Yongsheng Lian. First submitted December 2, 2026. This is a preprint; its abstract says code and data will be released upon publication. [web:35]

The study reruns four published pipelines and conducts controlled experiments with six open-weight models on four reasoning benchmarks. It compares debate with equal-call independent sampling and matched private revision, then decomposes changes into individual correction, dependence between answers, final vote size, and scoring error. [web:35][web:99]

Its most consequential findings are methodological:

- Rescoring identical outputs with a validated answer reader changes an apparent Debate-or-Vote decline of 5.4 points into a 0.4-point increase.
- Correcting seed and chat-template problems changes an apparent DMAD improvement into a 3.9-point loss under the study’s reader.
- In the controlled comparisons, debate beats equal-call sampling only for one model/benchmark/token-limit combination, by 3.1 points.
- It does not beat matched private revision in that setting; increasing the token limit reduces the sampling advantage to 0.5 points. [web:35][web:99]

These reruns do not establish that the original authors committed the same errors in their original environments. The paper explicitly notes that unavailable original outputs, models, and services prevent attributing replication gaps that way. [web:99]

Research significance: an agent can become individually more accurate after discussion while the team becomes no better, because its members become correlated and the final vote uses fewer independent answers. A council benchmark needs to measure both effects.

# 2. Executive synthesis

## 2.1 The answer in one paragraph

Model councils are useful as structured systems for independent proposals, comparative review, verification, and transparent decision support. Model debate is not a reliable general-purpose accuracy multiplier. The strongest recurring pattern is conditional benefit: diverse initial hypotheses, truth-sensitive verification, controlled information exchange, and selective escalation can help; repeated social interaction and forced agreement frequently add cost without dependable improvement. Recent controlled studies make private revision, independent voting, and optimized single-agent workflows mandatory comparators. [web:37][web:43][web:81][web:99][web:21]

## 2.2 What has become clearer

| Research question | Best-supported answer from the reviewed evidence | Confidence and boundary |
|---|---|---|
| Do multiple independent attempts help? | They frequently provide much of the gain attributed to debate. [web:37] | Strong reason to include sampling controls; not a universal improvement guarantee. |
| Does communication itself help? | Sometimes, but its incremental benefit is highly model-, task-, and protocol-dependent. [web:81][web:99] | Mixed evidence; no universal answer. |
| Is more consensus better? | Consensus can grow without accuracy improving. [web:81] | Strong caution against consensus as a correctness metric. |
| Is diversity important? | Model-family, candidate, and multilingual diversity can improve useful hypothesis coverage. [web:52][web:22][web:87] | Diversity must be competent and relevant, not merely stylistic. |
| Does confidence weighting help? | It can when confidence predicts correctness; raw self-reported certainty is not sufficient. [web:22][web:43] | Calibration-dependent and distribution-sensitive. |
| Are councils better than a strong single agent? | Not necessarily; optimized single-context workflows can match or exceed multi-agent alternatives in recent controlled tests. [web:21] | Broader MAS evidence; local small-model results need separate testing. |
| Is targeted verification promising? | Yes; recent work routes checking to localized conflicts rather than entire discussions. [web:80] | Early, task-bounded evidence. |
| Does political or moral debate reveal unbiased judgment? | Not reliably; priors, order, model identity, and protocol shape outcomes. [web:34][web:1] | Do not equate group agreement with value neutrality. |

## 2.3 Recommendation for a local research society

Proposed default:

> Independent research → structured claims and source links → selective challenge → external or task-specific verification → synthesis with preserved dissent.

Use a council as an optional research instrument, not as the mandatory execution path for every prompt. Keep a strong single-agent route and an independent-panel route. Escalate only when the expected benefit of another check justifies its latency and compute. This is an engineering synthesis of the evidence, not a published universal optimum. [web:81][web:99][web:21]

# 3. What the terms mean—and why confusion causes bad comparisons

The following is an operational vocabulary for this report, aligned with the participants/interaction/agreement dimensions identified by the 141-study survey. Terminology remains inconsistent across the literature. [web:2][web:97]

| Term | Operational meaning | What it does not establish |
|---|---|---|
| Model council | A panel with independent contributions and some review or synthesis mechanism. | That genuine multi-round debate happens. |
| Multi-agent debate | Agents see, challenge, or revise in response to other agents’ outputs. | That agents use different model weights. |
| Multi-model debate | Debate involving distinct model instances or families, with actual weight diversity when specified. | Independent training data or statistically independent errors. |
| Self-consistency | Multiple sampled solutions aggregated without peer discussion. | Inter-agent error correction. |
| Private revision | An agent revises its own answer without seeing peers. | A communication benefit. |
| Mixture-of-Agents | Layered generation conditioned on previous agents’ outputs. | Adversarial debate or claim verification. |
| Debate-based evaluator | Agents deliberate to evaluate another answer or artifact. | Objective ground truth. |
| Scalable-oversight debate | Stronger agents argue before a weaker judge. | That a deployed system has solved alignment. |
| Agent society | Persistent identities, memories, topics, and interactions over time. | That short-lived benchmark findings transfer to long-term social behavior. |

A three-stage council—answers, anonymous ranking, chairman synthesis—is structurally different from a five-round adversarial debate. Both differ from a tool-using research team dividing a task. Their latency, failure modes, and valid baselines differ as well. The Karpathy implementation documents the three-stage pattern directly; the systematic survey explains why implicit configuration differences make cross-study comparisons unreliable. [web:36][web:97]

# 4. Earlier 2026 research: the mechanisms behind the December results

## 4.1 A survey of 141 studies: the field has explored a narrow default

*Multi-Agent Debate Strategies: Survey, Taxonomy, and Challenges*, Quim Motger, Marc Oriol, Jordi Marco, and Xavier Franch, was submitted July 28, 2026. The retrieved record states that it is under review at ACM Computing Surveys. Its corpus covers 141 primary studies published in 2023–2025; it does not include all research through December 2026. [web:2][web:97]

Its three dimensions are:

1. Participants: models, roles, knowledge, and composition.
2. Interaction: topology, scheduling, message representation, and memory.
3. Agreement: voting, judgment, consensus, and other resolution rules. [web:2]

The review finds that static, fully connected discussion, verbatim exchanges, short-term memory, and voting are common defaults rather than the outcome of comprehensive comparative optimization. It identifies sparse topologies, embedding-based communication, and persistent memory as comparatively underexplored. It also flags incomplete configuration reporting, closed-model dependence, and weak joint reporting of cost and quality. [web:97]

Interpretation: there is no evidence-based reason to inherit all-to-all, full-transcript discussion as the default architecture of a new system.

## 4.2 Confidence and diversity affect different stages

*Demystifying Multi-Agent Debate: The Role of Confidence and Diversity*, Xiaochen Zhu and colleagues, appears in Findings of ACL 2026; the retrieved arXiv version is dated June 1, 2026. It separates candidate-pool diversity from confidence-modulated belief updates. [web:22][web:43]

Diversity increases the likelihood that a correct hypothesis appears initially. Confidence controls how contributions influence later decisions. These are different mechanisms and should have separate ablations. The full text also matters for implementation: diversity-aware initialization is training-free but samples a larger candidate pool; confidence modulation involves training to improve confidence behavior. It would be misleading to describe the entire method as a zero-cost prompt change. [web:22]

The theory uses a simplified Dirichlet–categorical model and homogeneity assumptions. The authors acknowledge that this abstraction omits richer reasoning dynamics, position effects, heterogeneous agents, and much of real-world interaction. Their experiments focus on English QA. [web:22]

## 4.3 Adaptive engagement instead of fixed rounds

*Efficient Multi-Agent Reasoning via Confidence-Guided Adaptive Debate* introduces LASE, a leader–supporter architecture that selectively invokes interaction when conditions are expected to favor a useful signal. Its retrieved arXiv PDF is dated October 12, 2026. The authors report multi-agent-level performance with near-single-agent token cost in their settings. Exact generalizable savings were not established here. [web:24]

Treat this as a promising design direction: make discussion conditional on predicted value rather than automatically allocating the same number of rounds to every task. Its dates and venue should be checked directly when preparing a formal bibliography; the retrieved PDF includes conference-formatted metadata alongside a later arXiv deposit. [web:24]

## 4.4 Message retention and sparse communication

*Efficient Multi-Agent Debate via Diversity-Aware Message Retention*, a March 2026 preprint, studies selective propagation to reduce redundant or noisy exchanges and reports improved performance across reasoning and QA benchmarks, especially as the agent count grows. These are author-reported findings; this report did not inspect its full experimental tables. [web:96]

MAD-Logic, listed as an ICLR 2026 poster, combines natural-language and symbolic-language reasoning. Agents refine translations into different symbolic representations, then debate with solver-based and natural-language signals. It also uses adaptive sparse communication based on confidence and information gain. Its abstract reports improved logical QA and reduced computational cost over three datasets. [web:93]

These approaches support a useful distinction: reduce redundant traffic, but preserve genuinely different evidence and methods. Simply shortening every message is not the same intervention as selecting which claim needs to be communicated.

## 4.5 Multilingual diversity: global research changes the design space

*MELD: Multilingual Ensemble via Logical Debate*, Sehyeok Kang, Jaejun Ryu, and Se-Young Yun, appears in COLM 2026 proceedings. Agents reason in different languages and exchange their outputs. The paper reports first place in 14 of 28 evaluated cases and second place in seven; it also reports multilingual debate beating its monolingual counterpart in 42 of 48 language-combination comparisons. These counts refer to that paper’s experimental cases, not independent studies. [web:87]

Its mechanism analysis finds that multilingual conditioning itself supplies much of the increased trajectory diversity. Debate then exchanges and refines those alternatives. This makes multilingual self-consistency a necessary baseline: otherwise gains from language variation may be incorrectly attributed to discussion. The authors also note that weak language capabilities can limit benefit and that language sets were fixed rather than adaptively selected. [web:87]

For historical linguistics and anthropology, language variation is worth testing, but it does not confer scholarly authority. A multilingual answer still needs quotations, source-language competence, and discipline-specific verification. This is a proposed evaluation priority, not a finding that MELD validates historical research.

## 4.6 Cultural deliberation is not reducible to English accuracy

*Mitigating Cultural Bias in LLMs via Multi-Agent Cultural Debate*, Qian Tan and colleagues, appears in Findings of ACL 2026. The paper introduces Chinese–English evaluation and cultural-persona debate. It finds that Chinese prompting can shift bias toward East Asian perspectives rather than eliminate bias. Its reported “No Bias Rate” differs substantially depending on whether an LLM judge or a multi-agent vote evaluates the output. [web:88]

That evaluator dependence is itself important. A council can improve a chosen cultural metric while leaving unresolved whose values the metric encodes. Cultural representation, plural answers, and explicit disagreement may be more appropriate than forcing one supposedly neutral conclusion. [web:88]

## 4.7 Process evaluation beyond final answers

*A Diagnostic Study of Multi-Agent LLMs for Real-World Debates*, an ICML 2026 poster by Priya Pitre and colleagues, evaluates engagement, responsiveness, influence asymmetry, balance, stability, and agent utility. It reports that these process diagnostics align more closely with human judgments than outcome-only measures in the studied real-world debate settings. [web:3]

*Deliberation in Silico*, Christine Sheldon, Michael Laver, and Slava Jankin, compares LLM simulations with verbatim EU Council records. Across 140 simulations, institutional context and procedural structure shape behavior, including compromise-seeking and participation patterns. The authors call the work proof-of-concept validation, not a universal demonstration of realistic institutional simulation. [web:12]

Together these papers motivate evaluation of how a council reached its answer, especially when no single correct answer exists.

# 5. Foundations: how the field reached its present state

## 5.1 2018: debate as scalable oversight

Irving, Christiano, and Amodei proposed *AI safety via debate*: two agents compete to persuade a human judge with short statements. The work includes an idealized complexity-theoretic motivation and small image-task experiments. These are conceptual and proof-of-concept foundations, not guarantees about practical LLM councils. [web:51][web:60]

The enduring question is whether a weaker evaluator can identify truth by observing disagreement among stronger systems. This is different from asking whether several copies of a model solve a benchmark better than one copy.

## 5.2 2023–2024: cooperative debate improves early-model benchmarks

Du and colleagues’ *Improving Factuality and Reasoning in Language Models through Multiagent Debate* was submitted in May 2023 and presented at ICML 2024. Multiple model instances propose answers, examine peers’ responses, and revise over rounds. The project reports improvements in mathematical, strategic, and factual tasks; its principal setup uses three agents and two rounds. [web:38][web:42]

The important historical contribution is the demonstration that inference-time interaction can produce useful correction. The modern qualification is that gains over a single initial answer do not isolate gains over independent sampling, matched private revision, or a compute-matched stronger baseline. [web:99]

## 5.3 ReConcile: heterogeneous round-table discussion

Chen, Saha, and Bansal’s ReConcile appears at ACL 2024. It combines diverse LLMs, multi-round discussion, and confidence-weighted voting. Across seven benchmarks it reports improvements over prior single-agent and multi-agent baselines of up to 11.4%, with model diversity critical in its analysis. The abstract’s percentage wording should not be converted into a universal relative or percentage-point claim without the exact corresponding table. [web:52]

Its lasting lesson is that heterogeneous participation and competent aggregation can matter. It does not establish that arbitrarily mixing providers is better than selecting the best single model at the same total cost.

## 5.4 Mixture-of-Agents: synthesis without adversarial debate

Wang and colleagues’ Mixture-of-Agents paper was first posted in June 2024 and published at ICLR 2025. Multiple models in each layer consume prior-layer responses and produce improved candidates. The original abstract reports 65.1% on AlpacaEval 2.0 versus 57.5% for GPT-4 Omni; the conference paper reports a revised 65.8% figure. These are version-specific results and preference-style evaluation scores, not general factual-accuracy percentages. [web:50][web:53]

MoA shows the value of multi-output conditioning and synthesis, but it should not be used as evidence that adversarial debate is the causal ingredient. The system’s cost, aggregation mechanism, evaluator, and version all matter.

## 5.5 Debate as an evaluator

ChatEval, introduced in 2023, uses multiple agents to evaluate generated text. Its reported objective is better alignment with human evaluation, rather than directly solving the original user task. This is a separate use of councils: constructing an evaluator rather than constructing an answer. [web:89][web:92]

Using several model judges may make review more transparent, but shared biases can survive aggregation. A multi-agent evaluator needs evaluation against human or objective outcomes; agreement among judges is not sufficient validation. This caution is reinforced by the process-evaluation and measurement research reviewed above. [web:3][web:99]

## 5.6 2024 oversight experiments: promising, but task-dependent

Khan and colleagues’ *Debating with More Persuasive LLMs Leads to More Truthful Answers* reports 76% accuracy for non-expert model judges and 88% for humans, against naive baselines of 48% and 60%, in an information-asymmetry setting. The result supports debate-assisted oversight in that particular setup, not the claim that persuasive models are universally truthful. [web:98]

Kenton and colleagues’ *On scalable oversight with weak LLMs judging strong LLMs*, published at NeurIPS 2024, broadens the tasks. Debate beats consultancy when consultants are randomly assigned correct or incorrect positions. Against direct QA, the result depends on the task: debate helps in extractive QA with information asymmetry, while results without information asymmetry are mixed. [web:65][web:68]

This explains why “debate works” and “debate is not better than direct answering” can both be true: the information available to the judge and the choice of baseline change the problem.

## 5.7 2025: voting challenges the debate narrative

Choi, Zhu, and Li’s *Debate or Vote: Which Yields Better Decisions in Multi-Agent Large Language Models?* separates majority voting from inter-agent exchange. Across seven NLP benchmarks, majority voting accounts for most observed gains. Under its formal assumptions, debate belief trajectories form a martingale: discussion alone does not increase expected correctness. [web:37]

This is not an impossibility theorem for every possible debate protocol. Verification, new evidence, asymmetric expertise, calibrated signals, or richer internal computation can violate the assumptions. Later work investigates precisely such departures. The December measurement paper also shows that a particular apparent empirical decline can disappear after answer-reading corrections, so the theory and any one experimental pipeline must be evaluated separately. [web:22][web:81][web:99]

# 6. Comparative design space

## 6.1 Council architectures

| Architecture | Best reason to test it | Dominant risk | Essential comparator |
|---|---|---|---|
| Independent panel + vote | Cheap ensemble baseline for objectively scored tasks. | Shared errors and weak answer normalization. | Same total budget spent on one optimized agent. |
| Independent panel + synthesis | Open-ended tasks where contributions are complementary. | Chairman invents agreement or drops a correct minority. | Blind synthesis of independent answers, without discussion. |
| Anonymous peer ranking | Compare candidate quality while reducing explicit identity cues. | Position, style, familiarity, and residual identity clues. | Randomized ordering and independent held-out assessment. |
| Cooperative debate | Correct specific disagreements. | Correlation and harmful revision. | Matched private revision and equal-call voting. |
| Adversarial debate | Probe a contested proposition under a competent judge. | Persuasiveness substitutes for evidence. | Consultancy and direct judging. |
| Socratic challenge | Clarify assumptions and definitions. | Endless questioning without new information. | One private structured-review pass. |
| Conflict-routed verification | Spend checking effort on localized uncertainty. | Incorrect graph or unreliable verifier. | Random or disagreement-only routing at equal budget. |
| Layered synthesis / MoA | Combine complementary candidate outputs. | Repeated synthesis amplifies an early error. | Best-of-N and single-layer aggregation. |
| Persistent research society | Maintain open questions, identities, and longitudinal investigations. | Memory contamination and social hierarchy. | Stateless panel with the same evidence and budget. |

This table is a proposed decision framework informed by the survey and recent controlled studies, not a published ranking of architectures. [web:97][web:80][web:99][web:65]

## 6.2 Agent diversity: measure complementarity, not headcount

Four diversity sources deserve separate experiments:

1. Different model weights or families.
2. Different evidence access or retrieved source sets.
3. Different solution methods, including symbolic solvers or executable checks.
4. Different languages, task decompositions, or initial candidates. [web:52][web:93][web:22][web:87]

Personas are another possible source of variation, but different role names do not establish different knowledge or error patterns. “Historian,” “skeptic,” and “scientist” prompts on one checkpoint should be evaluated as prompt variants, not assumed to be three independent experts.

For local deployment, candidate selection should consider:

- Standalone competence.
- Pairwise overlap in errors.
- Chance that at least one candidate is correct.
- Ability to select the correct minority.
- Cost of serving the candidate, including context and model switching.

These are proposed engineering criteria. ReConcile and MELD support the general importance of complementary candidates, but do not identify the best model combination for a particular local host. [web:52][web:87]

## 6.3 Scheduling and topology

Synchronous rounds preserve independent contributions within each round; sequential discussion lets later agents react immediately but introduces ordering effects. A study of three model families assigning blame in 1,000 everyday dilemmas finds substantial model and format differences, including markedly different revision rates and order sensitivity. [web:1]

Suggested experimental topologies:

- Star: all candidates report to a coordinator.
- Paired challenge: each candidate receives one specific critique.
- Sparse rotating review: a limited number of peer edges per round.
- Claim routing: send a disputed component to a relevant verifier.
- Full mesh: retain as a benchmark, not an assumed optimum.

The taxonomy supports treating topology as an explicit variable; it does not yet establish a universally best sparse graph. [web:97]

## 6.4 Aggregation and decision rules

Keep these distinct:

- Plurality or majority vote chooses among normalized answers.
- Borda-style aggregation combines rankings.
- Confidence weighting uses estimated reliability.
- A judge selects or scores candidates.
- A synthesizer composes a new answer.
- A deterministic gate applies rules to validated findings.

The amiable-dev documentation describes Borda ranking, chairman synthesis, and mechanically derived verification verdicts. Those are implementation features, not independent evidence that its confidence estimates or judgments generalize to a new domain. [web:41]

For research, a synthesizer should return supported conclusions, unresolved disputes, conditional alternatives, and missing evidence. “One final answer” need not mean “one unconditional conclusion.”

# 7. Why debate fails

## 7.1 Correlated errors erase the voting advantage

Independent attempts offer several chances to reach a correct answer. After exposure to peers, answers can become similar even when the shared answer is wrong. The December decomposition study directly separates individual correction from loss of ensemble benefit through dependence. [web:99]

Operational response: preserve initial answers as immutable artifacts and compare the final output to both initial voting and private revision.

## 7.2 Harmful revisions cancel useful corrections

A final accuracy score hides two flows: wrong-to-correct changes and correct-to-wrong changes. Verification-aware debate and conflict-localization research explicitly measure these transitions. [web:81][web:80]

Operational response: attach a reason and evidence link to each material revision. Track destructive revision separately rather than celebrating the number of changes.

## 7.3 Confidence is persuasive without being reliable

Confidence-weighted discussion needs confidence that is informative about correctness. The confidence-and-diversity paper explicitly acknowledges raw verbal miscalibration and studies calibration-oriented training. GCL-MAD separately warns that its edge scores are ordinal, not calibrated probabilities. [web:22][web:80]

Operational response: distinguish raw certainty, empirically calibrated probability, and an ordinal priority score in the API schema.

## 7.4 Judges become a bottleneck

A weak judge can fail to recognize a correct minority; an information-limited judge may nevertheless benefit from competing experts. The scalable-oversight literature shows that these conditions must be specified. [web:65][web:98]

Operational response: evaluate adjudication separately with correct and plausible incorrect candidates, randomized order, and held-out judgments. Do not infer judge quality from writer quality.

## 7.5 Measurement can create apparent scientific findings

Parser behavior, tie rules, templates, seeds, and answer-format changes can reverse the measured sign of debate effects. The December rerun paper provides concrete examples. [web:99]

Operational response: retain raw outputs, validate extraction on a stratified human-audited sample, and report sensitivity to parsing and tie policy.

## 7.6 Normative debate inherits priors and institutional framing

Political stance change can track model and side more than argument features; moral deliberation changes with model composition and interaction format; institutional simulations show strong effects of procedural context. [web:34][web:1][web:12]

Operational response: separate factual claims, forecasts, values, and policy choices. Preserve legitimate pluralism rather than requiring agreement on every value judgment.

## 7.7 Security and authority must remain outside model voting

The architecture proposed here treats retrieved documents and agent messages as untrusted data. A council majority should not authorize shell commands, purchases, credential access, publication, or permission changes. This is a defensive design recommendation, not an empirical claim that the reviewed debate papers establish a complete security model.

Use deterministic tool permissions, sandboxing, explicit approval gates, and provenance boundaries. Councils may recommend actions; host policy decides whether they can happen.

# 8. Software and implementation landscape

## 8.1 Karpathy’s LLM Council: a reference implementation, not a production guarantee

The repository implements three stages: independent answers, anonymous peer ranking, and chairman synthesis. It uses a FastAPI backend, a React/Vite frontend, OpenRouter for inference, and JSON conversation storage. The README explicitly describes the project as an unsupported side experiment. [web:36]

Its strongest use is as a compact reference for the interaction pattern and a side-by-side inspection UI. A locally running web app is not the same as locally running inference: the documented default sends model requests through OpenRouter. [web:36]

Do not treat repository popularity, attractive UI, or anonymous ranking as evidence of improved factual accuracy. This report did not run or audit its code.

## 8.2 amiable-dev / llm-council: an integration-oriented candidate

The project documentation advertises a Python library, MCP server, stateless HTTP API, CLI, streaming, per-stage cost accounting, local Ollama support, and structured pass/fail/unclear verification. It describes anonymous peer ranking and chairman synthesis. [web:41]

For an existing local orchestration stack, these interfaces make it a candidate deliberation component rather than a replacement for durable workflow execution, evidence storage, or authority management. That is an integration recommendation, not a fresh production-readiness certification.

Claims requiring independent checks before adoption:

- Whether every selected route can be forced to remain local.
- Whether advertised calibration holds on your actual tasks.
- Failure semantics when a model times out or returns malformed output.
- What is persisted, redacted, and replayable.
- Whether dissent survives the final schema and UI.
- Which exact version and license are being adopted.

The docs’ statement that anonymization is “the fix” for bias is stronger than the evidence supports: anonymization removes explicit author labels, not every possible source of bias. The reviewed research still motivates randomized order, calibrated signals, and independent verification. [web:41][web:22][web:99]

## 8.3 Research implementations

| Project | Verified purpose | Best use | Limitation |
|---|---|---|---|
| composable-models/llm_multiagent_debate | Preliminary implementation of Du et al.; includes arithmetic, GSM, biographies, and MMLU folders. [web:48] | Reproduce an influential debate protocol. | Not a complete persistent research platform. |
| togethercomputer/MoA | Layered mixture-of-agents generation. [web:59] | Compare multi-output synthesis with debate. | Its published preference benchmark does not establish factual verification. |
| Karpathy LLM Council | Independent answers, peer rankings, synthesis. [web:36] | Reference UI and council flow. | Unsupported project; cloud inference in documented setup. |
| llm-council-core | Library/API/MCP/CLI council surfaces. [web:41] | Integration experiment in an existing stack. | Documentation claims need local testing and code review. |

This is a deliberately bounded shortlist, not an exhaustive software directory. No repository was installed, benchmarked, or security-audited during this research.

# 9. Recommended architecture for a local-first research council

The following is a proposed design for an Agora-like research system. It is not a claim about the current implementation state of any existing project.

## 9.1 Separate four planes

1. Execution plane: durable jobs, retries, model calls, tools, cancellation, and budgets.
2. Evidence plane: immutable sources, quotations, source locations, claim versions, and verification results.
3. Deliberation plane: independent submissions, challenges, revisions, rankings, and synthesis.
4. Governance plane: permissions, approvals, publication rules, and human decisions.

This separation prevents the social dynamics of the deliberation plane from silently rewriting evidence or acquiring execution authority. It is an engineering response to harmful revision, measurement fragility, and consensus-without-correctness findings. [web:81][web:99]

## 9.2 A bounded protocol

```text
QUESTION
  -> classify task and expected verification method
  -> choose single-agent, panel, or council route
  -> collect independent submissions
  -> normalize candidate answers and claims
  -> preserve the initial vote and evidence state
  -> identify consequential disagreements
  -> route selected claims to verification
  -> allow bounded, evidence-linked revision
  -> synthesize supported conclusions and explicit dissent
  -> audit source support, cost, and unresolved issues
  -> publish or request human decision under host policy
```

Suggested default configuration for the first experiment, not a research-proven optimum:

- Three initial candidates.
- One challenge pass.
- One revision pass only when evidence warrants it.
- A separate final audit.
- No forced consensus.
- An explicit token and wall-clock ceiling.
- A fallback to the best verified artifact if later stages fail.

Keep the initial panel and no-discussion synthesis as first-class modes so that the value of debate can be measured directly. [web:99]

## 9.3 Role design

| Role | Required output | What it should not do |
|---|---|---|
| Investigator | Candidate answer, source-backed claims, assumptions. | Read peer answers before submitting independently. |
| Challenger | Specific disputed claim, objection, proposed discriminating test. | Generate opposition merely to fill a role. |
| Evidence auditor | Source-entailment and provenance checks. | Count repeated citations as independent corroboration. |
| Verifier | Test result, checked claim, limitations. | Declare truth merely because another model agrees. |
| Synthesizer | Supported findings, conditional conclusions, dissent. | Suppress a well-supported minority for narrative smoothness. |
| Human or host policy | Authority decision and scope. | Delegate permissions to a conversational vote. |

Physical model separation is optional; logical role separation should still be enforced. Whether a distinct auditor checkpoint improves outcomes is a benchmark question, not an architectural assumption.

## 9.4 Minimal public claim record

```json
{
  "claim_id": "claim-017",
  "claim_text": "A precisely stated proposition",
  "claim_kind": "empirical",
  "status": "disputed",
  "support": [
    {
      "source_id": "source-004",
      "locator": "section 3, paragraph 2",
      "quotation": "Exact supporting text"
    }
  ],
  "assumptions": ["A stated condition"],
  "counterevidence": [],
  "verification": {
    "method": "source_entailment_check",
    "result": "inconclusive",
    "limitations": ["Only one primary source located"]
  },
  "revision_of": null,
  "uncertainty_label": "unresolved"
}
```

This is an external research artifact: concise claims, evidence, assumptions, and audit results. It should not require recording hidden model reasoning. An answer can be inspectable through evidence and observable actions without exposing private internal deliberation.

## 9.5 Research-domain adaptations

For history, archaeology, and historical linguistics, proposed validation rules include:

- Distinguish a source’s publication date from the date of the evidence it discusses.
- Separate excavation reports, primary texts, later syntheses, and speculative interpretation.
- Record source-language quotations and translation responsibility.
- Require chronological and geographical compatibility checks.
- Keep linguistic resemblance distinct from a demonstrated historical relationship.
- Prevent repeated dependence on one underlying source from counting as multiple attestations.
- Preserve competing hypotheses when the evidence underdetermines the answer.

These are proposed task requirements, not benchmark results from the reviewed model-debate papers. Their purpose is to make the council answerable to domain evidence rather than to conversational confidence.

# 10. A rigorous benchmark program

## 10.1 Baselines that must be present

For each candidate backbone and task set, compare:

| ID | Configuration | Question it isolates |
|---|---|---|
| B0 | Strong single answer | What does the model do unaided? |
| B1 | Optimized single agent with the full budget | Is a council better than good individual execution? |
| B2 | Independent samples + vote | Is the gain merely ensembling? |
| B3 | Independent samples + blind synthesis | Is synthesis enough without interaction? |
| B4 | Matched private revision | Does seeing peers improve on thinking again privately? |
| B5 | Anonymous peer review + synthesis | Does comparative review add value? |
| B6 | One-round debate | Does actual communication help? |
| B7 | Selective verified debate | Does targeted verification justify orchestration? |
| B8 | Longer or full-mesh debate | Is additional communication beneficial or destructive? |

This ladder synthesizes the strongest control requirements from the voting, measurement, verification-aware, and single-agent comparison studies. [web:37][web:99][web:81][web:21]

## 10.2 Match resources in more than one way

Report separate comparisons for:

- Equal model-call count.
- Equal total input and output token budget.
- Equal wall-clock deadline.
- Equal monetary cost when APIs are involved.
- Equal access to tools, sources, tests, and context.

No single budget definition answers every deployment question. A debate protocol with the same number of calls can still read much more text; a single large model may have different local serving constraints from several smaller ones. These are measurement requirements proposed for the benchmark, not assumptions that all reviewed papers satisfy.

For local inference, additionally record hardware, model-file identifier, quantization, serving configuration, context length, concurrency, prompt-processing time, generation time, and model-load or switching overhead. Treat them as experimental variables, not background trivia.

## 10.3 Task tracks

1. Objective reasoning: answers with validated scoring.
2. Code correctness: isolated tests, reproducible environments, and held-out checks.
3. Citation-grounded research: claim support, quotation fidelity, and source coverage.
4. Long-document synthesis: evidence distributed across documents.
5. Historical or linguistic research: adjudication by explicit domain criteria.
6. Open-ended design: blinded evaluation with a documented rubric.
7. Normative deliberation: responsiveness, representation, value transparency, and preserved disagreement.

The distinction matters because objective accuracy, preference scores, cultural metrics, and human-rated process quality are not interchangeable. The reviewed work uses all of these. [web:53][web:88][web:3][web:97]

## 10.4 Primary metrics

- Final task correctness or rubric score.
- Incremental gain over B1, B2, B3, and B4.
- Fraction of initial errors corrected.
- Fraction of initial correct answers damaged.
- Correct-minority rescue rate.
- Unsupported-claim rate.
- Citation entailment and quotation fidelity.
- Evidence-source diversity after deduplication.
- Calibration error where probability forecasts are meaningful.
- Input/output tokens, latency, failures, and retry cost.
- Human review effort.

For open-ended debates add engagement, responsiveness, influence asymmetry, balance, and stability, following the process-diagnostic direction rather than using consensus alone. [web:3]

A useful public accounting identity is:

    net corrected items = wrong-to-correct transitions - correct-to-wrong transitions

Apply it to a fixed set of items and a specified baseline. It is descriptive bookkeeping, not a theory that removes differences in task difficulty or uncertainty.

## 10.5 Essential ablations

- One checkpoint versus heterogeneous checkpoints.
- Personas versus no personas.
- Shared evidence versus independently retrieved evidence.
- English-only versus multilingual candidates.
- Full answers versus structured claim packets.
- Full mesh versus sparse or claim-routed review.
- Raw versus empirically calibrated confidence.
- Anonymous versus labeled review.
- Randomized versus fixed presentation order.
- Private revision versus peer-visible revision.
- Forced consensus versus preserved dissent.
- Stateless versus persistent agent memory.

Ablations must keep all other material factors fixed where practical. The 141-study survey emphasizes how interacting configuration choices otherwise make attribution unreliable. [web:97]

## 10.6 Statistical and audit practice

Proposed practice:

1. Freeze prompts, datasets, extraction rules, and stopping policies before the final test.
2. Use held-out tasks; do not tune a council on its evaluation set.
3. Repeat stochastic conditions across seeds.
4. Use paired item-level comparisons and uncertainty intervals.
5. Correct for multiple comparisons when exploring many configurations.
6. Manually audit extraction disagreements and a random output sample.
7. Report missing runs and fallback behavior rather than silently dropping them.
8. Version model templates and record truncation and malformed output.
9. Publish both raw artifacts and normalized scores when privacy permits.
10. Separate exploratory from confirmatory results.

The measurement-error study makes steps concerning extraction, templates, seeds, and aggregation especially consequential. [web:99]

## 10.7 Adoption rule

A proposed deployment gate:

> Enable debate for a task class only when it improves a predeclared quality metric over optimized single-agent execution and simpler panel baselines at an acceptable local resource cost, without an unacceptable increase in destructive revisions or unsupported claims.

If no significant or operationally meaningful gain appears, retain the independent panel for transparency or use the single-agent route. A useful system does not need to maximize the amount of agent conversation.

# 11. Costs, scaling, and operational limits

## 11.1 Calls and context are different cost drivers

For N initial agents, one independent-answer stage plus one review call per agent plus one chairman call uses approximately 2N + 1 generation calls. This is a count for that specific three-stage design, excluding retries, title generation, tools, and extra verification. Karpathy’s documented architecture supplies the stage pattern. [web:36]

Even with a modest call count, each reviewer may consume nearly every candidate answer. If N answers each have length L, a full cross-review stage can expose reviewers to an aggregate input volume on the order of N squared times L, before considering repeated history. This is an architectural estimate, not a measured token bill for a specific implementation.

Design implication: optimize information routing and payload size, not merely the number of agents. GCL-MAD and selective message-retention work pursue this direction through different mechanisms. [web:80][web:96]

## 11.2 Parallelism is not free speed

Independent proposals can run concurrently in principle, but a local host has finite memory and serving capacity. The benchmark should measure actual throughput and latency under its chosen concurrency rather than assume that three simultaneous clients provide threefold speedup. This report makes no hardware-specific performance forecast.

For a local-only system, retain cloud-free functionality as an explicit acceptance test. Do not infer it from a project’s “local app” description; the original council app is locally hosted while using remote inference. [web:36]

## 11.3 Stopping rules should target information value

Proposed stopping conditions include:

- A decisive verification result resolves the consequential dispute.
- No new checkable claim or evidence appears.
- Further revisions merely restate existing positions.
- Additional expected benefit falls below the remaining compute cost.
- A budget or deadline is reached.

Stop with a qualified answer or an unresolved issue when appropriate. Neither complete unanimity nor a fixed number of rounds should be treated as inherently desirable. This follows the evidence that consensus and additional rounds can diverge from accuracy. [web:81][web:25]

# 12. What remains unresolved

## 12.1 Evidence gaps

- Persistent agent societies: the reviewed survey identifies persistent memory as underexplored relative to short-term discussion. Long-running social systems need separate longitudinal evaluation. [web:97]
- Open-ended research: GCL-MAD explicitly limits its validated scope to short, objectively verifiable answers. Source-grounded historical synthesis is a substantial extension. [web:80]
- Local quantization: the reviewed evidence does not establish how a specific quantization or inference backend changes susceptibility, calibration, or the value of debate.
- Best model pairings: no reviewed result identifies the best local council for the user’s actual hardware and tasks.
- Cultural neutrality: different evaluators can disagree substantially on cultural-bias metrics. [web:88]
- Scaling laws: the reviewed evidence does not establish a universal relationship between agent count, rounds, compute, and research quality.
- Software reliability: documentation review is not installation testing, security review, or evidence of maintained production behavior.

## 12.2 Apparently conflicting findings can often be reconciled

| Apparent conflict | Why it may not be a contradiction |
|---|---|
| Early debate papers show gains; newer studies find little benefit. | Baselines, model capabilities, budgets, and extraction differ. [web:42][web:99] |
| Reasoning-model debate helps in one study but private revision is as good in another. | Initial-vote improvement is not the same contrast as matched private revision. [web:81][web:99] |
| A single agent beats teams, yet small-model debate can help. | Backbone capability and fresh-context benefits vary. [web:21] |
| Confidence weighting helps, but confident models are unreliable. | Calibrated informative confidence differs from raw certainty. [web:22] |
| Multilingual debate improves reasoning, but language can shift cultural bias. | Task-solving complementarity differs from cultural neutrality. [web:87][web:88] |
| Political debate is prior-driven, while factual debate can correct errors. | Normative stance change and verifiable task correction are different outcomes. [web:34][web:81] |

## 12.3 Research priorities with the highest practical value

Proposed priorities for a local-first builder:

1. Establish the optimized single-agent and independent-panel baselines before adding social complexity.
2. Benchmark verification ability and harmful peer susceptibility for every candidate model.
3. Test one bounded challenge pass against private revision.
4. Route verification to claims, not whole transcripts.
5. Preserve source provenance and dissent in the final data model.
6. Evaluate multilingual and heterogeneous candidates for real error complementarity.
7. Keep long-term agent memory experimental until it outperforms a stateless evidence-controlled baseline.
8. Measure human usefulness and review effort, not just automatic judge scores.

# 13. Conclusion

The research trajectory is moving away from “more agents talking must be smarter” toward a more demanding proposition: independent hypotheses can be useful, but interaction earns its cost only when it produces reliable correction that outweighs dependence, persuasion, and destructive revision. The December 2026 literature sharpens this into a practical focus on selective verification, valid controls, and measurement quality. [web:80][web:81][web:99]

For a local research system, the most defensible design is a bounded, observable, evidence-governed council with a strong single-agent escape route. Make independent work, verification, and preserved dissent first-class capabilities. Treat consensus as an event to inspect—not a substitute for truth.

# Source audit ledger

This ledger resolves the inline source IDs used in the report. URLs identify original research or documentation pages; paper-level findings remain subject to the limitations stated in the text. “Full-text passages” means targeted extraction rather than a claim of complete line-by-line review.

| Source ID | Work or artifact | Evidence used | Original location |
|---|---|---|---|
| [web:1] | Deliberative Dynamics and Value Alignment in LLM Debates | Search-retrieved research description; model/format and order-effect findings. | https://arxiv.org/html/2510.10002v2 |
| [web:2] | Motger et al., Multi-Agent Debate Strategies: Survey, Taxonomy, and Challenges | Paper metadata and abstract; 141-study corpus and taxonomy. | https://arxiv.org/abs/2607.26212 |
| [web:3] | Pitre et al., A Diagnostic Study of Multi-Agent LLMs for Real-World Debates | Official ICML 2026 poster description. | https://icml.cc/virtual/2026/poster/66089 |
| [web:12] | Sheldon et al., Deliberation in Silico | OpenReview abstract, publication metadata, and 140-simulation description. | https://openreview.net/forum?id=RJ3o9pNMv4 |
| [web:21] | Ruiz Luyten et al., What Do Additional Agents Buy? | Fetched primary abstract and submission metadata. | https://arxiv.org/abs/2612.28759 |
| [web:22] | Zhu et al., Demystifying Multi-Agent Debate | Fetched full-text passages on methods, training, experiments, and limitations. | https://arxiv.org/html/2601.19921v2 |
| [web:24] | Efficient Multi-Agent Reasoning via Confidence-Guided Adaptive Debate | Search-indexed primary PDF passages; LASE design and reported efficiency. | https://arxiv.org/pdf/2610.16343.pdf |
| [web:25] | L-MAD: A Systematic Evaluation of Multi-Agent Debate Structures in Legal Reasoning | Search-indexed primary PDF passages; rounds versus agent-count observations. | https://arxiv.org/pdf/2607.09099.pdf |
| [web:31] | Zhang et al., Consensus Without Verification | Fetched abstract, author list, first-submission date, and AAAI 2027 acceptance statement. | https://arxiv.org/abs/2612.20577 |
| [web:32] | Wan et al., GCL-MAD | Fetched abstract and submission metadata. | https://arxiv.org/abs/2612.41017 |
| [web:33] | Huang et al., Socratic Elenchus-Inspired Multi-Agent Debate | Fetched abstract, author list, and accepted-manuscript/journal metadata. | https://arxiv.org/abs/2612.33133 |
| [web:34] | Sakhawat et al., ArguSway | Fetched abstract and submission metadata; experimental counts and stance findings. | https://arxiv.org/abs/2612.24974 |
| [web:35] | Lian, Does Multi-Agent Debate Beat Sampling? | Fetched abstract and submission metadata. | https://arxiv.org/abs/2612.04570 |
| [web:36] | Karpathy, LLM Council repository | Fetched first-party README, architecture, setup, stack, and support disclaimer. | https://github.com/karpathy/llm-council |
| [web:37] | Choi et al., Debate or Vote | Primary abstract and version metadata from search. | https://arxiv.org/abs/2508.17536 |
| [web:38] | Du et al., Improving Factuality and Reasoning in Language Models through Multiagent Debate | Primary abstract and first-submission metadata from search. | https://arxiv.org/abs/2305.14325 |
| [web:41] | amiable-dev llm-council documentation | Fetched first-party documentation; interfaces, council stages, calibration and verification claims. | https://llm-council.dev/ |
| [web:42] | Du et al., project page | ICML 2024 designation and principal three-agent/two-round configuration. | https://composable-models.github.io/llm_debate/ |
| [web:43] | Zhu et al., Findings of ACL 2026 paper | Official proceedings PDF passages and author metadata. | https://aclanthology.org/2026.findings-acl.1694.pdf |
| [web:48] | composable-models/llm_multiagent_debate | First-party implementation description and task folders. | https://github.com/composable-models/llm_multiagent_debate |
| [web:50] | Wang et al., Mixture-of-Agents | Original arXiv abstract and 65.1% version-specific score. | https://arxiv.org/abs/2406.04692 |
| [web:51] | Irving et al., AI safety via debate | Original research abstract and theoretical/proof-of-concept scope. | https://arxiv.org/abs/1805.00899 |
| [web:52] | Chen et al., ReConcile | Official ACL Anthology abstract, authors, venue, and reported comparisons. | https://aclanthology.org/2024.acl-long.381/ |
| [web:53] | Wang et al., Mixture-of-Agents, ICLR 2025 version | Official conference PDF passages and revised score. | https://proceedings.iclr.cc/paper_files/paper/2025/file/5434be94e82c54327bb9dcaf7fca52b6-Paper-Conference.pdf |
| [web:59] | togethercomputer/MoA | First-party implementation description. | https://github.com/togethercomputer/moa |
| [web:60] | OpenAI, AI safety via debate | First-party 2018 research announcement. | https://openai.com/index/debate/ |
| [web:65] | Kenton et al., On scalable oversight with weak LLMs judging strong LLMs | Primary abstract; task-conditional comparison with consultancy and direct QA. | https://arxiv.org/abs/2407.04622 |
| [web:68] | Kenton et al., NeurIPS 2024 conference version | Official proceedings PDF passages. | https://proceedings.neurips.cc/paper_files/paper/2024/file/899511e37a8e01e1bd6f6f1d377cc250-Paper-Conference.pdf |
| [web:80] | GCL-MAD full text | Fetched experimental, routing, cost, and limitations passages. | https://arxiv.org/html/2612.41017v1 |
| [web:81] | Consensus Without Verification full text | Fetched tables, controlled tests, selective-debate results, and guidelines. | https://arxiv.org/html/2612.20577v1 |
| [web:82] | Zou et al., When Debaters Are Self-Interested | Fetched abstract, incentive-setting results, and acceptance metadata. | https://arxiv.org/abs/2612.18151 |
| [web:87] | Kang et al., MELD | Fetched official COLM 2026 PDF passages, results, mechanisms, and limitations. | https://proceedings.colm.cc/paper_files/paper/2026/file/1ba5f64159d67775a251cf9ce386a2b9-Paper-Conference.pdf |
| [web:88] | Tan et al., Mitigating Cultural Bias in LLMs via Multi-Agent Cultural Debate | Official ACL proceedings PDF passages; bilingual/cultural evaluation. | https://aclanthology.org/2026.findings-acl.418.pdf |
| [web:89] | ChatEval paper description | Secondary discovery record; limited use for evaluator purpose. | https://openresearch.sh/abs/2308.07201?paper=ChatEval:+Towards+Better+LLM-based+Evaluators+through+Multi-Agent+Debate |
| [web:92] | ChatEval paper record | Secondary paper record and original arXiv identifier 2308.07201. | https://www.alphaxiv.org/zh-TW/abs/2308.07201 |
| [web:93] | Yang et al., MAD-Logic | Fetched official OpenReview abstract and ICLR 2026 metadata. | https://openreview.net/forum?id=rdE9qxGfIv |
| [web:96] | Efficient Multi-Agent Debate via Diversity-Aware Message Retention | Primary full-text search passages; selective-message mechanism. | https://arxiv.org/html/2603.20640v1 |
| [web:97] | Motger et al., survey full text | Fetched scope, taxonomy, reproducibility, topology, and evaluation passages. | https://arxiv.org/html/2607.26212v1 |
| [web:98] | Khan et al., Debating with More Persuasive LLMs Leads to More Truthful Answers | Fetched primary abstract and accuracy comparisons. | https://arxiv.org/abs/2402.06782 |
| [web:99] | Lian, Does Multi-Agent Debate Beat Sampling?, full text | Fetched decomposition, rerun details, scoring validation, and limitations. | https://arxiv.org/html/2612.04570v1 |

## Exclusions and evidence handling

Recent commercial divergence studies, council marketing pages, and developer anecdotes appeared in discovery searches. They were not used as substitutes for controlled research. Repository feature descriptions are attributed to documentation, not presented as independently verified performance. Publication status is reported only where retrieved metadata supported it. Newly posted December papers deserve replication before their strongest claims determine production architecture.
