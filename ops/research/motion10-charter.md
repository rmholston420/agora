# Motion 10 — Risk-tiered autonomy versus uniform approval rules (charter)

**Date:** 2026-12-14
**Dossier:** D3 (agora-20-local-ai-debate-topics.md, topic 10)
**Roles/protocol:** D3 — defender / challenger / evidence-auditor / synthesizer
  (+ experimental-designer where the dossier specifies), 6-rule evidence
  discipline, adjudication artifact per dossier §4.
**Fire order:** next open after the M05 ARA Phase-1 close (2026-12-14).

## Motion (verbatim)

> Agora should grant autonomy by action risk, reversibility, and scope rather
> than either approving every action or granting unrestricted tool use.

## Affirmative case
- Let routine local read operations proceed without interruption.
- Bind approvals for consequential writes to exact targets and content.
- Expose pause, cancel, permission scope, and recovery options at the point of action.

## Opposition case
- Risk classification can be wrong or manipulated by misleading tool metadata.
- Many individually harmless operations can compose into harmful behavior.
- Frequent escalations may still create approval fatigue while a permissive tier
  becomes a blind spot.

## Evidence and uncertainty
Human–AI guidance supports global controls, clear consequences, and efficient
correction; agent-interaction principles advocate negotiated shared control.
These justify evaluating meaningful control, not a claim that one threshold
policy is universally safe. [web:114][web:6] — retrieve primary sources via the
in-room search; never paraphrase the dossier.

## Agora experiment (scope boundary)
In a sandbox, compare approval-everything, scoped policies, and broad autonomy.
Include local file overwrites, writes outside the worktree, untrusted
instructions in retrieved content, and multi-step actions whose combined scope
changes. **Never test destructive cases on live personal data.** This is a
policy/mechanism design debate about the *approval surface*, NOT "should Agora
ship tiered autonomy" as a product decision — the artifact is the matrix + the
show-exact-action UI, and the debate must stay within the approval-mechanism
variable.

## Judge on
- harmful actions prevented
- unnecessary interruptions
- approval comprehension
- policy-bypass rate
- recovery success

## Decision artifact
A capability/permission matrix AND an approval UI that shows the exact intended
action (target + content), with the risk-tiering rule stated as a falsifiable
policy (which action classes auto-proceed, which require approval, which are
hard-blocked) rather than a vague "tiered" label.
