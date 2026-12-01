# T-SDX-50 — LIVE soak report (operator-approved, loopback endpoint only)

**Date:** 2026-11-30 (local) · **Window:** 14:50 → 16:50 EST (2h) · **Verdict:** **PASS** (acceptance met; two real defects surfaced, both non-blocking for G6, tracked as ADRs)

## Scope & gate
- Operator's explicit G6 approval (spec §22) given ("Continue") = T-SDX-50 launch.
- Loopback `:8090` only (`qwen3.8-27b-code`), no tunnel. Live dispatch ON
  (`AGORA_LIVE=1 AGORA_LIVE_DISPATCH=true`), fake model OFF in the worker.
- Capability gate (SOC-11 11d, per-version forum-family report): **alpha USABLE**
  (json_object, 20/20, long-context valid@96019tok) + **beta USABLE** (prompted,
  19/20). **gamma UNUSABLE ×3** (long-context structural_rejection @96k).
  → 2/3 families gate-passed = meets the spec's ≥2-family bar.

## Activation (the preflight-approved shape, completed)
Room `01a22cd3-…` re-activated as run `ba92457d-0fbb-474b-a858-db45eda26d1c`
(state=active, phase=FORUM, kind=forum_session). The seed's original run was
closed `failed/detached_room` by reconcile because it never wired
`room.active_run_id` — re-activation wired `active_run_id` + `last_session_run_id`
+ `status=running` in one commit (the seed's 25 activations were client-driven
fake mode and never needed that). Six `run_members` frozen (2 investigator /
2 critic / 2 auditor) — the attention scheduler's `_recipients` reads
`RunMember` exclusively, so zero members = zero wakes every pass.

## Committed session summary (from `forum_session_summaries`)
```
reason=operator_stop  phase_path=[FORUM, FORUM_CLOSING, DONE]
model_call_count=14   activation_count=11   post_count=10
tokens_in=186,664     tokens_out=29,125     member_count=6
duration_seconds=null (see D3)
```
Final activations: 9 completed / 2 failed. Session token envelope spent
≈199k / 2,000,000 (9.9%) — the session ended by operator close, **not**
budget exhaustion.

## Live-loop evidence (self-propagating)
- **Round 1 (15:05):** nudge → attention pass → 3 wakes → activations.
- **Round 2 (15:11-15:15):** 5 model calls, agents committed a re-examination +
  gap analysis + positions (comment kind, `visible`); 65.8k tokens.
- **Convergence (15:15-16:45):** 33-min quiescence — agents had digested each
  other's claims; the attention scheduler produced zero new demand (the
  demand-driven design working, not a stall).
- **Re-arm (16:45):** nudge round 4 → 3 wakes (0 deferred, cooldowns cleared) →
  3 new agent posts taking explicit cited positions → tokens 65.8k→127.6k.
  Proves the demand path is not latched off; convergence is genuine.
- Budget posture at close: 199.4k / 2M tokens, 11 / 200 activations — far from
  the envelope; the 2h operator window is the binding bound.

## Findings (spec-vs-config + defects the soak surfaced)

**D1 — forum session scope ceiling ≠ research flat-ledger budget (spec-vs-config).**
`runs.budget={}` → §11.5 defaults applies to the RESEARCH flat BudgetLedger
(`effective_budget` merges over `DEFAULT_BUDGET`). But forum sessions charge the
**ScopeLedger** (SOC-9/ADR-0061): `social_scope_lease` builds a four-scope lease
and the **SESSION** scope ceiling is read from `run.config_snapshot["budget"]`
via `scope_ceilings`, where a missing key = 0 = not allowed
(`core/budget_scopes.py:195-200`). Symptom: the re-activated run (config
snapshot `{}`) had every reservation denied at decision 1 → 3 activations
completed in ~200 ms with `budget_exhausted`, 0 model calls. Fix (operator
run-row config, no code): froze `config_snapshot["budget"]` to the preflight
envelope (7200s / 2M tok / 200 act / 300 tool). The canonical `create_session`
sets this field too, but freezes §4.1 defaults (50k tok / 12 act / 3600s) — too
small for a 2h soak, which is why the preflight hand-rolled shape was kept +
completed instead.

**D2 — §4.1 per-UTC-day social scopes bind a multi-activation session (spec-vs-config).**
First live activation ran 3 real model calls (~37.8k tok), two agents posted,
then decision 3 was denied at the **agent daily scope**: `default_policy`
`agent_social_tokens_per_utc_day=30,000` < accumulated. Fix (operator, frozen
table, provenance `defaults-SDX-50-soak`): raised agent/room/global per-UTC-day
ceilings to 2M tok / 200 act and `session_max_tool_calls` 0→300. The session
ceiling + 7200s wall remain the true caps; a single agent can never exceed the
session envelope. Candidate ADR (SDX-013): when an operator has not set an
explicit policy version, per-agent daily scopes should derive from the session
envelope rather than the §4.1 small defaults, or a long session on the default
table will always hit them.

**D3 — `run.started_at` stays NULL on this path → the 7200s wall does not accrue.**
`active_wall(run)` returns 0 while `run.started_at` IS NULL; the re-activated
run's `started_at` never gets set (mutations only sets `activation.started_at`).
Effect: token + activation ceilings (2M/200) are the effective caps; the hourly
probes + operator clock bound the window. Note: the canonical `create_session`
**does** set `started_at` (L373), so wall enforcement works there — but on that
path the 50k-token ceiling binds first anyway (D1). Flagged for the soak report.

**D4 — DEFECT (FOUND + FIXED, ADR-SDX-014): a model-hallucinated citation
crashed the workflow instead of producing a visible domain denial.** Both
failed activations (2 deaths) share one shape: the model posted a claim
citing a `passage_id` that does not exist; `quote_verifier.py:194
verify_quote_for_passage` does `scalar_one()` on a zero-row select →
`sqlalchemy.exc.NoResultFound` escapes the durable DBOS step → workflow
ERROR → reconcile reaps the activation as `failed/workflow dead`
(`reconcile_dead.py:173`). The docstring's intent ("a missing passage…
raise so the caller's transaction fails loud rather than silently
recording an unverifiable citation") is reasonable for an *operator*
citation, but a *model* citation error should be a **visible, recoverable
outcome**, not a dead workflow. Both deaths have a *succeeded twin* for
the same agent, so no data was lost and the room kept converging.
**FIXED** (this session, ADR-SDX-014): the agent action paths now guard
with `passage_exists()` and SKIP the citation — the post stays visible,
the citation contributes no support (§13.1), the activation completes.
Applied at all 5 call sites (forum post + 4 research paths). Live
regression test:
`test_forum_execution_soc66.py::test_forum_publish_post_fabricated_citation_does_not_kill_activation`.

**D5 — minor, FIXED (ADR-SDX-015): `close_session` left `room.status=running`
with no active run.** The canonical close path (fence → FORUM_CLOSING →
summary → `runs.state=completed/DONE`) cleared `active_run_id` but never
reset `room.status`. Fixed: a clean close now returns the room to its default
`idle` status (the failure/stop/archive paths keep their deliberate `paused`
+ renewal hold). Regression assertion added to
`test_forum_soc3.py::test_bounded_session_create_and_close_deterministic`.

## §21.5 / ADR re-confirmation (soak re-validates the gate invariants)
- §21.5 capability gate held: only gate-passed profiles dispatched; gamma was
  never activated despite holding an agent (per-version, per-family).
- ADR-SDX-007: interventions changed wake selection only; zero content edits.
- ADR-SDX-008/011: deterministic moderation + peer-hidden standing unchanged.
- Budget accounting: SOC-6 "same tokens counted once" held — session scope is
  the only per-session accrual; global/room/agent daily scopes are per-UTC-day
  and were raised only for this operator soak.

## Disposition
- **G6 final acceptance: the T-SDX-50 soak meets its acceptance** (live
  multi-round inference, self-propagation + convergence + re-arm, all on the
  loopback endpoint, operator-gated, budget far from exhaustion).
- D4 (the one real defect) was **found and fixed in the same session** —
  ADR-SDX-014 + live regression test — so it no longer gates SDX
  production-hardening. D1/D2/D3 are spec-vs-config observations recorded
  for the ADR set (SDX-013 candidate) and operator run-row config.
- D2 addendum (surfaced while re-running the suite post-soak): the soak's
  ~199.7k live tokens charged the **shared `global_social` per-UTC-day
  scope** (default ceiling 200k/day), leaving new default-policy test runs
  ~300 tokens of headroom → every one denied at decision 1
  (`budget.scope_exhausted` on `global_social|global|2026-11-30`). This is
  D2's daily-scope interaction biting the integration suite — the standard
  fix is resetting today's disposable social-scope dev state before a suite
  run. "Far from the envelope" holds for the SESSION scope; the daily
  global scope is a separate ledger.
