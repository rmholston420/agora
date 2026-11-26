# SOC-5 Handoff — attention / scheduler (demand-driven wake loop)

**Commit:** branch `task/SOC-5-attention-scheduler`, merged to `main`.
**Gate:** ADR-0061 §8 SOC-5 row ("attention scheduling (demand-driven, cheap
eligibility before inference, causal circuit breakers)") + §9 / D8. Dev-DB
integration + unit — **no migration, no :8090** (the whole slice is
mode-gated and model-free per §7.2 "it does not invoke models").

**Files:**
- `backend/src/agora/core/social.py` (MODIFIED, pure): `ATTENTION_PRIORITY_ORDER`,
  `attention_wake_priority`, `attention_group_key`, `attention_eligible`,
  `causal_breaker_block`, `exploration_due`.
- `backend/src/agora/runtime/social_scheduler.py` (NEW, ~800):
  `SocialAttentionScheduler` (the §7.2 tick), `ForumFailureReconciler`
  (the `commit_failure` live caller), `AttentionReport` / `FailureReport`,
  `session_policy` helper, `emit_attention_intent`.
- `backend/src/agora/runtime/worker.py` (MODIFIED): constructs both passes and
  runs them BEFORE the T3.6 `scheduler.run_once()`.
- `backend/tests/unit/test_forum_attention.py` (NEW, 251 / 22 tests).
- `backend/tests/integration/test_forum_soc5.py` (NEW, 11 tests, dev DB, 0
  model calls).

## What exists now (SOC-5 surface)

**Pure decision helpers** — `core/social.py`:
- `ATTENTION_PRIORITY_ORDER` (8 reasons) + `attention_wake_priority(reason)`.
- `attention_group_key(thread_id, proposal_id, reason)` — coalesce key.
- `attention_eligible(...)` — §7.2 cheap eligibility (room-level, before
  per-agent / inference work).
- `causal_breaker_block(depth, thread_window, caps)` — §7.3 causal breakers
  (depth / per-thread 15-min window / fan-out), **projected-total** semantics
  ("max six" = the 7th is blocked).
- `exploration_due(...)` — §7.2 exploration checkpoint math.

**The demand-driven tick** — `runtime/social_scheduler.py`:
- `SocialAttentionScheduler.run_pass()`: drain due `forum.attention.derive`
  **outbox intents** (at-least-once, deduped by `uq_outbox_dedup`) →
  event→attention derive → §7.1 priority/coalesce → §7.3 breakers → §7.2
  checkpoint advance + exploration → emit `scheduled` wake items. **Reuses
  the T3.6 wake→activation consumer unchanged.**
- Per-thread §7.3 window via the faithful join `Activation →
  WakeItem(owning_activation_id) → Post(causal_root_id) → Post.thread_id`
  (NOT room-scoped — the spec is "max six per thread").
- **§7.3 MUST guard:** `passive_only` intents (reactions / ballot votes)
  create the attention group + a passive notification **only — never an
  inference wake**.
- `session_policy(run)` — None-safe frozen-policy read (`dict[str, Any]`).
- `ForumFailureReconciler.run_pass()` — the live `commit_failure` caller:
  exhausted frozen budget (`research_exhausted` → `tokens`/`wall`/`deadline`)
  → `failed` + PERSISTENT `failure` renewal hold (no restart loop).
  Mode-gated (`disabled=True` when the flag is off).

## Invariants honored

- **Mode-gated no-op until SOC-G2:** with `AGORA_SOC_FORUM_ENABLED` off
  (default) BOTH passes are no-ops — verified against REAL pending work
  (a seeded intent stays `pending`, no wake, no finalize).
- **Reuses the T3.6 consumer unchanged:** SOC-5 is the producer only; it
  creates `scheduled` wakes the existing scheduler consumes. The applier
  registry stays research-only — forum agent **execution** is a separate
  follow-up slice (not SOC-5).
- **§7.2 "does not invoke models":** the whole producer→consumer round is
  0 model calls (integration test asserts `model_calls = 0`).
- **§7.3 MUST (no inference from passive events):** reactions / ballot votes
  never create a `scheduled` wake — passive notification only.
- **§7.3 per-thread window is per-thread, projected-total:** the 7th thread
  activation is deferred; the 6th is allowed.
- **`commit_failure` idempotent + room-locked:** an exhausted session
  finalizes once (persistent `failure` hold); a fresh session is untouched.
- **No migration:** the slice rides the existing `outbox` / `wake_items` /
  `social_attention` / `social_checkpoint` / `social_notification` tables
  (SOC-2 `soc1`). No :8090.

## Tests

`tests/unit/test_forum_attention.py` (22): §7.1 priority order + ranks,
coalesce group key, §7.2 eligibility, §7.3 breakers (projected-total),
exploration math.

`tests/integration/test_forum_soc5.py` (11, dev DB, 0 model calls): (a)
mode-gate no-op against real pending work; (b) committed content → attention
group + one `scheduled` wake (author excluded); (b2) recommit dedupes
(unique outbox key, no second wake); (c) producer→consumer seam (T3.6
consumes the wakes into queued activations with a frozen `profile_version_id`,
`model_calls = 0`); (d) §7.3 MUST passive-only → zero inference wakes,
notification delivered; (e) exploration checkpoint → one wake + `next_due`
advance, and the empty-check (no session) advances with no
wake/activation/session; (f) thread-window breaker defers the 7th / allows
the 6th; (g) `commit_failure` live caller finalizes an exhausted session as
`failed` + persistent `failure` hold, leaves a fresh session alone.

**Gate:** 22/22 unit; 11/11 integration; full canonical suite recorded in the
task packet; ruff check + format + mypy (**101 files**) clean. No :8090. Dev
DB (podman) only — packaged docker stack untouched.

## Open questions / next (SOC-6+)

- **SOC-6** (hierarchical budget scopes): `resource_budget_scopes` +
  `reservation_allocations`, the §9.2 lock order.
- **Forum agent execution** (the `publish_post`/`cast_ballot`/… appliers +
  dashboard context in `ActionController`) — the follow-up slice needed
  BEFORE SOC-G2 can enable the mode (SOC-5 creates the wakes; execution
  consumes them).
- Mode stays `mode_not_enabled` until **SOC-G2** (`AGORA_SOC_FORUM_ENABLED`,
  default off). The §1.5 SDX addendum remains BLOCKED on SOC-G2 acceptance.
