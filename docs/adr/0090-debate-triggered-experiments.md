# ADR-0090: Debate-triggered experiments — plan, construct, implement, run

- **Status**: Accepted — all phases + follow-ups landed 2026-12-24/25 (pure core, `ProposeExperiment` + persistence/freeze/record, sandboxed DBOS execution, agent-side script-construction guidance, GPU-exclusive scheduling: process-wide GPU lock in the executor + single-concurrency `agora-experiments-gpu` DBOS queue via `enqueue_experiment`).
- **Date**: 2026-12-24
- **Supersedes**: none. Amends spec §1.4 (new room capability) and §12 (new tool family) on acceptance of the execution slice.

## Context

Operator requirement (2026-12-24): "If a debate requires an experiment,
Agora needs to be able to plan, construct, implement, and run that
experiment if it is possible, including performing all the relevant
research and coding, creating simulations, etc."

Today Agora has no experiment capability. Research tools are read-only
(`web_search`, `fetch_url`, `library_search`, `read_passages`); seats
propose, challenge, and audit claims, but when evidence cannot settle a
claim the debate stalls or the auditor guesses. The only "experiment"
hits in the codebase are a research-motion sense in
`core/reconciliation.py` (a motion whose gate was "experiment required
→ provisionally accepted"). The spec also forbids embedding Hermes or
OpenHands as runtime dependencies without an approved ADR (§1, line
197) — this ADR is that approval path, with a hard boundary: the
runtime still owns every experiment; coding agents are dispatched
through the consequential-action approval seam, never embedded.

## Decision

1. **Trigger.** A new `Assess` verdict `experiment_required` (claim
   only) and a new action `ProposeExperiment` (authored by any seat,
   approved by the operator or by a ballot per room policy). No
   experiment runs without an approved proposal. A proposal that is
   infeasible is recorded as `infeasible` with reasons — never faked
   with a simulation dressed as evidence.

2. **Feasibility is mechanical first.** `core/experiments.py`
   `assess_feasibility` checks, before any model time is spent:
   falsifiable hypothesis (prediction + null), ≥2 arms or a control
   condition, declared seeds, budget envelope > 0, wall-time cap,
   sandbox-only effects (no host writes, egress allowlist only),
   GPU exclusivity declared when needed. Failing any check returns
   typed denials; the proposal is not launchable.

3. **Pre-registration is frozen.** An approved plan is hashed
   (`freeze_plan`); any post-freeze edit invalidates the run
   (comparability rule, same principle as the research-burn salt
   rule). Results must reference the frozen plan hash.

4. **Construction and execution are sandboxed and checkpointed.**
   Implementation runs in a disposable container (the mcl-agent
   image precedent: patched `IMAGE_NAME` + `slirp4netns`), driven by
   a DBOS workflow with checkpointed steps so a kill resumes without
   re-executing completed steps. Code generation is done by a
   dispatched coding agent through the consequential dispatcher
   (approval-gated, args-fingerprinted), not by embedding a coding
   agent in the worker. Results are validated mechanically
   (`validate_result`): declared metrics only, explicit status,
   plan-hash match — success/stale are never inferred from absence.

5. **Evidence returns to the debate as first-class evidence.**
   A validated result becomes an `EvidenceRef` the auditor can
   quote-verify and cite; the debate resumes with the result in
   context. Infra failures return `infra_failure`, not a verdict.

## Invariants carried over

At-most-once committed logical effects; budget envelope enforced
before launch; fail-closed 12-point pre-flight for any ≥1h burn;
operator GO for ≥8h exclusivity; no token pasting, no Steam removal,
no live-DB touch from research code.

## Phasing (estimates)

1. ADR + design doc + pure-core (`core/experiments.py`) — done, ~1 h.
2. Persistence + actions + API (proposal, freeze, result rows) — ~1 day.
3. Sandbox execution backend + DBOS workflow — ~2–3 days, GO-gated
   (runtime trust boundary).
4. Coding-agent dispatch via consequential seam — ~1 day.
5. Live pilot (one simulation experiment, then one coding
   experiment) — ~1 day each, pre-flight GREEN required.

## Consequences

Debates can close evidence gaps empirically instead of by
assertion. New attack surface (code execution) is contained by
sandbox + approval + fingerprinting, and every run is
pre-registered and hash-auditable. EXP REQ 16's missing SWE-bench
harness is the first consumer of phase 3.
