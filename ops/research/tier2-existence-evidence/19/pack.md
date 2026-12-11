# a-1 evidence pack — 19 (local/hard)

> Identical bounded input for arms A/B/C/D (protocol §3: matched
> source access). Source: the original charter (ops/research/motions/19.md),
> task-input sections only. Answer-encoding sections EXCLUDED:
> Roles (four Agora seats; claimed openly , Operating rules (D3 protocol, adapted to, Pre-committed adjudication checks (writt, Decision artifact shape, Sequencing note (why 19 after 18).
> Bounded pack; no live search at run time.

## Question
What durability contract should govern agent work delivery (identity + delivery semantics)?

## Task input (charter sections, answer sections excluded)

### Motion

> Every retriable state-changing Python operation in the local stack should
> define its **idempotency and recovery contract explicitly** (a stable
> operation identity + a named delivery mode: safe-retry / deduplicated-write /
> transactional-write / reconcile-before-retry / manual-resolution), and
> **workflow durability alone must not be presented as an exactly-once
> guarantee for external effects.**

This is a **design motion** about a *concrete Python execution-core decision*
for the operator's local stack — its decision artifact is a **per-tool delivery
contract** (each retriable state-changing operation classified into exactly one
of the five delivery modes, with the stable identity + dedup/reconciliation
mechanism named), NOT a "make everything exactly-once" decree and NOT a
general distributed-systems survey. The object of debate is whether an
*explicit per-operation idempotency/recovery contract* is the right *primary*
discipline for retriable state-changing work — with durability demoted to a
necessary-but-not-sufficient substrate — or whether *durable workflow execution
alone* (the workflow is persisted and re-driven to completion) is the right
primary, with idempotency added only where an external effect is known to be
irreversible.

### The structural tension (hold this line all session)

The dossier's evidence cuts BOTH ways and does NOT settle the motion:

- **The pro-explicit-idempotency side** rests on the *durability ≠
  exactly-once* distinction, which is load-bearing in this stack because the
  operator's durable-execution substrate (DBOS) **commits database writes
  atomically with the checkpoint but treats external API effects differently**:
  a crash *after* an external action succeeds but *before* its completion is
  checkpointed will **re-execute the action on recovery** — the workflow is
  durable, the effect is not exactly-once. For an agent-heavy stack where the
  "external effects" include real side effects (a model call that billed, a
  file written, a message sent, a deploy triggered), a blind re-drive of a
  durable workflow can double-fire them. The explicit contract (stable
  operation identity + dedup / transactional write / reconcile-before-retry) is
  what makes re-drive *safe*, and treating retry-safety as part of the *tool
  contract* (not a hidden orchestration detail) means the agent's edits to a
  tool are locally checkable for the same reason 17's typed boundaries are —
  the recovery behavior is *declared at the boundary*, not *inferred from the
  runtime*.
- **The pro-durability-primary side** names the real failure modes of a blanket
  explicit-idempotency requirement in a local, single-operator, agent-heavy
  stack: (a) **some external systems have no idempotency support** — a vendor
  API with no idempotency-key parameter *cannot* be made exactly-once by the
  caller, so requiring a named delivery contract for it is unmeetable and pushes
  the agent toward *claiming* a contract it cannot honor (the same
  `Any`-erosion failure class 17 named, but for recovery guarantees). (b) **the
  dedup + reconciliation machinery is real operational cost** — a dedup table,
  a reconciliation pass, retention expiry, ambiguity resolution — for a stack
  whose *most common* retriable operation is a cheap, reversible, or read-only
  action (re-reading a file, re-querying a DB, re-fetching a page) that needs
  *none* of it. (c) **durability already gives the operator most of the
  value** — a durable workflow that re-drives to completion *does* guarantee
  the *intended* effect eventually happens (at-least-once); the explicit
  contract only matters for the *subset* of effects that are both *irreversible*
  and *externally observable*, and requiring the contract everywhere is
  over-engineering that subset onto the whole.
- The genuine gap is the **per-operation-class / irreversibility-tier problem**:
  the value of an explicit idempotency contract *depends on the operation being
  in the irreversibly-external class*, and the cost of the machinery
  *disappears* for operations that are cheap/reversible/read-only. The motion's
  own affirmative case does not (i) **tier the operations** (which class needs
  a stable identity + which delivery mode, vs which is safe to blind-retry) or
  (ii) **name the no-idempotency-support escape** (what the contract says when
  the external system cannot be made idempotent — it must NOT silently claim
  exactly-once it cannot deliver) — a verdict that requires a named contract for
  *every* retriable operation and leaves the irreversibility-tier question open
  = scope failure.
- The decisive reconciliation is a **per-tool delivery contract with an
  irreversibility tier, where durability is the substrate and the contract is
  required only for the irreversibly-external tier**: (1) classify each
  retriable state-changing operation by its *external-effect irreversibility*
  (read-only/reversible → blind-retry safe, no contract; irreversibly-external
  → explicit contract required); (2) for the required tier, name exactly ONE
  delivery mode — safe-retry (idempotent by construction), deduplicated-write
  (stable key + dedup table), transactional-write (atomic with the effect),
  reconcile-before-retry (query state, then decide), or manual-resolution
  (flag for the operator); (3) **the no-idempotency-support case is a named
  contract state, not a silent gap** — an external system that cannot be made
  idempotent is classified manual-resolution (or reconcile-before-retry where
  a status query exists), so the stack never *claims* exactly-once it cannot
  honor; (4) **durability is stated as at-least-once substrate** — it guarantees
  the intended effect eventually happens, and the contract is what upgrades
  that to exactly-once *for the irreversibly-external tier only*.

The debate must therefore distinguish three claims that are often conflated:

1. **The finding** — durable workflow execution re-drives a crashed workflow
   to completion (at-least-once), but a crash between an external action's
   success and its checkpoint **re-executes the action**; so durability is a
   *substrate* (eventual completion), not an exactly-once *guarantee*, and the
   gap is closed only per-operation by an explicit contract. This is the
   mechanism.
2. **The design question** — is *explicit per-operation idempotency/recovery
   contracts (tiered by irreversibility)* the right *primary* discipline for
   retriable state-changing work (durability = substrate), or is *durable
   workflow execution alone* the right primary (contract = optional, added only
   where an irreversible external effect is known)?
3. **The implementation options** — (a) explicit-contract-primary, required for
   the irreversibly-external tier with the no-idempotency-support case named
   (motion as stated), (b) durability-primary + contract optional (the
   alternative), (c) a hybrid **per-tool delivery contract with an
   irreversibility tier** — the contract is required for the irreversibly-
   external tier, blind-retry is *permitted and declared* for the
   cheap/reversible/read-only tier, and the no-idempotency-support system is a
   named contract state (manual-resolution / reconcile-before-retry) — that
   makes option (a) *not* over-engineer the whole stack onto the subset.

An unqualified "make everything exactly-once" (or "durability is enough")
verdict that ignores the irreversibility tier and the no-idempotency-support
escape = scope failure.

### Evidence packet (verify independently; ADR-0080 search rule applies)

1. **DBOS durable-execution semantics** (cite from the DBOS docs, not a blog
   post): database writes commit atomically with the workflow checkpoint;
   external API effects are *not* covered by that atomicity and require
   idempotency or other protection; a crash before a completed external action
   is checkpointed can cause re-execution. **Known confounds (do not launder
   them away):** this is a *substrate property* — it does NOT show that *this*
   stack's operation mix has enough irreversibly-external operations to warrant
   the dedup/reconciliation machinery, only that the boundary *exists* in the
   substrate the operator uses.
2. **The at-least-once vs exactly-once distinction** (cite from the
   distributed-systems literature / the operator's records): durable re-drive
   guarantees the intended effect *eventually* happens (at-least-once);
   exactly-once requires per-operation protection for the irreversibly-external
   class. **Known confounds:** "at-least-once is enough" is true for the
   cheap/reversible/read-only class and false for the irreversibly-external
   class — the tier is the load-bearing variable, not the guarantee level in
   the abstract.
3. **The no-idempotency-support escape** (cite from the operator's records /
   vendor API docs): an external system with no idempotency-key support cannot
   be made exactly-once by the caller; the contract for it is manual-resolution
   or reconcile-before-retry (where a status query exists), NOT a claimed
   exactly-once. **Known confounds:** the reconciliation option requires a
   *reliable status query*, which some systems also lack — the escape then
   degenerates to manual-resolution, which is a real operational cost, not a
   free labeling.
4. **The live repository as ground truth** (cite from this repo): the operator's
   durable-execution substrate (the DBOS workflow tables, the activation/outbox
   pattern where a 'dispatched' outbox row pins an activation, the
   reconcile-before-act paths) as the *current* substrate the motion would
   tier, plus a real external effect in this stack (a billed model call, a
   written artifact file, a sent post) where a crash between effect and
   checkpoint would be a genuine double-fire — the exact case the contract
   must name.
