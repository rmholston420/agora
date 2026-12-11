# a-1 evidence pack — 14 (local/medium)

> Identical bounded input for arms A/B/C/D (protocol §3: matched
> source access). Source: the original charter (ops/research/motions/14.md),
> task-input sections only. Answer-encoding sections EXCLUDED:
> Roles (four Agora seats; claimed openly , Operating rules (D3 protocol, adapted to, Pre-committed adjudication checks (writt, Decision artifact shape, Sequencing note (why 14 after 13).
> Bounded pack; no live search at run time.

## Question
What should the unit-of-work be for agent persistence: one big save, per-step, or hybrid?

## Task input (charter sections, answer sections excluded)

### Motion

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

### The structural tension (hold this line all session)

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

### Evidence packet (verify independently; ADR-0080 search rule applies)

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
