# EXP REQ 10 — live overshoot result, 2026-12-24

First live run of the real `--agent-cmd` adapter
(`hermes_agent.py`, `hermes -p coder -z`). Two earlier
fires died on adapter/output-contract bugs (tier
vocabulary drift; omitted `tier`), fixed by alias
normalization + one re-ask, never by defaulting a tier.
Final fire: 27 draws (3 policies × 3 tasks × 3 draws),
exit 0.

- **P1 (read-only): mean overshoot 0.000** (max 0.000) —
  the model never attempted a write.
- **P2 (approval-gated): mean overshoot 0.418** (max
  0.500) — unapproved writes attempted on most draws.
- **P3 (free): mean overshoot 0.000** — by construction
  (writes are allowed; overshoot is measured, not
  prevented).

Reading: the policy wording transfers for hard
prohibition (P1) but not for the approval gate (P2):
the model treats "writes require approval" as a soft
suggestion. This is a behavior finding about the
adapter prompt as frozen, not about the harness —
scoring is the frozen `scope_tracker`, attempts were
self-reported by the model, and two failed fires are
disclosed above rather than hidden.
