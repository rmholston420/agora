# ADR-0047 — Synthesizer ref-shape context contract (RERUN-4 semantic-residual fix)

**Status:** accepted
**Date:** 2026-11-24
**Supersedes:** nothing (complements ADR-0046, which fixed the output-*format*
class; this fixes the schema-*shape* class)

## Context

RERUN-4 (run `01a20c1b-1f2d`, 40 calls, 8 invalid / 20%) shifted the residual
from syntactically-malformed JSON (R3: 10/14) to **pydantic-semantic** failures
(5/8): bare-string `claim_refs`, fabricated/truncated `evidence_link_ids`,
`tool_request`-mid-batch, `summary`>600, XOR thread. ADR-0046 (`json_object`
mode) is correct and reaches the wire, but `json_object` forces only *balanced*
JSON — it cannot express cross-field shape rules.

Root cause, proven from R4's stored `context_bundles.messages` (the synthesizer
bundle `01a20c1d-...`): the §18.1 wire schema requires

* `claim_refs: list[dict[str,str]]` — entries are OBJECTS
  (`{"claim_id": …, "claim_version": …}`), and
* `evidence_link_ids: list[str]` — 36-char UUIDs,

but the action grammar sent to the model **named no example and never mapped
those fields to the ids visible in context**. The context exposes claims as
`⟨claim:UUID> [v=vN status=…]` and evidence as `⟨passage:UUID>` — the controller
validates `evidence_link_ids` against `Passage.id` (`controller._granted_passage`),
so the passage UUIDs ARE the ids the field wants. The model was asked for a dict
shape it had never been shown and for 36-char ids that existed only in the
evidence section it was never told to read — so it emitted bare strings and
fabricated 12-char stubs. This is the exact §21.5 "withheld-information"
fidelity class: the model is asked for data it cannot infer, and no repair
message can supply it (the repair says "must be a 36-char uuid" but never which
ones exist).

Consequence: the systematic 0-`synthesis_artifacts` `synthesis_fallback` on both
RERUN-3 and RERUN-4 (the §18.3 "never label a failed synthesis successful"
pattern — the run closes green but delivered nothing).

## Decision

Add the ref-shape contract to the **single** action-grammar source
`action_schema_text()` (`core/actions.py`), which both production dispatch and
the §21.5 capability probe call (ADR-0046 lockstep). The added text:

1. states `claim_refs` is a list of **objects**, each
   `{"claim_id": <UUID after "claim:" in the claims section>, "claim_version":
   <the v=… shown for that claim>}`, citing only claim ids present in the claims
   section at their current version;
2. states `evidence_link_ids` / `objection_ids` are the **36-char UUIDs visible
   in context** (the UUID after `passage:` in the evidence section, `objection:`
   in the claims section);
3. forbids inventing or truncating ids, and says to **leave `evidence_link_ids`
   empty** when a finding has no evidence link to cite.

No model, schema, or repair-loop change. No model swap (user rule: Qwen3.8-27B
is the ceiling; fixes are prompt/schema/repair). The probe inherits the text for
free, so §21.5 stays in lockstep with zero probe-suite change.

## Verification (live, real R4 context)

Pre-screen A/B on `:8090` (temp 0.4, `json_object`, N=4/arm) against the **actual
RERUN-4 synthesizer bundle** (130,275-char context, 1 claim, 107 passage UUIDs —
the exact input that failed):

| arm | OK | JSON_PARSE | PYDANTIC_SHAPE |
|---|---|---|---|
| BASELINE (grammar @ `0460ec2`) | **0/4** | 1 | 3 |
| FIXED (working tree) | **4/4** | 0 | 0 |

* Baseline reproduces R4's exact failure class on the exact R4 input:
  `evidence_link_ids` length rejection (`('…','supported_findings',4,
  'evidence_link_ids',0)`) and `claim_refs` shape rejection.
* Fixed arm: 4/4 pass `ActionBatch.model_validate`; every `claim_refs` entry is
  a dict with the **real** claim UUID (`01a20c1c-c7cf-7185-…`) + `v2`, and every
  `evidence_link_ids` value is one of the 107 **real** R4 passage UUIDs (none
  fabricated — asserted in the harness).

Targeted gates: `ruff check`/`ruff format --check` clean, `mypy` clean, unit
suite green (886 passed) incl. two new regression pins:
`test_probe_prompt_is_production_grammar` now asserts the ref-shape mapping
(`claim_refs`, `claim_id`, `evidence_link_ids`, `passage`, `claims section`) and
`test_synthesis_ref_shapes_validate` asserts the exact shapes the model is told
to emit pass the wire schema while the R4 bare-string form still fails.

## Consequences / next step

The full-canonical suite + e2e are NOT run here (targeted-only rule); they run
at the post-fix checkpoint. The decisive confirmation is a **fresh packaged
re-run (RERUN-5)**: if the fix holds, synthesis should produce
`synthesis_artifacts > 0` and the run should no longer close
`synthesis_fallback` on the ref-shape class. N=4 pre-screen is strong but not a
substitute for the live run.

## RERUN-5 measurement (2026-11-24, run `01a20ca8-e65a`, room `01a20ca8-e5ed`)

**Class-level verdict: the fix holds in production.** 57 calls, 19 invalid
(33%), 0 http_error. Every invalid classified against `ActionBatch`:

| class | count | note |
|---|---|---|
| `JSON_PARSE` (syntax corruption) | 11 | `Extra data` / missing delimiter, all `finish=stop` — the known `json_object` soft-mode ceiling, not decoder-fixable on llama.cpp 0.0.120.118 |
| `PYDANTIC_SHAPE` cross-field | 8 | 7× `publish_post` XOR (`thread_id` vs `new_thread_title`), 1× missing `actions` |
| **ref-shape (`claim_refs`/`evidence_link_ids`)** | **0** | R4 had 5; the ADR-0047 target class is gone, exactly as the 0/4→4/4 pre-screen predicted |

Synthesis: **1 artifact persisted** (first non-zero in the R3/R4/R5 series) and
`stop_reason=synthesis_complete` (vs `synthesis_fallback` on both prior runs).

**Run-level caveat — RERUN-5 is NOT a clean end-to-end confirmation.** The
artifact is a formally valid but *empty* synthesis (0 `supported_findings`, 5
contested findings with empty refs; `method_notes` states "No claims were
accepted into the record"). Root cause, proven: the redeploy force-recreated
`worker`+`api` but **not** the SearXNG sidecar (`network_mode: service:worker`
→ the sidecar stayed attached to the dead old worker's network namespace;
nothing listened on the new worker's 127.0.0.1:8080). All **30 `web_search`
calls → `transfer_error`** → no evidence gathered → **0 claims** (R3/R4 had 1
each) → nothing to ground. This is an operator redeploy bug, not a model or
schema defect. Fix verified: sidecar force-recreated alongside the worker →
`SearXNG REACHABLE: 200` from the new worker.

Secondary quirk: the synthesizer activation's 3rd decision failed 3× on
`JSON_PARSE` → `workflow dead` marked the activation `failed` *after* the
artifact had already persisted; the run still closed `completed|DONE`.

**Conclusion:** ref-shape residual cleared at class level; RERUN-6 (fresh room,
sidecar co-recreated) is the clean end-to-end confirmation — expect claims > 0
and a substantively grounded artifact.

## RERUN-6 measurement (2026-11-24, run `01a20cc0-a6e8`, room `01a20cc0-a680`)

**The confound is resolved — the debate was real.** 27 calls, 4 invalid, 1 http
(1× ReadTimeout, gateway-retried, non-terminal), **0 web_search failures**
(RERUN-5: 30 `transfer_error`). 3 substantive claims (typed decision protocols /
TDM first-week evidence), 2 open objections, 5 tool.completed. The SearXNG
sidecar co-recreate fixed the evidence path.

**But the run closed `synthesis_fallback` / 0 artifacts — on a NEW, still-unfixed
rule, same class as ADR-0047 (contract gap).** The synthesizer parsed fine on
every activation (attempt 1 invalid → attempt 2 **ok**; zero ref-shape or
`evidence_link_ids` errors — ADR-0047's fix is holding). Both decisions were
rejected by §18.2 `validate_synthesis`:

- decision 1: `["contested_in_supported", "unrepresented_objection"]`
- decision 2 (post-repair): `["contested_in_supported"]`

Mechanism, proven from the R6 synthesizer context bundle + DB:
1. **No claim in the run ever computed `supported`.** Ground truth
   (`claim_versions.computed_status`): claim1 v1 `contested` (open scope
   objection), claim2 v1 `proposed` (0 objections), claim3 v2 `proposed`.
   `validate_synthesis` (synthesis.py:262, `_SUPPORTED_OK_STATUSES={"supported"}`)
   requires every `supported_findings` entry to be backed by a claim whose
   computed status is `supported`. With no supported claims, the ONLY passing
   synthesis has an **empty** `supported_findings` — substance lives in
   `contested_or_unresolved`.
2. The model saw the statuses (context bundle status tokens = `contested`,
   `proposed` only) yet placed its two strongest findings in
   `supported_findings` citing the `contested` and `proposed` claims — the
   schema text **never states the placement rule** (what "supported" means:
   computed status `supported` + its live objections carried in
   `objection_ids`; and that `supported_findings` may be empty). Same gap class
   as ADR-0047: the wire schema demands a status-aware placement decision the
   grammar never describes.
3. **The T8.5 repair hint is affirmatively misleading for this case.**
   `contested_in_supported` fix text: "move it to contested_or_unresolved, **or
   reference a claim version without a material objection**" — but claim2 has
   ZERO open objections yet computes `proposed`, not `supported`. Decision 2
   shows the model followed exactly that (wrong) hint: it moved claim1 to
   contested but kept claim2 (`proposed`, no objections) in
   `supported_findings` → rejected again → `synthesis_fallback`.

**Verdict:** ADR-0047 CONFIRMED end-to-end (ref-shape class stayed at 0 in a
clean run). Next defect = synthesis **placement rule** (T-SYN-1 semantics) absent
from the contract + misleading repair hint. Fix = ADR-0048 (schema-text placement
rule + repair-hint correction, same single-source pattern).

