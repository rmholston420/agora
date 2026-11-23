# ADR-0037: Multiple profile families per run (P9.2)

**Status:** ACCEPTED (operator blanket pre-approval for P9, 2026-11-22)
**Date:** 2026-11-22
**Extends spec §25 ("multiple profile families per run" deferred-extension
boundary), §6.2 (frozen per-agent run snapshot), §14.2 (composition),
§21.5 (per-profile capability gate), §16.2 (run-start command). Lifts the
§25 boundary — approved P9 tasks may extend it (§1.4 non-goals).**

## Context

A run's model behavior is pinned per member at run start: `start_run`
(`api/rooms.py`) builds each `run_members` row with
`profile_version_id = agent.current_profile_version` — the agent's *current*
profile version. That frozen id then flows end-to-end unchanged:
scheduler `frozen_config_refs` → `context_loader` (loads the
`ModelProfileVersion`) → `workflow` (model settings + the §21.5 capability
gate `_profile_capability_ok(profile_version_id)`).

So the *machinery* for per-member profile pinning already exists and is
correct. The gap is the **operator control surface**: at run start the
operator cannot bind a member to a profile version *other than* the agent's
current one. Consequences:

- A run cannot deliberately **span multiple profile families** (e.g. a strong
  family on the auditor + a fast family on the two investigators) unless the
  operator reconfigures each agent's `current_profile_version` — which is
  a *global, permanent* change affecting every future run, not a per-run one.
- A/B testing two families in a single run, or a strong-auditor/
  fast-investigator mix, is not expressible as a run command.

"Multiple profile families per run" (a `model_profile` = a family; a
`model_profile_versions` row = a version) is therefore spec-faithfully read
as: **the operator composes one run from members bound to profile versions
spanning multiple distinct model profiles, pinned per member at run start,
frozen for the run's lifetime, each independently capability-gated, and
recorded in the run config snapshot for reproducibility.**

## Decision

Add a per-run **profile override** to the run-start command:

`RunStart` gains an optional field:

```python
profile_overrides: dict[str, str] = Field(default_factory=dict)
# key: member's agent HANDLE (operator-ergonomic, unique); value: the
# model_profile_versions.id to bind that member to for THIS run only.
```

At run start (`start_run.apply`), each member resolves:

```
profile_version_id = profile_overrides[member.handle]  (if present)
                   else agent.current_profile_version  (unchanged default)
```

Everything downstream is **unchanged** — the existing
scheduler→context_loader→workflow path already honors
`member.profile_version_id`, so a mixed-family run works the moment the
operator can pin the members. No new table, no new column, **no migration**.

### Validation (in the run-start transaction, before the run row commits)

For each `handle → profile_version_id` in `profile_overrides`:
1. `handle` must be a member of this room (else `validation_error` — an
   unknown handle is a command error, not a per-member skip).
2. `profile_version_id` must reference an existing
   `model_profile_versions` row (else `validation_error`, same class the
   agent-pinning path uses).

Both failures raise the same `validation_error` `DomainError` the
composition check uses, so the run start is rejected atomically (no partial
member set).

Note on idempotency: a run start is NOT receipt-backed (unlike room create)
— it is guarded by the room lock + room-state precondition (`idle` only). A
repeat start on a running room is therefore rejected with
`room_not_in_state` (409) regardless of the idempotency key; the `Idempotency-Key`
header is still required and the body (including the override map) still
participates in the canonical request hash for the command audit trail.

## Threat model

- **Trust boundary: operator-only.** Only the operator starts runs and only
  the operator configures agent profiles. A `profile_overrides` entry cannot
  escalate privilege: the set of profile versions the operator may bind is
  exactly the set already reachable via `POST /api/agents` (which sets
  `current_profile_version`). The override adds *mixing within a run*, not a
  *new* endpoint or trust domain.
- **Egress / local-endpoint policy (§10.6):** unchanged. Each profile
  version carries its own `base_url`/`model`, constrained to the trust domain
  by the SEC-4 check at profile *creation* time. A mixed run calls each
  member's profile endpoint; each passed SEC-4 when created. No new egress
  path is introduced by mixing.
- **Visibility (§10.3):** unaffected. Profile family is orthogonal to
  evidence/claim visibility; the override changes which *model* a member
  runs on, not what it can see.
- **Budget accounting (§11.5/§11.6):** unchanged. Tokens are attributed per
  physical model call regardless of family; a mixed run settles the same way.
- **Capability gate (§21.5):** the gate is **per member** (checked per
  activation on `context.profile_version_id`), not run-wide. A mixed run
  where one member's family has no usable capability report blocks *that
  member's* activations only; the run still starts and the other members run.
  This is the correct, already-implemented semantic — the override simply
  makes the per-member gate observable across families.
- **Audit / reproducibility (§6.2, §23):** *improved*. The per-member
  `profile_version_id` (now possibly family-diverse) is already recorded in
  `run.config_snapshot["members"]`, so a mixed-family run is fully auditable
  and the §23 evaluation harness can report the family mix.

## Permission analysis

| Actor | Before P9.2 | After P9.2 | Change |
|---|---|---|---|
| operator | pin a profile version per *agent* (global) | additionally pin per *member per run* (per-run) | additive, same trust level |
| agent / model | none (cannot choose its profile) | none | unchanged |

No new role, no new capability for non-operator actors. The run-start
command's `Idempotency-Key` contract and `extra="forbid"` schema are
preserved (the new field is a declared member, not an extra).

## Migration plan

**None.** `run_members.profile_version_id` already exists and already carries
the frozen per-member value. The change is confined to the `RunStart` schema
(one optional field) and `start_run.apply` (one resolution line + two
validations). The dev DB is untouched. `test_schema.py` head pin is unchanged.

## Tests

- **unit** — `RunStart` schema: `profile_overrides` defaults to `{}`, accepts
  a handle→version map, and `extra="forbid"` still rejects unknown keys.
- **integration** (live dev DB, fake model):
  - override pins a member to a non-current profile version → the
    `run_members` row + `config_snapshot` carry it; non-overridden member
    falls back to `agent.current_profile_version` (regression).
  - a run whose two members are bound to **two distinct families** freezes
    both correctly (the mixed-family acceptance).
  - unknown handle in `profile_overrides` → 422 `validation_error`, no run.
  - `profile_version_id` that references no row → 422 `validation_error`, no
    run.
  - repeat run start → 409 `room_not_in_state` (run start is guarded by the
    room-state precondition, not a receipt replay).
  - **per-member capability gate**: the §21.5 gate consults the member's
    FROZEN `profile_version_id`, so an overridden member is gated on the
    family it was bound to. Exercised with non-fake settings (fake mode
    admits all profiles hermetically): family A with a usable report → its
    member admitted; the overridden member on family B (no report) → blocked.
    The gate is per member, not run-wide.

## Rejected alternatives

- **A new `run_member_profile` table / explicit "family" column:** rejected —
  the column and the whole freeze+flow already exist; a new table would
  duplicate state and add a migration for no capability gain.
- **Role-keyed overrides (`auditor → family`):** rejected — a role can have
  multiple members (two investigators), so a role key is ambiguous. The
  handle key is unique per member and operator-ergonomic.
- **Agent-global repin instead of per-run override:** rejected — that is the
  *existing* behavior and is what this extension generalizes; a global repin
  leaks into every future run and cannot express a per-run A/B or mix.
