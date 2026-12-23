# ADR-0006: §14.4 matrix interpretations in the pure policy

**Date:** 2026-11-20 (T3.1)
**Status:** Accepted

The §14.4 permission matrix names actors that the wire model does not
carry; the pure policy resolves them deterministically and defers the
state-dependent half to commit time:

1. **"Moderator" = `chair` role.** §14.2: the 6-agent debate composition is
   "moderator plus 5-agent debate"; `ProtocolRole` has no `moderator`
   member, and framing is "Operator" (operator commands are separately
   authenticated, §14.4) — the only protocol role that can submit a frame
   is `chair`.
2. **"Claim owner" (resolution request) = investigator.** Investigators are
   the only role that may `propose_claim` (§14.4 "Claim proposal" row), so
   they are the only claim owners; the role gate is in the policy, the
   actual ownership (owner == actor of the claim) is a commit-time check.
3. **"Assigned investigators/reviewers" (research tools, CROSS_EXAM /
   FOLLOWUP) = the investigator/critic/auditor role set.** Assignment
   binding (which claim/version the reviewer is assigned) is a commit-time
   check (T3.4); the policy gates the role set and the per-phase tool set.
4. **`PUBLISH` has zero agent actions.** §14.5: publication is
   system-controlled; agents cannot set visibility fields. `DONE` /
   `AWAITING_OPERATOR` are terminal/holding states. All three are
   `system_phase` denials for every agent action and tool.
5. **Operator never acts through the action schema.** §14.4: "Operator
   commands are separately authenticated." Every `(operator, phase, action)`
   returns `operator_not_agent`.
