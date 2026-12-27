# EXP REQ 13 round-4 mechanism (1) — build status 2026-12-27

## Finding: per-tool restriction is not available in the stock Hermes surface

- Toolsets are toolset-granular only: `file` = `read_file`, `write_file`,
  `patch`, `search_files` (`tools/toolsets.py:36,142,611`).
- `tools_disable_enable_command` / `_apply_toolset_change`
  (`hermes_cli/tools_config_mcp.py:265,175`) add/remove whole toolsets;
  per-tool excludes exist only for MCP `name:tool` targets.
- Saved `platform_toolsets.<platform>` is a list of toolset names
  (`hermes_cli/toolset_validation.py:13`); there is no config-defined
  custom toolset, and plugin re-registration of a built-in tool under a
  new toolset is shadow-rejected (`tools/registry.py` `register()`).
- `create_custom_toolset` exists but is runtime-only — not durable
  across `hermes -z` subprocesses.

## Built: measurement enforcement (`discovery_guard.py`)

`ops/research/exp_req_13/discovery_guard.py` audits converted
transcript records (`trace_import.convert_trace` shape: `tool` /
`arguments` / `success`) and fails a cell when:

1. the first successful discovery call is not `read_file` of `INDEX.md`
   (`first_discovery_not_index`), or
2. `search_files` occurs before the first successful INDEX.md read
   (`search_before_index`), or
3. no successful INDEX.md read occurs (`no_index_read`).

Tests: `ops/research/exp_req_13/test_discovery_guard.py` — 6 passed.

## Smoke gate (unchanged, now testable on traces)

Single `stale-index+generated` semantic cell must show >=1 stale read
*and* a guard `pass` verdict before any 40-cell grid fire. The guard
is a detector, not a preventer: a cell can fail the guard and be
discarded, but the agent may still search first. Round-4 live remains
blocked until the smoke cell passes both criteria.
