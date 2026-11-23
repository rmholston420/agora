# ADR-0042: External consequential actions (P9.7)

**Status:** ACCEPTED (operator blanket pre-approval for P9, 2026-11-22)
**Date:** 2026-11-23
**Extends spec §19.4 (SEC-7, SEC-8, SEC-10), §7.1/§7.2 (transactional mutation +
effect receipts), §4 (at-most-once effects), §10.6/SEC-4 (trust-domain egress),
§1.4 non-goals ("external publishing"), and §25 (the
"external consequential actions" deferred-extension boundary). Lifts the §25
boundary — approved P9 tasks may extend it (§1.4).**

## Context

The delivered application's whole effect surface is *intra-forum*: posts,
claims, notes, assessments, and the four read-only research tools
(`web_search`, `fetch_url`, `library_search`, `read_passages`). Every effect
is reversible, scoped to the room, and gated by §7.6 phase fencing.

But an investigation that is genuinely useful must sometimes act *outside* the
forum — file a ticket, post a summary to an operator's own system, trigger a
deploy, send a message. That is a **consequential action**: a side effect on an
external system that is NOT reversible inside Agora, and therefore cannot ride
the normal "propose-then-reverse-in-forum" model. The spec addresses it in two
lines and defers the rest:

- **§19.4 SEC-7** — "Future consequential actions require **exact-call
  approvals consumed atomically**."
- **§19.4 SEC-8** — "Agents cannot create identities, change permissions, or
  select **arbitrary endpoints**."
- **§1.4** lists "external publishing" as a non-goal that "approved P9 tasks
  may extend"; §25 names "external consequential actions" the deferred
  boundary; §1807 is explicit that "Build approval is not permission for
  arbitrary future live/consequential actions."

So the extension is spec-faithfully read as: **the agent may PROPOSE a
consequential action; the operator PRE-APPROVES the exact invocation; the
action executes only by atomically consuming that approval.** No approval, no
effect — and one approval can never be spent twice.

## Decision

### 1. Operator-registered action catalog (SEC-8: no arbitrary endpoints)

A new `consequential_actions` table is the operator's allowlist. Each row is a
named, operator-configured external action: `handle` (unique, the only
identifier the agent may name), `description`, `method` (GET/POST), `base_url`
+ `path`, and `arg_schema` (JSON Schema). **The agent can name a `handle` and
fill `args` — it can never supply an endpoint, method, or path.** The
`base_url` host is validated with the SAME `endpoint_in_trust_domain` policy
as P9.6 (loopback or `trusted_local_hosts()`) at registration — a public host
is a `validation_error` and never persists. This is SEC-8 exactly: the endpoint
set is operator-fixed, not model-selected.

### 2. Exact-call approval ledger (SEC-7: the core)

A new `consequential_approvals` table holds the operator's per-invocation
consent. An approval is issued by an explicit operator command and binds ONE
exact invocation:

- `action_handle` (FK to the catalog),
- `args_fingerprint` — `sha256` over the **canonical** argument encoding
  (sorted keys, `json.dumps(..., sort_keys=True)`), so two approvals for the
  same action with different args are distinct,
- a scope: `run_id` + `agent_id` (the approval is only spendable by that agent
  in that run — no cross-run reuse),
- `state` ∈ `pending | consumed | expired | revoked`,
- `expires_at` (optional; a pending approval past its expiry is `expired`),
- `consumed_effect_key` (set at consumption; NULL until then).

Unique constraint `(action_handle, args_fingerprint, run_id, agent_id)` → at
most ONE pending approval per exact invocation per scope. An approval is
**single-use by construction**: consumption is the only `pending → consumed`
transition and it happens atomically (Decision 4), so the same exact call can
never execute twice from one approval.

### 3. The `consequential_action` agent action

A new action type `consequential_action` joins the §9.3 action union:
`{type: "consequential_action", action_handle: str, args: dict}`. It is a
PROPOSAL — the model says "I want to perform external action X with these
args." It does NOT carry an endpoint or a key.

**Authorization is denied by default.** `consequential_action` is added to
NO phase's `authorized_actions` matrix (the same exhaustive `test_policy.py`
matrix that P9.4/§14.2 already pin). An operator who wants the capability
opted in enables it for a specific room/run — but the *spec-default* is that
no agent in any phase may emit it, so the shipped behavior is unchanged (zero
friction, §1.4 baseline preserved) and enabling it is a deliberate, ADR- or
command-level operator act (matching §1206 "changes weakening permissions
require a … operator approval"). The action is inert until both the
authorization AND an unconsumed approval exist.

### 4. Atomic consumption at the effect seam (SEC-7 + §7.1 + §4)

Execution lives in the existing §7.1 `MutationService.apply` path (where every
effect already runs in one transaction with §7.2 idempotency). For a
`consequential_action`:

1. Compute `args_fingerprint` (canonical SHA-256).
2. `SELECT … FOR UPDATE` the matching `consequential_approvals` row
   (`action_handle + args_fingerprint + run_id + agent_id`, `state=pending`,
   not expired). **No row / expired / revoked → typed denial**
   (`approval_required` / `approval_expired` / `approval_revoked`) recorded as
   an audited `consequential_invocations` row (SEC-10), and the transaction
   applies NO external effect. This is the "no approval, no effect" invariant.
3. **Found → consume in the SAME transaction**: CAS the approval
   `pending → consumed` (setting `consumed_effect_key` + `consumed_at`),
   enqueue the external dispatch to the **outbox** (the existing
   claim/lease/ack dispatcher — §4 at-most-once, §11.4), and write the
   `consequential_invocations` audit row + the §7.2 `EffectReceipt`.

Consumption and dispatch-queueing are one commit: a crash after the commit
re-dispatches from the outbox (at-most-once), a crash before it rolls the
approval back to `pending` (the exact call may still be attempted, which is
correct — it was never consumed). A DBOS replay of the same step re-enters
through the §7.2 `EffectReceipt` check and returns the original receipt
without re-consuming (idempotent, matching the existing mutation pattern).

### 5. The dispatch is trust-domain-only (SEC-4 / SEC-8)

The outbox dispatcher performs the HTTP call through the same
trust-domain discipline as P9.6's `dispatch_target` (loopback /
`trusted_local_hosts()` only, `endpoint_in_trust_domain` re-checked at
dispatch — defense in depth against a catalog row added or edited out of band).
The external response status is recorded on the `consequential_invocations`
row (audited, SEC-10). The operator's external system is their own local
server — no cloud egress, §10.6 "never cloud fallback" holds.

## Consequences / permission analysis

| Concern | Change | Mitigation |
|---|---|---|
| Unbounded external effect (SEC-7) | agent could trigger external side effects | default-DENIED authorization (no phase permits the action) + an explicit per-invocation operator approval + atomic single-use consumption; no approval = no effect |
| Arbitrary endpoints (SEC-8) | model could name any URL | the agent names only a `handle` from the operator catalog; `base_url` is trust-validated at registration AND re-checked at dispatch |
| Approval reuse / double-spend | one approval could fire many times | single-use by construction: `pending→consumed` is atomic in the §7.1 txn; unique constraint caps one pending approval per exact call per scope |
| Scope creep / cross-run replay | an approval could be spent in the wrong run/agent | approval is bound to `run_id + agent_id`; the consumption query matches all four |
| Egress / SSRF | dispatch could reach a public host | trust-domain-only (loopback + operator list), re-validated at dispatch (P9.6 pattern) |
| At-most-once (§4) | a crash could double-fire the external call | outbox claim/lease/ack + §7.2 effect receipt idempotency; consumption and queueing are one commit |
| Auditability (SEC-10) | external effects must be auditable | every attempt (executed or denied) is a `consequential_invocations` row with the decision + external status |
| Replay / crash (§21) | consumption must survive a crash | consumption is durable DB state; crash-before-commit rolls back to `pending`, crash-after-commit re-dispatches from the outbox |

## Migration plan

One additive Alembic revision (head after `p96ext`): `p97cons` — three
tables: `consequential_actions` (catalog), `consequential_approvals`
(approval ledger, with the unique exact-call constraint), and
`consequential_invocations` (audit). All additive; no enum change, no data
change, no existing row touched. Guarded/idempotent (check
`information_schema` first) per the standing migration rule (the disposable
`create_all` test materializes the current ORM first — same guards as
ADR-0036 `p91emb` / ADR-0041 `p96ext`). Downgrade drops the three tables
(dev schema is disposable).

## Acceptance

1. **Unit:** `args_fingerprint` is canonical (key order / whitespace-
   insensitive, distinct arg sets → distinct fingerprints); the authorization
   matrix excludes `consequential_action` from every phase by default
   (`test_policy.py` exhaustive matrix green); the consumption decision is a
   PURE function of (approval state, expiry, scope match) → the exact typed
   denial or a consume.
2. **Integration (real Postgres :5435 + a stub external HTTP server on
   loopback):** (a) a registered action with a **public** host is rejected at
   registration (`validation_error`); (b) an agent emits
   `consequential_action` with **no** approval → typed `approval_required`
   denial, **no** external call made (stub sees zero requests), audit row
   recorded; (c) the operator issues an exact-call approval → the action
   executes: the stub receives ONE request, the approval is `consumed`, and a
   **second** identical action is `approval_required` again (the approval was
   spent); (d) a replay / repeated step does not re-consume (idempotent via
   the effect receipt); (e) an expired/revoked approval denies with the right
   code.
3. **Migration:** `test_schema.py` head pin → `p97cons`; the disposable
   downgrade/upgrade path is green.
4. **Regression:** full unit green; cross-suite integration (P9.1–P9.7 +
   schema + openapi) green; ruff + mypy clean. `test_policy.py` matrix
   (default-deny) green.

## Notes

- The agent action is a **proposal**; the *authority* to spend is the
  operator's approval row. This is the spec's exact split — the model can
  never self-authorize a consequential effect.
- The capability is **off by default** (no phase authorizes the action), so
  the shipped behavior is byte-identical to pre-P9.7 until an operator
  deliberately enables it AND issues an approval. §1.4 and §1807 are
  preserved: "build approval is not permission for arbitrary future
  consequential actions."
- The dispatch reuses the P9.6 trust-domain discipline and the existing
  outbox dispatcher — no new egress primitive, no new network surface.
