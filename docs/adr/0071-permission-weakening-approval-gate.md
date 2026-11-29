# ADR-0071 — Permission-weakening approval gate on agent PATCH (§15.6, G5)

**Status:** Accepted (2026-11-28, operator standing goal: full audit → fill
gaps, implemented live-verified).

**Context:**

Spec §15.6: "changes weakening permissions require an ADR/operator
approval." `patch_agent` (`api/agents.py`) previously applied
`tool_permissions` changes **unconditionally**, at any time, with no
weakening detection, no approval step, and no audit row. `tool_permissions`
is the live, non-frozen grant map the controller reads for new decisions
(`{"search": true, "read": true}` shape — boolean grants / numeric caps), so
an unreviewed weakening widens what an agent may do on every future
activation.

**Decision:**

1. **Weakening = monotonic grant expansion.** `_weakened_tools(old, new)` in
   `api/agents.py` compares the two grant maps tool-by-tool: a tool is
   weakened when it is newly granted, re-enabled (false→true), or a numeric
   cap is raised. Removals / cap reductions are **tightening** and never
   require approval — operators must never be blocked from removing
   permissions.
2. **Reject without approval.** A weakening patch without the new
   `require_permission_approval: true` flag is rejected with
   **403 `permission_denied`** whose `details` name the exact
   `weakened_tools` plus a re-issue hint — the operator sees precisely what
   they are approving.
3. **Approve + audit.** With the flag, the change applies and an
   append-only `GlobalAuditEvent` row
   (`config.agent_permission_weakening_approved`) records actor, agent,
   old/new maps, and the idempotency key — the §6.4 config-surface audit
   (agent config is `config_scope`, so there is no room-local event).

The flag defaults to `false`, so existing callers (and the frontend, which
has no `tool_permissions` PATCH surface — AgentDetail renders read-only)
are unaffected except that unreviewed weakenings now fail closed.

**Verification:**

- Unit/integration: 3 new tests in `test_api.py` (weakening→403 + tool
  named + nothing applied; weakening + approval→200 applied + exactly one
  audit row; tightening→200 no approval) — 33/33 file green.
- Live HTTP on :8400: create agent → PATCH adding `fetch_url` without
  approval → **403** `weakened_tools:["fetch_url"]`; re-issue with
  `require_permission_approval:true` → **200** applied; audit row present
  in `global_audit_events`.
- ruff + format + mypy clean. The unrelated `test_external_agents_p96.py`
  flake (stub-server test; moving failure set, one of three isolated runs
  fully green, never calls the changed endpoint) is environmental, not a
  regression.
