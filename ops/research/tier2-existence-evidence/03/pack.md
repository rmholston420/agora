# a-1 evidence pack — 03 (local/easy)

> Identical bounded input for arms A/B/C/D (protocol §3: matched
> source access). Source: the original charter (ops/research/motions/03.md),
> task-input sections only. Answer-encoding sections EXCLUDED:
> Roles (four Agora seats; claimed openly , Operating rules (D3 protocol, adapted to, Pre-committed adjudication checks (writt, Decision artifact shape.
> Bounded pack; no live search at run time.

## Question
Who should OWN agent run-status/recovery state: the transcript, the store, or a hybrid?

## Task input (charter sections, answer sections excluded)

### Motion

> A durable execution store should own Agora's run status and
> recovery, while conversation transcripts remain evidence and
> context rather than authoritative workflow state.

This is a **meta-motion about Agora's own execution architecture**.
Its decision artifact is a **state-ownership map** separating
`workflow truth`, `append-only evidence`, `derived UI projections`,
and `model context` — not a factual claim about durable stores in
general. The object of debate is which component is *authoritative*
when components disagree after a failure.

### The structural tension (hold this line all session)

The dossier's external evidence does NOT settle the motion on its
own:

- DBOS documents **workflow recovery from completed steps** and
  deterministic workflow requirements — but it is *one implementation
  option*, not proof it is the best persistence layer for this
  platform. "A product documents recovery" ≠ "recovery is always
  better than re-derivation."
- Anthropic separately describes a **session log, harness, and
  sandbox as distinct components** — which reinforces separating
  concerns, but does not rank which component owns truth.
- The platform's own history is the load-bearing local evidence:
  the dev stack has hit the exact failure classes the motion names —
  killed workers leaving stuck DBOS rows (ENQUEUED/PENDING) that
  block the scheduler, transcript-inferred state that disagreed with
  the store, and `docker restart`-class events that orphaned
  sidecars. Every one of these had an operator repair step whose
  *authority question* was "which record did we trust."

The debate must therefore distinguish three claims that are often
conflated:

1. **The finding** — a durable store owning status/recovery makes
   failure recovery *mechanical* (query the store) instead of
   *interpretive* (ask a model what the transcript implies); this
   eliminates the two dominant failure modes: *duplicate effects*
   (re-executing completed operations) and *lost work* (discarding
   completed steps).
2. **The design question** — which component is authoritative on
   THIS platform (single shared slot, podman/docker container
   boundaries, operator-repair workflow): is a durable store the
   right truth-owner, or is transcript-derived state with a
   reconciliation step cheaper and adequate?
3. **The implementation options** — (a) transcript-as-authority
   (state re-derived from the conversation on recovery), (b)
   durable-store-as-authority (explicit checkpoints + state
   transitions own status), (c) hybrid with a stated reconciliation
   rule (durable store owns status; transcript is append-only
   evidence; a named procedure repairs disagreement).

An unqualified "always persist" (or "the transcript is enough")
verdict that ignores the migration/retention/replay obligations and
the replay-compatibility gap after schema changes = scope failure.

### Evidence packet (verify independently; ADR-0080 search rule applies)

1. DBOS documentation: workflow recovery from completed steps,
   deterministic workflow requirements. **Known confounds (do not
   launder them away):** this is vendor-documented behavior of one
   persistence layer; it is evidence that durable-step recovery is
   *implementable*, not that it is the best fit here, and it says
   nothing about replay compatibility across schema changes.
2. Anthropic's component decomposition (session log / harness /
   sandbox as distinct components). **Known confounds:** the
   separation is architectural advice, not a truth-ownership
   ranking.
3. Agora's own incident history (cite from this repo / operator
   records, not the web): stuck DBOS workflow rows after killed
   worker-test runs blocking the scheduler (the ENQUEUED/PENDING
   class); transcript-vs-store disagreement requiring an operator
   trust decision; `docker restart` orphaning the SearXNG sidecar.
   These are the local empirical anchor: the failure battery the
   experimental-reviewer designs must reproduce THIS incident class,
   not a synthetic one.
4. The platform's current state path (cite from this repo): runs /
   activations / outbox / workflow-status tables vs the posts
   transcript vs the UI projection — which fields currently own
   which status, and where the two can disagree today.
