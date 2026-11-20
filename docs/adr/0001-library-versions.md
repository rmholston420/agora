# ADR 0001: Library versions and installed integration compatibility

**Date:** 2026-11-20
**Status:** Accepted
**Deciders:** hermes (inspection), operator (sign-off at P0 gate)

## Context
Spec §20.5 (T0.5): record **actual installed versions and signatures** for DBOS
decorators, retries/predicates, queue limits, workflow ID reuse, enqueue,
cancellation/preemption, recovery, versioning; Pydantic AI provider/model/output
markers, request interception, retry disabling, usage; Hermes context precedence;
OpenHands skill loading. No assumed API signatures. A capability report is
invalidated by material endpoint/model/schema/parser changes.

## Installed versions (2026-11-20, `uv run python -c "import importlib.metadata"`; pnpm 12.21.0 frontend)

| Package | Version |
|---|---|
| dbos | 3.6.0 |
| pydantic-ai-slim | 2.71.0 (imports as `pydantic_ai`) |
| fastapi | 0.165.0 |
| sqlalchemy | 2.1.9 |
| asyncpg | 0.32.0 |
| alembic | 1.20.1 |
| openai | 3.57.0 |
| opentelemetry-sdk / exporter-otlp | 1.45.2 |
| vite | 8.3.8 |
| vitest | 5.1.1 |
| @vitejs/plugin-react | 6.3.0 |
| typescript | 5.6.3 |

## DBOS 3.6.0 — actual signatures (inspected via `inspect.signature`)

- **Decorators are CLASS methods on `DBOS`**, not module-level functions:
  `DBOS.workflow(...)`, `DBOS.step(...)`, `DBOS.scheduler(...)` (top-level `dbos`
  module exposes only `DBOS, DBOSClient, DBOSConfig, Queue, EnqueueOptions,
  WorkflowIDReusePolicy, DuplicationPolicy, StepInfo, ...` — there is NO
  top-level `@dbos.workflow` in 3.x; 1.x code samples from the web are wrong).
- **Step options**: `StepOptions` exists (top-level export); `StepInfo` is a
  TypedDict (not a dataclass) describing executed steps.
- **Queue limits**: `Queue(name, concurrency, limiter, worker_concurrency,
  global_concurrency, partition_concurrency, partition_worker_concurrency,
  partition_limiter)` — concurrency is per-queue plus global/partition knobs.
- **Workflow ID reuse**: `WorkflowIDReusePolicy` is a `Literal['return-existing','reject']`
  type (not an enum); applied via `SetWorkflowID`/`EnqueueOptions`.
- **Duplication policy**: `DuplicationPolicy` is `Literal['reject','return-existing']`.
- **Enqueue**: `DBOS.enqueue_workflow_with_options(options, args, kwargs)`
  (+ async twin); `options: EnqueueOptions`.
- **Cancellation/preemption**: `DBOS.cancel_workflow(workflow_id,
  cancel_children, shard_key)` (+ `_async`). Also `delete_workflow(s)`,
  `cancel_workflows`, `fork_workflow`, `assumed_role`/`authenticated_user`
  context readers.
- **Recovery/versioning**: `DBOS.application_version`, `run_dbos_database_migrations`
  (top-level), `WorkflowStatus`/`WorkflowStatusString` for state queries.

## Pydantic AI 2.71.0 — actual surface

- `Agent(model, output_type, instructions, system_prompt, deps_type, name,
  description, model_settings, retries, validation_context, tools, toolsets,
  defer_model_check, end_strategy, metadata, tool_timeout, max_concurrency)`.
- **Retry disabling**: `retries` param on Agent (set `retries=Retries(0)` at call
  site / model_settings); `tool_timeout` per-tool.
- **OpenAI-compatible providers** (for llama.cpp :8090):
  `pydantic_ai.models.OpenAIChatCompatibleProvider` (and
  `OpenAIResponsesCompatibleProvider`) — NOTE: NOT importable from
  `pydantic_ai.models.openai` subpackage in 2.71 (ImportError verified); use the
  top-level `pydantic_ai.models` path.
- **Usage**: via `ModelResponse.usage` on run results (`RequestUsage` —
  input/output token counts).
- Output validation via `output_type` (Pydantic model); schema-invalid output is
  reported through result exceptions, not silent.

## Hermes context precedence (T0.5, inspected 2026-11-20)

Hermes resolves instructions by proximity: `AGENTS.md` in a directory (or ancestor)
is injected for files under that directory; the root `AGENTS.md` is the
project-level authority. Spec §3.2 is satisfied: canonical files are
`AGENTS.md` (root), `backend/AGENTS.md`, `frontend/AGENTS.md`, plus the two
skills under `.agents/skills/`. No `CLAUDE.md`/`.cursorrules`/`.hermes.md`
exist in the repo (checked by `make verify-spec` check 2; the scan prunes
`.venv` because pydantic_ai ships a `CLAUDE.md` in site-packages).

## OpenHands skill loading (T0.5)

Operator approved direct Hermes implementation for this build (recorded in
STATUS 2026-11-20); OpenHands is the fallback implementer. The two skills
(`agora-verify`, `agora-handoff`) sit at the canonical §3.2 paths with valid
frontmatter (verified by `make verify-spec` checks 1/5). If OH is ever
dispatched, it loads the same files — no project-specific OH configuration
exists or is required.

## Inspection commands (reproducible)

```bash
cd backend && uv run python -c "import importlib.metadata as md; print(md.version('dbos'))"
uv run python -c "import inspect; from dbos import DBOS, Queue; print(list(inspect.signature(Queue).parameters))"
uv run python -c "from dbos import WorkflowIDReusePolicy; from typing import get_args; print(get_args(WorkflowIDReusePolicy))"
uv run python -c "import inspect; from pydantic_ai import Agent; print(list(inspect.signature(Agent.__init__).parameters))"
cd frontend && pnpm list --depth 0
```

## Spot-checks (3 independent)

1. `DBOS.step`/`DBOS.workflow` exist as class attrs and are absent from module
   top-level — confirmed by `dir(dbos)` and `dir(DBOS)` in one process (above).
2. `WorkflowIDReusePolicy` args `('return-existing','reject')` and
   `DuplicationPolicy` args `('reject','return-existing')` — confirmed by
   `typing.get_args` in a second independent interpreter invocation.
3. `pydantic_ai.models.openai` subpackage raises ImportError for
   `OpenAIChatCompatibleProvider` while `pydantic_ai.models` exports it —
   confirmed by both import attempts in separate processes.

## Consequences / invalidation triggers
- Any DBOS minor upgrade that moves `workflow`/`step` back to module level, or
  changes `Queue`/`EnqueueOptions` signatures, invalidates this ADR (re-run T3.5).
- Pydantic AI provider-module moves (the `models.openai` import) must be re-checked
  on every upgrade before T7.x live work.
- Operator rule (2026-11-20): newest stable versions are the default; this ADR
  was produced against pnpm 12.21.0 / vite 8.3.8 / vitest 5.1.1 after an earlier
  pnpm-9 fallback was superseded per that rule.
