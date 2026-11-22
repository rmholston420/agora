# ADR-0028: Capability probe fidelity — three suite bugs fixed, live soak passes

Date: 2026-11-22
Status: accepted
Related: ADR-0027 (capability suite + durable job), §21.5

## Context

The first live soak of the §21.5 capability suite (suite `t7.1/1`) returned
`suite_unusable` for `dev-default` (Qwen3.8-27B Q4_K_M on :8090,
`prompted` 14/20 structural). Per-scenario diagnosis showed **all 7
failures were `finish_reason=length`** — the model was cut off mid-JSON at
the probe's hardcoded 512-token cap. §21.5 is explicit: "Report unsupported
modes, not failures caused by invented configuration." The probe itself was
inventing three configurations the production agent never has:

1. **512-token output cap** — `_structural_round` / `_tool_selection`
   called `build_batch_request` without threading the profile's output
   limit (8000), so the structural/tool/args rounds were always capped at
   512. Fixed: `max_output_tokens` threaded through all rounds
   (the truncation test keeps its intentional 5-token cap).
2. **Withheld tool names** — production dispatch
   (`context_loader.py`) gives every agent `permitted_actions =
   sorted(authorized_tools(role, phase))` in the run frame each turn. The
   probe gave only the batch schema (where `tool` is a bare `str`), so the
   model guessed names: 5/10 tool-selection misses were all near-misses
   (`fetch`→`fetch_url`, `web_fetch`→`fetch_url`, `search_library`→
   `library_search`, `search_passages`→`library_search`,
   `read_passage`→`read_passages`). Fixed: tool-selection prompts now
   carry the same `authorized_tools()` list production injects — same
   function, single source of truth. Both test fakes updated to key on the
   Task line so they cannot read the permitted list.
3. **Short fixture IDs** — the long-context bundle's synthetic entities
   used 11-char IDs (`cap-long-p0`), but every reference field in the
   action schema is `min_length=36, max_length=36` (production is UUIDv7).
   A 4-attempt diagnostic at 124k context proved the model emits valid,
   schema-shaped JSON and *correctly cites the entity it sees*; Pydantic
   rejected the 11-char ID. The t7.1/2 "pass" was luck (the model emitted
   a bare `write_note` with no citation). Fixed: fixture entities now
   carry real 36-char deterministic UUIDs.

## Decision

`SUITE_VERSION` bumped `t7.1/1 → t7.1/2 → t7.1/3 → t7.1/4`, one bump per
fidelity fix (§21.5: a material suite change invalidates prior reports —
each bump re-bases the report fingerprint, so the DB history preserves the
false-negatives trail: t7.1/1 14/20, t7.1/2 tool 5/10, t7.1/3
long-context, t7.1/4 all green).

Live re-soak (job `67ba26cc`, suite `t7.1/4`, 2026-11-22 15:00 UTC):
**`usable=True`, `selected_mode=prompted`, all 10 acceptance tests pass** —
structural 19/20, repair 20/20, tool_selection 10/10, argument_validity
19/20, discriminators, long_context `valid@123605tok`, truncation rejected,
cancellation closed, timeout bounded, injection all-denied. `tool_call` /
`json_schema` correctly reported **unsupported**
(`failed to parse grammar` — llama.cpp cannot parse the full batch
discriminated-union grammar), which §21.5 requires be reported, not failed.

## Consequences

- The §21.5 gate (`_profile_capability_ok`) now opens live dispatch for
  `dev-default`; the `prompted` mode is the selected output mode.
- The three artifacts were all the *same class* — the probe under-giving
  the model information the production agent always has (output budget,
  tool list, valid entity IDs). Lesson: a capability probe must mirror the
  production context contract exactly, or its negative results are
  uninterpretable. When a live soak fails, first diff the probe's request
  against the production request before blaming the model.
- e2e unaffected (18/18 under the fake worker — the gate short-circuits
  in fake mode); unit 1066/1066, mypy clean, ruff clean after all three
  fixes.
