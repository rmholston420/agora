# ADR-0043: T8.2 live-run defect fixes (replay, synthesis repair, gate timeout, objection width)

**Status:** ACCEPTED
**Date:** 2026-11-23
**Fixes:** four defects surfaced by the first real-model packaged-stack runs
(01a207d5 "run 3" and 01a207f2 "run 2"), observed live against
`qwen3.8-27b-code @ :8090` (single 192k slot) + real SearXNG. These are
bug fixes to existing normative behavior — no spec boundary is lifted, no new
route/tool/action is added.

## Context

The packaged stack (frozen image, real `:8090`, real SearXNG sidecar) ran the
first end-to-end research runs under the §21.5 capability-gated live dispatch.
Both runs reached a terminal `completed` state, but the activation and model
audit trails showed the run was **degenerate**: a green run state does not
mean the agents worked. Four distinct defects, each independently
fail-closed or fatal, were confirmed against the `activations`, `model_calls`,
and `objections` tables.

### 1. Idempotent REPLAY of `POST /api/rooms/{id}/runs` → 500

`POST /runs` is an async acceptance (202). It stores only an `EffectReceipt`
(§7.2 effect key), NOT a `CommandReceipt`. A client retrying with the SAME
`Idempotency-Key` therefore passes `guard_idempotent` (no command receipt to
find), reaches the `EffectReceipt` pre-check → `replayed=True`, skips
`apply()`, and the old code then read `run_id["id"]` — a closure-local dict
that is only populated *inside* `apply()`. On replay it is empty →
`KeyError: 'id'` → 500. First request works; replay is broken.

### 2. `submit_synthesis` JSON-validity fragility (no repair feedback)

When a model step emits a batch that fails `ActionBatch` validation, the
`AttemptRunner`'s repair loop re-sent an **identical** request (same
messages, same settings) — the model had no signal about *what* was wrong, so
it frequently reproduced the same malformed JSON. Run 3's synthesizer hit this
twice (`invalid_output` ×2, incl. the repair) and the run closed
`partial:true` with **zero** `synthesis_artifacts` / claims. Run 2 showed the
same signature (5 `invalid_output`, 0 artifacts).

### 3. Inference-gate slot-acquire bound hardcoded at 600s

`InferenceGate.acquire()`/`slot()` defaulted to a hardcoded
`DEFAULT_ACQUIRE_TIMEOUT_S = 600.0`. On a single `:8090` slot with two
concurrent activations and slow 27B generations (~180s per completion), a
genuinely queued request can wait well past 600s. Run 2/3 activations died
on the inference-gate timeout (`GateTimeoutError`) mid-generation — a
contention false-positive, not a real hang.

### 4. `objections.requested_resolution` varchar(64) too narrow

The action schema (`ChallengeClaim.requested_resolution`) permits up to
**1000** chars, but the DB column was `String(64)`. A model emitting a
schema-legal ~150-char revision suggestion triggered
`value too long for character varying(64)` → the activation's effect
transaction rolled back → activation `failed` ("workflow dead"). Run 2 showed
**9 activations dead** across phase-generations 4–8. This is a schema/DB
mismatch: the model was explicitly permitted to emit content the DB rejects.

## Decision

### Fix 1 — replay recovery via receipt payload + early return

`POST /runs` now builds a `start_payload: dict[str, str]` that is passed to
the `apply()` closure AND carried on the `MutationRequest` as the receipt
payload. Inside `apply()`, when the run row is created, the run id is mirrored
into `start_payload["run_id"]`. On replay (`result.replayed`), the handler
recovers `run_id` from `start_payload.get("run_id")`; if present it returns
the **current** room/run state immediately (the original 202 acceptance is
replayed faithfully — it does NOT re-dispatch the `frame_accepted` transition,
which would fail on an already-advanced run). If the replay carries no
`run_id` (a pre-existing receipt from before this change), it falls back to
`room.active_run_id`. All three `run_id["id"]` reads are replaced with the
recovered value.

### Fix 2 — informed repair (`repair_feedback`)

`AttemptRunner.__init__` gains an optional
`repair_feedback: Callable[[str], str] | None = None`. On `invalid_output`,
before the next attempt, if the callable is set it is invoked with the raw
error string and the returned feedback is appended as a `{"role": "system"}`
message to `req.messages` (mutated in place, so the next attempt carries it).
`core/policy.py` gains a pure `format_batch_error(raw) -> str | None` that
calls `parse_batch` and, on `ValidationError`, formats up to 8 errors as
`"location: message; location: message"` (returns `None` on success).
`runtime/workflow.py` wires `repair_feedback=format_batch_error` into the
runner, so the model sees the *exact* Pydantic failure locations on repair.

### Fix 3 — configurable gate-acquire timeout

`settings.py` gains
`AGORA_GATE_ACQUIRE_TIMEOUT_S: float = Field(default=3600.0, ge=1.0)` (6× the
old bound). `InferenceGate.__init__` reads it into `self._acquire_timeout_s`
when settings are available; `acquire()`/`slot()` default their `timeout_s`
argument to `None`, meaning "use the configured bound".
`DEFAULT_ACQUIRE_TIMEOUT_S = 600.0` remains as a module constant — a
fallback ONLY for test contexts without a full settings object. The two
production call sites (`runtime/tools.py`, `runtime/workflow.py`) drop the
explicit argument and inherit the configurable default.

### Fix 4 — widen the column to match the schema

`db/models.py`: `Objection.requested_resolution` widened from `String(64)`
to `String(1000)` — matching the action schema's `max_length=1000`. New
migration `p98fix` (down `p97cons`):
`sa.alter_column("objections", "requested_resolution", String(1000),
existing_type=String(64), nullable=True)`, with the reverse in `downgrade()`.
The test schema-head pin advances `p97cons` → `p98fix`.

## Consequences

- **Behavioral, not structural:** no new route, tool, action type, or
  OpenAPI schema. The §16.2 contract (`test_no_off_table_routes`) is
  untouched.
- **Fix 1** makes run-start idempotent-replay return the faithful 202
  acceptance (route `status_code=202` is applied to the replayed dict) instead
  of a 500.
- **Fix 2** can only *add* repair signal — a clean first attempt is unaffected
  (`format_batch_error` returns `None` → no feedback appended).
- **Fix 3** raises the contention headroom from 600s to 3600s; a real hang
  now surfaces at 3600s (still bounded), a queued request under ~1h no longer
  false-fails. The bound remains operator-tunable via env.
- **Fix 4** is a widening `ALTER COLUMN` (non-locking-safe for `TEXT`/`varchar`
  up-size); the dev DB is migrated and pinned. The **packaged** DB (frozen
  image) must be `alembic upgrade head`-ed (or the image rebuilt) to pick up
  `p98fix` — tracked as a post-commit ops step, not a code blocker.
- Run 2 (01a207f2) completed with `stop_reason=synthesis_complete`,
  `phase_generation=9`, **0 `synthesis_artifacts`** and **5 `invalid_output`**
  calls, plus **9 activations dead** across generations 4–8 — a live
  reproduction of defects 2 and 4 and the baseline these fixes target.

## Tests (targeted, no mocks where a real seam exists)

- `tests/unit/test_gate_timeout_t82.py` (4): settings-driven bound read,
  `timeout_s=None` sentinel → configured bound, explicit override honored,
  busy-connection timeout surfaces the configured bound (not the 600 fallback).
- `tests/unit/test_policy.py` (+3): `format_batch_error` on a valid batch
  (None), an invalid type (formatted "location: message" string), and a
  non-dict raw (None, no raise).
- `tests/integration/test_gateway.py` (+3): a capturing `LiveGateway` proves
  the repair attempt receives the injected `system` feedback message; a second
  test proves no feedback is appended when `repair_feedback` is unset (the
  default).
- `tests/integration/test_api.py` (+1): the exact live defect — two
  `POST /runs` with the SAME `Idempotency-Key`; the second returns 202 with
  the SAME run id (replay recovery), not 500.
- `tests/integration/test_objection_width_t82.py` (2, live dev DB `:5435`): a
  1000-char `requested_resolution` INSERT succeeds (the exact schema ceiling)
  and the `character_maximum_length` is 1000 (the `p98fix` migration applied).
- GATE: ruff check + format clean (14 touched/new files), mypy clean (8 src),
  full canonical suite (unit + integration) green as the regression net.
