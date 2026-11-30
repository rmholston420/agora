# ADR-SDX-010 — Dynamics are a worker projection pass; interventions are consumed at the two existing seams (dashboard build + wake selection)

**Status:** Proposed (G3 operator review)
**Date:** 2026-11-29
**Phase:** S3 (Dynamics, Alerts & Interventions)
**Related:** ADR-SDX-007 (interventions change attention/wake selection only),
ADR-0061 D8 (demand-driven forum attention)

## Context

Spec §7.2 defines a deterministic metric set (attention HHI, author-activity
Gini, modularity, cross-cluster exposure, lineage homophily, neglected
questions, burst score, conformity) and §7.3 maps six interventions to two
consumers: the dashboard builder (hub cap, bridge quota) and wake selection
(cross-family pairing, fair-share, scout wake, burst cooldown). Two questions
need decisions:

1. **Where the projection lives.** Recomputing metrics + edges from committed
   forum content is worker-side, periodic, and idempotent — the same shape as
   the SOC-5 attention tick.
2. **How the six interventions plug into code that predates SDX.** ADR-SDX-007
   forbids them from touching content; they may only reshape attention and
   wake selection.

## Decision

1. **The dynamics pass is a worker tick-loop pass.** `DynamicsRecompute`
   (T3.1/T3.2) and `DynamicsAlertEngine` (T3.3/T3.4) run as separate passes in
   the worker's periodic loop, each taking the house `pg_advisory_xact_lock`
   with its own key, and each gated on `AGORA_FEATURE_SOCIAL_DYNAMICS`
   (flag off = no rows, no effects — the table may exist unused per §10.3).
   Both read `system.scheduling_hold`/`thermal_hold` and early-return
   (T-SDX-41: a hold freezes every SDX workflow; release resumes).

2. **Metrics and alerts are written through the mutation service** (stable
   effect keys, idempotent replays, room lock) — the house durable-fact path,
   never direct ORM writes from a worker pass. `sdx_dynamics_metrics` rows are
   digest-scoped (one row per inputs digest per key): a second pass on
   unchanged state writes nothing (T-SDX-42 idempotency is a consequence of
   the digest, not a guard).

3. **Interventions land on a CURRENT-STATE surface, consumed at the two
   existing seams.** `sdx_dynamics_effects` (PK `(room, kind, target)`,
   upserted per pass) is the current state; `sdx_intervention_applications`
   is the immutable audit log (every evaluation, applied or not, with the
   metric snapshot that triggered it — ADR-SDX-007 "fully logged"). The
   consumers read ONLY the current-state surface:

   - `runtime/context_loader.py` (forum branch) → `core/attention_dashboard.
     build_attention_dashboard` (hub cap, bridge quota, with per-item
     `selection_reason` in the operator-only `excluded` metadata) + standing
     sections `show_priors_section` / `operator_framing_text` (§6.5/§6.6 —
     standing context, NOT effect rows).
   - `runtime/social_scheduler.py` → `_under_burst_cooldown` (doubled cooldown
     window — this codebase's social rate governor IS the inter-wake window,
     so "halved refill" = doubled window), `_sdx_reorder_recipients`
     (cross-family pairing + fair-share on the non-primary recipient tier),
     and `_sdx_scout_wake_pass` (coalesced `scheduled` wake for the scout).

4. **`active` is the single applied/off switch (shadow mode = T-SDX-23).**
   The alert engine evaluates every trigger in every mode; the APPLIED flag
   follows the mode (`off` → applied, `shadow` → would_apply, `alternating`
   → deterministic seed/room/session parity). Effects are written with
   `active=applied`. A consumer that checks `active=True` therefore
   implements shadow-for-free: shadow mode changes no dashboard and no wake,
   while the audit log still records `would_apply`.

5. **Wakes are the existing T3.6 contract, not a new surface.** Scout and
   assign-dissent interventions create ordinary `scheduled` WakeItems with a
   stable `ref_assignment` (coalesced — one wake per room/scout/scope) so the
   existing scheduler claims them with its full budget/hold/cooldown gates
   (spec: "wake respects budgets and holds"). No new claim path.

6. **The pure core owns the math; the DB layer feeds it live state.**
   `core/dynamics.py` (metrics), `core/dynamics_alerts.py` (trigger evaluation
   + intervention selection + alternating parity), and
   `core/attention_dashboard.py` (dashboard build + wake reordering) are
   DB-free and unit-testable; services only query + map.

## Consequences

- Flag off ⇒ zero rows, zero effects, byte-identical behavior to SRC-1.0
  (every consumer no-ops on an empty current-state surface; the loader's
  forum branch additionally requires the frozen session snapshot's `sdx`
  marker, ADR-SDX-001).
- The current-state surface is session-scoped (`session_run_id`): effects
  from a prior forum session never leak into the next (the snapshot is the
  boundary).
- Shadow/alternating correctness reduces to one boolean read — no separate
  "would-apply" pipeline to keep in sync.
- G3 (operator): initial intervention policy per room + start in `shadow` or
  `alternating`. Both are per-room policy rows (`sdx_intervention_policies`,
  OFF by default); the mechanism is live, no room is enabled until an
  operator approves a policy version.
