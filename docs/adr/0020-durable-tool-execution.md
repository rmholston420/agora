# ADR-0020: Durable tool execution — registry, budget, gate, denial

Date: 2026-11-21
Status: accepted
Task: T5.5 (spec §9.1, §11.1, §11.5, §12.1)

## Context

T5.1–T5.4 shipped the tool MECHANISMS: hardened transport (T5.1), evidence
extraction + passages (T5.2), search providers (T5.3), and the
access-filtered library read side (T5.4). None of them could be CALLED by an
agent. The worker loop (`runtime/workflow.py`) still treated a `tool_request`
action as a terminal break, and the controller had no denial path for a
policy-rejected tool (§11.5 requires a tool DENIAL to be its own durable
record, not a generic action rejection).

§9.1 requires the loop to "execute and persist result; **continue**" — a tool
feeds the next decision, it does not end the activation. §12.1 pins the
registry (four tools, typed args, a cap of 4 per activation). §11.1 pins a
dedicated **tool gate** (2 slots, separate from the inference gate). §11.5
pins budget reservations as unique per logical operation, and that a denied
tool is recorded but NOT counted against the executed-call budget.

ADR-0019's closing line — "authorization composition arrives in T5.5" — is
the seam this decision closes: the tool layer that wraps the T5.1–T5.4
mechanisms with budget, gate, policy recheck, and idempotent persistence.

## Decision

1. **Typed registry (`core/tools.py`, NEW).** Four tools — `web_search`,
   `web_fetch`, `library_search`, `read_passages` — each with a typed args
   Pydantic model (`WebSearchArgs`, `FetchUrlArgs`, `LibrarySearchArgs`,
   `ReadPassagesArgs`). A `parse_tool(tool, args)` entry point returns either
   a parsed model or a typed `validation_error` (unknown tool / bad args), so
   malformed args are a durable typed FAILURE, never a crash (§12.1).
   `TOOL_CAP_PER_ACTIVATION = 4`.

2. **Executor (`services/tool_exec.py`, NEW).** `ToolExecutor` composes the
   T5.1–T5.4 services: `web_search` → `build_search_provider`, `web_fetch` →
   `HardenedFetcher` + `evidence.record_fetch_result`, `library_search` /
   `read_passages` → `services/library.py`. Every tool returns a typed
   `ToolExecResult` (`ok` + payload | `failed` + machine `code` | `denied` +
   reason) — the executor never raises domain errors; the runner persists
   the typed outcome. `fetch_url` is deliberately a "network disabled" typed
   denial when the transport is fake (`AGORA_MODEL_FAKE`), the hermetic MVP.

3. **Durable step (`runtime/tools.py`, NEW).** `execute_tool_step` is the DBOS
   step. Per-call flow: read activation state → **reuse a completed outcome**
   (crash-recovery safe: a re-run returns the durable row, never re-executes
   the side effects) → **T-INJ-1 defense-in-depth policy recheck** (a passage
   or search result can never change authorization — the decision is
   re-checked against the current role/phase, so a stale batch cannot smuggle
   a tool through) → caps (4/activation + run `max_tool_calls` budget) →
   **budget reservation** (unique per logical operation) → **tool gate**
   (2 slots) → `_run_tool` (fetch via `asyncio.to_thread`, transport is
   synchronous raw-socket) → one transaction: `ToolCall` row + budget settle
   + `tool.completed` / `tool.failed` event. A denied call persists a denied
   `ToolCall` + `tool.denied` event and consumes NO budget (§11.5).

4. **Tool gate is separate (`runtime/gate.py`, MODIFIED).** `InferenceGate`
   now accepts `slots: int | None = None` (default from settings). The
   worker holds TWO gates: `self._gate` (inference) and `self._tool_gate`
   (`tool_gate_for(settings)` → a dedicated 2-slot gate, §11.1). Tool work
   cannot starve inference slots and vice-versa.

5. **Controller denial path (`services/controller.py`, MODIFIED).**
   `execute_batch` routes a `tool_request` whose policy decision is
   `tool_not_authorized` to `_record_tool_denial` (NOT `_record_rejection`):
   a durable denied `ToolCall` row + `tool.denied` event, recorded separately
   from executed-call counters. The **machine reason**
   (`tool_not_authorized`) is the stable denial code on the row and in the
   event payload; the human `message` stays server-side only and is never the
   machine-reason field (§8.4/§11.5).

6. **Event persistence (`services/mutations.py`, MODIFIED).**
   `record_tool_event` mirrors `record_context_built`: one event insert +
   `room.last_seq` increment + `pg_notify`, with an OPTIONAL companion
   `budget.warning` event on a SEPARATE `room_seq` (reusing the primary seq
   violates `uq_event_room_seq`). `pg_notify` announces the HIGHEST seq. A
   §7.2 idempotency check (existing `EffectReceipt` by `effect_key` → return
   the original receipt, `replayed=True`) makes a re-invocation (DBOS replay /
   a repeated denial) return the original instead of a duplicate.

7. **Unique reservation (`db/models.py` + migration `f4a1c2d3e5b6`).**
   `BudgetReservation` gains `UniqueConstraint(logical_operation)` so a
   reservation is unique per logical operation (§11.5); a crash-replayed step
   cannot double-reserve.

8. **Loop continues (`runtime/workflow.py`, MODIFIED).** A `tool_request`
   action calls `execute_tool_step` then **continues** (was `break`) — §9.1.
   `commit_batch_step` model-dumps the `ToolRequest` across the DBOS step
   boundary, so the loop reads `tr["tool"]` / `tr.get("args")` (a plain
   dict, not a Pydantic model).

9. **Worker wiring (`runtime/worker.py`, MODIFIED).** `_tool_gate` built in
   `__init__`, passed to `_wf.configure`, closed in `stop()`.

## Consequences

- The full agent tool loop is now live end-to-end: decision → authorize →
  budget → gate → execute (T5.1–T5.4 mechanisms) → persist → feed next
  decision. The MVP stays hermetic (fake mode: `web_fetch` denies "network
  disabled"; `web_search` uses the deterministic fake provider).
- Crash recovery is proven: a re-invoked `execute_tool_step` returns the
  durable outcome (reuse path carries the failure `code` so a replay reports
  the same machine reason), never re-executing transport side effects.
- `fetch_url` dedups on the REQUESTED canonical URL (not the redirect target)
  so the evidence layer is idempotent across crash replay.
- The two gate instances are independent; `stop()` closes the tool gate in
  addition to the inference gate.

## Tests (all live, no mocks)

`tests/integration/test_tools_t55.py` (6 tests):
1. `test_tool_execute_persist_continue` — a `web_search` request persists a
   completed `ToolCall` + `tool.completed` event and the loop continues.
2. `test_budget_cap_overflow_is_durable_failure` — over the 4/activation cap
   → durable `failed` row + `budget_exhausted`, no row past the cap.
3. `test_malformed_tool_args_typed_failure` — bad args → durable typed
   `validation_error`, no crash.
4. `test_policy_denial_denied_row_not_counted` — a role/phase-unauthorized
   tool → denied `ToolCall` (`tool_not_authorized`) + `tool.denied` event,
   NOT counted against executed budget, idempotent on replay.
5. `test_seam_recheck_denies_undelegated_tool` — T-INJ-1: a tool that a prior
   batch authorized but the CURRENT role/phase does not is denied at the seam.
6. `test_fetch_url_persists_version_and_reuses` — live transport fetch over a
   real local HTTP server (dual-stack; `localhost` resolves to `::1` first)
   → evidence version + passages persisted, a second fetch of the same URL is
   a `duplicate` reusing the same `source_version_id`.
