# EXP REQ 13 — real harness blocked on tool-trace access (2026-12-24)

**UNBLOCKED 2026-12-24 (later).** `hermes sessions export --format trace
--session-id <id> <out.jsonl>` exports the full session as JSONL with
`tool_use`/`tool_result` blocks (verified: 48 tool_use blocks in a real
export). `ops/research/exp_req_13/trace_import.py` converts that trace to
the transcript records `capture.import_transcript` classifies (success
from explicit non-zero exit markers only; `stale` never inferred).
30 tests pass in `exp_req_13/`. Live path: run harness → export trace →
`convert_trace` → `burn_driver --live --harness-cmd ...`. A live burn is
still NOT RUN (no harness run yet), but the trace-source blocker is closed.

Original blocker note (superseded):

`burn_driver --live` needs `--harness-cmd <task_file> <transcript_path>`
emitting JSONL tool-call records (`harness_contract.py`). The only
in-tree harness is the no-model `reference_harness` shim.

A real adapter was scoped against `hermes -p coder -z`: the
one-shot CLI emits plain text plus an optional `--usage-file`
only. There is no JSON tool-log mode, and session tool calls are
not recoverable from the CLI's output. Parsing `agent.log` was
rejected: entries are interleaved, session correlation is
unverified, and `stale` must be harness-asserted — log scraping
would fabricate the navigation evidence #13 exists to measure.

Unblock requires one of: (a) a Hermes CLI flag/session store that
exports per-session tool calls as JSONL, or (b) a harness that
drives the agent through a tool-instrumented path (e.g. the
agent-server / gateway trace) rather than `-z`. Until then #13
stays NOT RUN; no transcript will be synthesized.
