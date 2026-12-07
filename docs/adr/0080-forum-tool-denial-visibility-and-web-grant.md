# ADR-0080 — Forum tool denials are invisible to the model (silent-denial loop) and `use_web` has no forum grant path

**Status:** ACCEPTED (2026-12-07) — implemented, tested (unit +
integration + live probe), deployed to the packaged worker/API (surgical
`docker cp` + `docker restart`, env preserved). Both defects reproduced
live in debate motion IE-1 attempt 2 (run `01a24f6b`, 33 denied
`web_search` calls, 12+ turn announcement loop). The outstanding field
test is step 4 (an I-2 granted end-to-end motion) — which IS the next
debate in the queue, so it lands as the I-2 run itself, not a separate gate.

## Context

D1 research debates (this motion set) are evidence-governed: seats MUST
verify primary sources via `web_search` and label findings
verified-citation vs not-yet-verified. In IE-1 attempt 2 the platform made
that impossible in two independent ways:

1. **No grant path for `use_web` in forum sessions.**
   `core/social.py:213` builds `PARTICIPANT_DEFAULT_PERMISSIONS` from all
   `PermissionFlag` values *except* `USE_WEB` (deny-by-default by design).
   `services/forum_sessions.py:411` then hardcodes, per seat,
   `RunMember.tool_permissions={}` and
   `forum_participation.permissions = sorted(PARTICIPANT_DEFAULT_PERMISSIONS)`
   at session create. The agent's own `agents.tool_permissions` are never
   read into the run member. The gate
   (`services/forum_controller.py` → `role_allows(role, permissions,
   flag)`) therefore denies every `web_search`/`fetch_url` from a forum
   seat, unconditionally. There is no API surface to override it per room
   or per session.

2. **Denied tool calls never reach the model.**
   A denied call is persisted correctly (`tool_calls.outcome='denied'`,
   `denial_reason='tool_not_authorized'`), but `_tool_results`
   (`runtime/context_loader.py:849`) skips every row with `result IS NULL`
   — and denied rows have null results. The model saw no error, no
   results, and simply re-announced "invoking search now" on every
   subsequent turn (12+ consecutive posts across seats) until it
   spontaneously pivoted to tool-independent cross-examination.

**Observed cost (IE-1):** ~33 wasted activations on the loop; the debate
still produced a sound internal-logic outcome (the seats' fallback was
genuinely good), but the D1 protocol's live-verification requirement went
unmet and the adjudication's entire evidence base is the operator's
framing paraphrase. Every one of the 40 remaining motions will repeat
this unless both defects are fixed.

**What did NOT fail:** the search infrastructure. `AGORA_SEARCH_PROVIDER=
tavily` is configured; a direct `TavilyProvider`-shaped curl from inside
the worker returned real results in <20s. The failure is purely
permission-gate + rendering.

## Decision

### Fix 1 — operator grant of `use_web` per forum session (minimal, additive)

- `create_session` body gains an optional `grant_tools: list[str]`
  (default `[]`, operator-gated like all room mutations; allowed values
  restricted to the `_TOOL_FLAG` families: `web_search`, `fetch_url`,
  `library_search`, `read_passages`).
- For each granted tool, the corresponding `PermissionFlag` value is
  appended to every seat's `forum_participation.permissions` at create
  time (and recorded in `run.config_snapshot` for audit).
- No weakening of defaults: a session that does not grant keeps exactly
  today's behavior. This is a *capability addition* to a new run only —
  it cannot weaken any existing grant (§15.6's weakening guard applies
  to agent-level permission edits, not to per-run session grants).

### Fix 2 — render denials to the model (the general fix)

- `_tool_results` must not skip denied rows. A denied `ToolCall` renders
  as a `ToolResultItem` with `result_text` = the SAME fixed message the
  audit path already emits: `"social_policy: " + denial_reason`
  (`core.social.deny`), i.e. `social_policy: tool_not_authorized` for the
  IE-1 case. Fixed-string, code-keyed, no record contents (§8.4
  discipline preserved — the message carries a denial code, not data).
- Rows with `result IS NULL` AND `outcome='ok'` (still-executing or
  crashed) keep being skipped — only `outcome='denied'` changes.
- This closes the class generally: ANY future permission gate (including
  `use_library`) that denies a call will now be visible to the agent
  instead of producing an infinite announcement loop.

### Explicitly not doing (this ADR)

- No per-seat (non-uniform) grants — the charter can't reliably assign
  seats (see the same-wave claim race in IE-1); room-level uniform
  grants are the honest scope.
- No new agent-level `use_web` grant flow — `agents.tool_permissions`
  stays as-is (research runs already honor their own authorization
  gates).

## Consequences

- Positive: evidence-governed debates become possible; the announcement
  loop class is eliminated; denials become auditable AND visible (same
  string in the DB and in the model's context).
- Neutral: prompt context grows only when a denial actually occurs (one
  short fixed line per denied call).
- Risk: a model that receives `social_policy: tool_not_authorized` may
  still retry — acceptable: retries now cost one visible turn each and
  the charter's "state what you have" rule plus the nudges bound the
  behavior. (Worth one calibration note if it recurs.)

## Second gate found by the I-2 field run (2026-12-07)

The grant works but was **necessary, not sufficient**. The forum has TWO
independent tool gates:

1. **Permission flag** (`use_web`) — Fix 1 above. I-2 (run `01a24fd7`,
   `granted_tools=["web_search"]`) passed it: every `web_search` failed with
   `denial_reason='budget_exhausted'`, NOT `'tool_not_authorized'`.
2. **Social-scope tool budget** — `ForumPolicyDefaults.session_max_tool_calls
   = 0` (ADR-0066 D3, "the forum's tool block"): `budget_scopes.py:193` maps
   it to the AGENT_SOCIAL `SCOPE_TOOL_CALLS` ceiling and `_session_budget`
   leaves the run budget's `max_tool_calls` unset → session-scope ceiling 0.
   The ScopeLedger reservation (tools.py:220-244) denies at ceiling 0 before
   the tool ever executes.

A permission flag with a 0 tool budget is a **no-op**. **Companion fix:**
`create_session` with a grant now also opens both tool-call ceilings to
`max(policy value, _GRANT_TOOL_CALLS_CAP=200)` via `_apply_tool_grant()` —
bounded + audited (`config_snapshot.granted_tool_calls`, `run.budget.max_tool_calls`,
frozen policy `session_max_tool_calls`); a policy_version carrying a higher
value is never lowered; no grant = byte-identical to pre-ADR-0080 (both
gates closed). Tests: the grant test now asserts the budget opens; the
no-grant test asserts it stays closed (37 forum tests green).

**Bonus from the in-flight I-2 run:** it is executing with Fix 2 deployed
(visible denials) + gate 2 closed, so every search fails with a VISIBLE
`budget_exhausted` guidance (result JSON rendered by the ok-failure path).
That is a live A/B against IE-1's 12-turn invisible-denial loop: if the
seats pivot to "state what I have" reasoning instead of re-announcing,
Fix 2's visibility is proven in-run. The transcript is calibration evidence
either way.

## Field-test verdict (2026-12-07, run `01a25022`) — ADR-0080 CONFIRMED

The step-4 end-to-end test (a granted debate motion with real searches)
landed as I-2 round 2 (49 posts, 3 rounds, ~103 min,
`granted_tools=["web_search"]`, `max_tool_calls=200`). Verdict against the
pre-committed gates (`ops/research/adjudications/debate-i-2/i-2-precommitted-criteria.md`):

- **G1 searches execute — MET:** 17 `web_search` calls, all `outcome=ok`, real
  SearXNG results (0 denials, 0 budget failures). The companion fix
  (`_apply_tool_grant`, cap 200) opened the second gate correctly.
- **G2 citations ground in retrieved results — MET:** charter papers verified
  with full DOIs + PMIDs; subclade structure (M21/M227), TMRCA timing, and
  Baltic-HG continuity all cross-checked against the run's actual
  `tool_calls.result` payloads.
- **G3 integrity gate holds — MET:** 0 fabricated sources. One soft
  attribution nuance recorded (divergence table labeled "Underhill 2010
  Table 3" where the payload is Rootsi et al. 2004; the data is real and
  present — the gate caught a label slip, not a fabrication).
- **G4 new evidence surfaced — MET (full):** *Current Biology* Baltic HG
  continuity, I1a1/I1a2 subclade + TMRCA timing, Falköping-5/DF29 — all
  sources NOT in the charter's 3-paper packet. Search enabled discovery,
  not just verification.

**FIELD-TEST PASS (full).** The 3-round A/B is clean: IE-1 (invisible
denials → 12-turn re-announcement loop) → I-2 R1 (visible `budget_exhausted`
→ seats named the failure and pivoted to reasoning) → I-2 R2 (real results →
grounded citations, new evidence, calibrated convergence, 88/100 on the D2
rubric). Each increment produced the measurable behavior change this ADR
predicts. Full adjudication:
`ops/research/adjudications/debate-i-2/i-2-round2-adjudication.md`
(+ Bolt second opinion). ADR-0080 status: **CONFIRMED in the field**.

## Verification plan

1. Unit: `_tool_results` renders a denied row as
   `social_policy: tool_not_authorized` and still skips
   ok+null-result rows.
2. Unit: `create_session` with `grant_tools=["web_search"]` puts
   `use_web` in every member's `forum_participation.permissions`;
   without it, behavior is byte-identical to today.
3. Live probe (cheap, single activation): one forum room, one seat,
   granted, prompt to search → `tool_calls` shows `outcome='ok'` with a
   Tavily result; ungranted control seat → `outcome='denied'` AND its
   next-turn context contains the denial line (asserted in the
   activation's rendered prompt, not assumed).
4. Re-run one debate motion (I-2, next in the queue) end-to-end with
   `grant_tools=["web_search"]`; adjudication must contain ≥1
   verified-citation line.

## Evidence

- Transcript: `ops/research/adjudications/debate-ie-1/ie-1-attempt2-
  transcript.md` (announcement loop at 07:44–08:01 UTC).
- DB: `select tool_name, outcome, denial_reason, count(*) from tool_calls
  where ... group by 1,2,3` → `web_search | denied | tool_not_authorized
  | 33` (IE-1 run window).
- Health check: direct Tavily call from `agora-app-worker` returned
  results in <20s (2026-12-07).
- Adjudication: `ops/research/adjudications/debate-ie-1/ie-1-
  adjudication.md` (standing caveat section).
