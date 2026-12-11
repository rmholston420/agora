# a-1 evidence pack — 18 (local/hard)

> Identical bounded input for arms A/B/C/D (protocol §3: matched
> source access). Source: the original charter (ops/research/motions/18.md),
> task-input sections only. Answer-encoding sections EXCLUDED:
> Roles (four Agora seats; claimed openly , Operating rules (D3 protocol, adapted to, Pre-committed adjudication checks (writt, Decision artifact shape, Sequencing note (why 18 after 17).
> Bounded pack; no live search at run time.

## Question
What is the correct PRIMARY default workflow classification (the default routing decision for tasks)?

## Task input (charter sections, answer sections excluded)

### Motion

> Request-scoped agent work in the local Python stack should use **structured
> task lifetimes** (child operations tied to an intentional parent lifetime,
> explicit timeouts, bounded admission) rather than **untracked background task
> spawning**, with a durable supervisor or queue reserved for the *named*
> workflows that must outlive the request — and the **disconnect-semantic
> decided explicitly** (does a client disconnect cancel the run, or only detach
> the viewer?).

This is a **design motion** about a *concrete Python concurrency decision* for
the operator's local stack — its decision artifact is a **task-lifetime
hierarchy + failure policy** (which work is request-scoped-structured, which is
durable-supervised, the timeout/bounded-admission rule, and the explicit
disconnect-semantic), NOT a "always use TaskGroup" decree and NOT a
concurrency-performance debate. The object of debate is whether *structured,
request-scoped task lifetimes with explicit timeouts and bounded admission* is
the right *primary* discipline for agent work, with untracked spawning demoted
to the residual named durable cases — or whether *untracked background spawning*
(simpler, outlives the connection, no fail-fast surprise) is the right primary,
with structure added only where a parent-child failure relationship actually
matters.

### The structural tension (hold this line all session)

The dossier's evidence cuts BOTH ways and does NOT settle the motion:

- **The pro-structured side** rests on *accountability* at the local-inference
  edge: in a stack where every task burns the operator's local model capacity
  (the :8090 slot, the 5-way CPU lanes), an **untracked spawned task is a
  leak** — a cancelled run that keeps its background children alive silently
  continues to consume inference capacity with nothing to cancel it, no timeout
  to bound it, and no collector to surface its failure. Structured lifetimes
  make concurrency *visible and reproducible in evaluation* (the operator can
  assert "no task outlives the run" and *test* it), tie child failures to the
  parent so a dead agent doesn't strand its workers, and give a named, bounded
  admission point to throttle the local GPU. This is the *capacity-leak*
  argument, and it is specific to a local, single-operator, agent-heavy stack —
  not a generic "structured concurrency is cleaner" slogan.
- **The pro-untracked side** names the real failure modes of *fail-fast
  structured* groups in an agent-heavy stack: (a) **some workflows must outlive
  the request** — a durable job (a bake-off run, a long retrieval, a debate
  driver) that is tied to an HTTP task group dies when the client disconnects,
  which is *wrong* for work that should complete regardless of the viewer.
  (b) **fail-fast coupling loses useful independent results** — in a `TaskGroup`
  where one *optional* worker raises, the group cancels the *others*, and the
  operator loses the already-completed useful investigations (e.g. 3 of 4
  retrieval arms succeeded, the 4th timed out, and the fail-fast group throws
  away all four). (c) **swallowing cancellation breaks the very components it
  protects** — the Python docs warn that catching/suppressing `CancelledError`
  to "keep going" corrupts structured-concurrency invariants, so the "just
  catch the failure" escape hatch is not free.
- The genuine gap is the **lifetime-class / disconnect-semantic problem**: the
  benefit of structured lifetimes *depends on every task being in the RIGHT
  lifetime class*, and the cost of untracked spawning *disappears* once the
  durable cases are explicitly carved out to a supervisor/queue. The motion's
  own affirmative case does not (i) name the **lifetime hierarchy** (which work
  is request-scoped-structured vs durable-supervised vs detached-viewer) or
  (ii) **decide the disconnect-semantic** (does a client disconnect *cancel the
  run* or only *detach the viewer*?) — a verdict that treats "structured" as one
  bucket and leaves the disconnect question open = scope failure.
- The decisive reconciliation is a **task-lifetime hierarchy with bounded
  admission held separate from task grouping, and an explicit per-class
  disconnect-semantic**: (1) *request-scoped-structured* — child ops tied to
  the request's parent lifetime, explicit timeout, fail-fast *only within the
  class* (a dead optional worker does NOT cancel the whole group — the
  fail-fast scope is named, not default); (2) *durable-supervised* — the named
  workflows that must outlive the request, owned by a supervisor/queue with
  their own failure policy, NOT a request task group; (3) *viewer-detached* — a
  disconnect detaches the *viewer* from a durable run but does not cancel the
  run. **Bounded admission (the GPU/queue throttle) is a separate mechanism from
  task grouping** — a task group alone imposes NO concurrency limit, so the
  admission bound is an explicit semaphore/queue, not an emergent property.

The debate must therefore distinguish three claims that are often conflated:

1. **The finding** — an untracked spawned task is a *capacity leak* in a
   local-inference stack (nothing cancels/bounds/surfaces it); a fail-fast
   task group *loses independent useful results* when one optional worker
   fails; and *swallowing cancellation* breaks structured-concurrency
   invariants. This is the mechanism.
2. **The design question** — is *structured request-scoped lifetimes + bounded
   admission + named durable carve-out + explicit disconnect-semantic* the right
   *primary* (motion as stated), or is *untracked background spawning* the right
   primary (structure = optional)?
3. **The implementation options** — (a) structured-primary with a named durable
   carve-out + explicit disconnect-semantic (motion as stated), (b)
   untracked-primary with structure optional (the alternative), (c) a hybrid
   **task-lifetime hierarchy** (request-scoped-structured / durable-supervised /
   viewer-detached) with **bounded admission held separate from task grouping**
   and a **per-class fail-fast scope** (fail-fast only within the named class,
   not by default) that makes option (a) *not* lose independent results.

An unqualified "always use a fail-fast TaskGroup" (or "just spawn in the
background") verdict that ignores the capacity-leak, the lost-independent-result,
and the undecided disconnect-semantic = scope failure.

### Evidence packet (verify independently; ADR-0080 search rule applies)

1. **Python structured-concurrency semantics** (cite from the CPython docs, not
   a blog post): `TaskGroup` collects child failures and propagates cancellation;
   **swallowing `CancelledError` breaks structured-concurrency components**.
   **Known confounds (do not launder them away):** these are *API semantics* —
   they do NOT argue that *every* task belongs to *one fail-fast group*, and
   they say nothing about durable work that must outlive a request.
2. **The capacity-leak argument** (cite from operator records, not the web): in
   a local-inference stack an untracked spawned child, once its parent is
   cancelled, continues to burn model capacity with no cancel, no timeout, no
   collector. **Known confounds:** this is single-operator evidence; it does not
   show the leak is *large enough* to outweigh the fail-fast cost, only that it
   is *real*.
3. **The durable-carve-out requirement** (cite from operator records): the
   debate driver, the bake-off runs, and long retrieval arms are workflows that
   *must* outlive the triggering request — a request-local task group cannot
   express them; they need a supervisor/queue with their own failure policy.
4. **The live repository as ground truth** (cite from this repo): the existing
   driver/supervisor pattern (the detached `debate_session.py` driver in the api
   container, the bake-off harness) as the *current* untracked-spawning pattern
   the motion would re-partition, plus the bounded-admission point (the :8090
   single-slot / 5-way CPU lanes) that a task group alone does NOT throttle.
