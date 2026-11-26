# SOC-5 — attention / scheduler (demand-driven wake loop)

**Status:** COMPLETE (gate recorded below; merged to main)
**Branch:** `task/SOC-5-attention-scheduler`
**Depends on:** SOC-1 (`a907712`), SOC-2 (`20d3853`), SOC-3 (`dda965f`),
SOC-4 (`d946ef5`)
**Gate:** self-verify (dev-DB integration + unit; **no :8090**)
**Spec:** SOC 1.0 §7.1–7.3 (attention derivation, demand-driven tick, causal
circuit breakers); ADR-0061 §8 (ladder row) + §9 / D8 (demand-driven)

## Context

SOC-3 landed bounded FORUM sessions but with **no wake producer**: ADR-0061
(D8, demand-driven) retires the retired `OPEN_FORUM` cadence producer, so a
forum session had nothing to create `scheduled` wakes for its members. The
unbounded `open_forum.py` cadence loop is retired (`mode_not_enabled` until
SOC-G2), and `commit_failure` (SOC-3) had no **live caller**. SOC-5 is the
**pre-inference producer side** — it turns committed forum events + due
exploration checkpoints into durable attention groups and `scheduled` wakes
the *existing* T3.6 scheduler already consumes, and wires `commit_failure`'s
live caller. ADR-0061 §8 row: *"attention scheduling (demand-driven, cheap
eligibility before inference, causal circuit breakers)."*

Everything is **mode-gated** behind `AGORA_SOC_FORUM_ENABLED` (default off
until SOC-G2), so the whole slice is a no-op on the dev DB today and is
fully testable without :8090. Forum agent **execution** (the action appliers
+ dashboard context) is a separate follow-up slice — the T3.6 applier registry
is research-only; SOC-5 creates the wakes, it does not execute forum actions.

## Scope (in)

1. **`core/social.py` (MODIFIED, pure):** the §7.1–7.3 decision helpers.
   - `ATTENTION_PRIORITY_ORDER` — the §7.1 priority order (8 reasons).
   - `attention_wake_priority(reason)` — maps a reason to its rank.
   - `attention_group_key(thread_id, proposal_id, reason)` — the coalesce key
     (same reason in the same thread/proposal scope coalesces to one wake).
   - `attention_eligible(...)` — §7.2 cheap eligibility (before any
     per-agent / inference work).
   - `causal_breaker_block(depth, thread_window, caps)` — §7.3 causal circuit
     breakers (depth, per-thread 15-min window, fan-out); **projected-total**
     semantics ("max six" = the 7th is blocked).
   - `exploration_due(...)` — §7.2 exploration checkpoint math.

2. **`runtime/social_scheduler.py` (NEW, ~800 lines):** the demand-driven tick.
   - `SocialAttentionScheduler.run_pass()` — one §7.2 controller tick: drain
     due `forum.attention.derive` **outbox intents** (at-least-once, deduped,
     the `uq_outbox_dedup` key) → event→attention derivation → §7.1
     priority/coalesce → §7.3 causal breakers (depth + per-thread window +
     fan-out) → §7.2 checkpoint advance + exploration → emit `scheduled` wake
     items. **Reuses the T3.6 wake→activation consumer unchanged.**
   - Per-thread §7.3 window via a faithful join:
     `Activation → WakeItem(owning_activation_id) → Post(causal_root_id) →
     Post.thread_id` (NOT room-scoped — the spec is "max six per thread").
   - `emit_attention_intent(...)` — the committed-event outbox intent
     (deduped by source event seq; `passive_only` flag for §7.3 MUST events).
   - **§7.3 MUST guard:** reactions / ballot votes are emitted with
     `passive_only=True`; the derive then creates the attention group + a
     passive notification **only — never an inference wake**.
   - `session_policy(run)` — None-safe read of the frozen policy snapshot
     (the house `dict[str, Any]` pattern).
   - `ForumFailureReconciler.run_pass()` — the **live `commit_failure`
     caller**: a bounded session whose frozen budget (`research_exhausted` →
     `tokens`/`wall`/`deadline`) is exhausted is finalized as `failed` with
     the PERSISTENT `failure` renewal hold (no restart loop). Mode-gated
     (`disabled=True` when the flag is off).

3. **`runtime/worker.py` (MODIFIED):** constructs `SocialAttentionScheduler`
   + `ForumFailureReconciler` and runs BOTH passes **before** the T3.6
   `scheduler.run_once()`, so wakes created in this tick are consumed in the
   same tick.

4. **Tests:**
   - `tests/unit/test_forum_attention.py` (NEW, 251 lines / 22 tests) — pure,
     no DB: §7.1 priority, coalesce, §7.2 eligibility, §7.3 breakers
     (projected-total), exploration math.
   - `tests/integration/test_forum_soc5.py` (NEW, 11 tests, dev DB, 0 model
     calls) — (a) mode gate no-op with real pending work; (b) §7.1 committed
     content → attention group + one `scheduled` wake (author excluded);
     (b2) recommit dedupe (unique outbox key); (c) §7.2 producer→consumer seam
     (T3.6 consumes the wakes into activations with a profile ref, 0 model
     calls); (d) §7.3 MUST passive-only → zero inference wakes, notification
     delivered; (e) exploration checkpoint → one wake + next_due advance, and
     the empty-check (no session) advances with no wake/activation/session;
     (f) §7.3 thread-window breaker defers the 7th (and allows the 6th);
     (g) `commit_failure` live caller finalizes an exhausted session as
     `failed` + persistent `failure` hold, and leaves a fresh session alone.

## Scope (out)

- Forum agent **execution** (the `publish_post`/`cast_ballot`/… appliers +
  dashboard context in `ActionController`) — the T3.6 applier registry is
  research-only; a follow-up slice before SOC-G2. SOC-5 is the pre-inference
  producer only.
- Budget **scopes** (SOC-6), proposals/ballots **API** (SOC-7), research
  bridge (SOC-8), accounting cutover (SOC-9), **API/UI routes** (SOC-10).
- The mode stays `mode_not_enabled` until SOC-G2 (machinery behind
  `AGORA_SOC_FORUM_ENABLED`, default off — a no-op on the dev DB today).

## Acceptance

- With the flag **off** (the SOC-G2 default) BOTH the attention pass and the
  failure reconciler are no-ops against REAL pending work — nothing derived,
  no wake, no finalize; the seeded intent stays `pending`.
- A committed forum event yields a durable attention group + **one**
  `scheduled` wake for the reply target (the author never self-notifies), and
  a recommit of the same event dedupes (unique outbox key) with no second
  wake.
- The EXISTING T3.6 scheduler consumes those `scheduled` wakes into queued
  activations (frozen `profile_version_id` present) — 0 model calls across
  the producer→consumer round.
- A `passive_only` event (reaction / ballot vote) creates **zero** inference
  wakes but still delivers a passive notification (the §7.3 MUST).
- A due exploration checkpoint in a running session creates exactly one
  exploration wake and advances `next_due`; with no session it is an empty
  check (advance, no wake/activation/session).
- The §7.3 per-thread window breaker defers the 7th thread activation
  (projected-total: existing 6 → projected 7 → block) and allows the 6th.
- An exhausted session is finalized as `failed` with the PERSISTENT `failure`
  renewal hold (no restart loop); a fresh session is untouched.
- `research`/`debate` lifecycle UNCHANGED (full suite green, no regressions).

## GATE

- **ruff (canonical, backend/):** `uv run ruff check` → All checks passed;
  `uv run ruff format --check` → already formatted (touched files).
- **mypy (canonical, backend/):** `uv run mypy` → Success: no issues in
  **101** source files (100 + the new `runtime/social_scheduler.py`).
- **Full canonical suite (dev DB 127.0.0.1:5435, `soc1`):** `uv run pytest` →
  **2215 passed / 18 deselected** (baseline 2182 + 22 `test_forum_attention.py`
  + 11 `test_forum_soc5.py`) in ~169s. No regressions.
- **SOC-5 unit gate** (`tests/unit/test_forum_attention.py`): 22/22 — §7.1
  priority order + ranks, coalesce group key, §7.2 eligibility, §7.3 breakers
  (projected-total), exploration math.
- **SOC-5 integration gate** (`tests/integration/test_forum_soc5.py`): 11/11
  against the live dev DB with **0 model calls** (the whole slice is
  mode-gated and model-free per §7.2 "it does not invoke models").

Verdict: **PASS** — the demand-driven attention/scheduler (SOC 7.1–7.3) +
the `commit_failure` live caller verified on the dev DB without :8090.
Mode stays `mode_not_enabled` until SOC-G2 (machinery behind
`AGORA_SOC_FORUM_ENABLED`, default off).
