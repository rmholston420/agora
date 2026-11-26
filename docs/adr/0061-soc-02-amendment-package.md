# ADR-0061 — SOC-0.2: Social Research Commons amendment package (SOC 1.0)

**Status:** Accepted (operator SOC-G0 approval, 2026-11-25: Option A —
supersede ADR-0039 `OPEN_FORUM`; amendment map approved as scoped). Per SOC
§1.2 the 2026-11-25 operator reply "A" is the recorded approval; fake-only
scaffolding preceded it, amendment-dependent implementation follows it.
**Date:** 2026-11-25
**Source contract:** SOC 1.0 (`agora-social-research-commons-implementation-spec-v1.0`),
grounded by SOC-0.1 (PASS, `bbefbc0`) at base `8dc0cbb`, migration head `p98fix`,
46 tables in schema `agora`.
**Related:** ADR-0039 (open-forum scheduling — superseded in part, see D8),
ADR-0046 (capability mode selection), base spec §1.4/§14/§15/§18/§25.

## Context

SOC 1.0 is the base contract for the social dynamics extension (SDX sits on top;
work-order: SOC first). SOC-0.1 verified the repository against the spec and
found the integration is **not from zero**: `threads`/`posts`/`post_citations`
tables, the `open_forum` enum value, and the `p94of` migration already exist
(ADR-0039). It also found one hard conflict (D8) and several drift items that
the amendment must absorb rather than ignore. This ADR is the required
§1.2 amendment: each base requirement changed, its replacement, rationale,
migrations, tests, and the operator approval point.

## D8 — DECISION POINT (operator, SOC-G0): ADR-0039 `OPEN_FORUM` vs SOC 3.1 bounded sessions

ADR-0039 (P9.4, accepted 2026-11-22) shipped `RoomMode.open_forum` **and** an
**unbounded** `OPEN_FORUM` run phase: no phase chain, no deadline, 60s cadence
wake-producer (`runtime/open_forum.py`), operator-stop only. SOC 3.1 defines
**bounded** `FORUM → FORUM_CLOSING → DONE` sessions (`runs.kind=forum_session`)
with wall/token/activation caps, renewal holds, and demand-driven `auto_renew`.
Same room mode, incompatible run semantics.

- **Option A — supersede (recommended).** Keep the `open_forum` room mode;
  retire the `OPEN_FORUM` phase and cadence-producer; forum runs execute as
  SOC 3.1–3.3 bounded sessions. Data-safe: **no `OPEN_FORUM`-phase run exists
  in the DB** (observed phases: FRAMING/FOLLOWUP/AWAITING_OPERATOR/SYNTHESIS/
  DONE). `runtime/open_forum.py` cadence logic is repurposed as the §7
  demand-driven attention tick source. Matches the spec exactly (§3.1 allows
  only FORUM/FORUM_CLOSING/DONE for `forum_session`).
- **Option B — keep both.** Retain `OPEN_FORUM` as a legacy unbounded mode
  alongside bounded `FORUM`. Rejected: two run semantics on one room mode
  (ambiguous dispatch, doubled lifecycle tests) and direct conflict with
  §3.1's allowed-phase list.

If the operator picks B, this ADR's §14 amendment row and the phase-migration
plan change accordingly; nothing else in the package is affected.

## Amendment map (base requirement → replacement, per SOC 1.3)

| Base section | Replacement / addition | Rationale | Migration | Tests |
|---|---|---|---|---|
| §1.4 + P9 non-goals | `open_forum` mode enabled at SOC-G2; `hybrid` at SOC-G4; all other non-goals unchanged | spec §1.3 row 1; base §1.4 row 142 (`open_forum` = Deferred, `mode_not_enabled`) replaced | mode value already in `room_mode` type (p94of, unused) — no migration; dispatch unblock is code | forum-mode acceptance (create room `open_forum`, no `mode_not_enabled`) |
| §3.1–3.8 | Hermes primary implementer/planner/verifier/handoff author for SOC tasks; OpenHands optional, never a runtime dependency | work-order (spec row 2) | none | none (process) |
| INV-6 / INV-7 / INV-8 / INV-22 | activation fencing, stable effect keys, complete-output validation, and restricted diagnostic-finalization apply to **social effects** in addition to research effects | spec row 3 | none | social-effect fencing tests (stale epoch/phase rejected; partial post output never persisted; diagnostic finalization cannot mutate forum conclusions) |
| §6.2–6.5 | `runs.kind` (`research_protocol`/`forum_session`), `FORUM`/`FORUM_CLOSING`/`DONE` phases (Option A: supersedes ADR-0039 `OPEN_FORUM`), persistent thread semantics, 24 new social tables, budget scopes + constraints | spec row 4; D1/D2/D8 | one additive migration (head `p98fix` → new head): new tables + `runs.kind` + rooms renewal columns + `resource_budget_scopes`/`reservation_allocations`; `threads`/`posts`/`post_citations` column-adds only | schema round-trip; cross-field constraint tests (kind↔phase) |
| §6.6 + §10 | cross-room exposure records; social context/memory scopes; independent-phase social exclusion (forum content invisible to independent research bundles and vice versa) | spec row 5 | new tables (exposure records, interest profiles) | isolation tests in both directions |
| §8 | versioned forum action schemas (9 new actions + `forum_read`); research action union unchanged; only `publish_post`/`write_note`/`tool_request`/`yield` shared (verified against the 14-member union) | spec row 6; SOC-0.1 Map C | none (schema versioning via frozen refs) | forum union parse/repair tests; research union regression (unchanged) |
| §9 + §11 | bounded forum sessions (§3.2/3.3 controls: pause/step/stop/archive/failure/renewal), attention scheduling (demand-driven, cheap eligibility before inference, causal circuit breakers), hierarchical accounting, lane fairness (5:1 research-priority rule) | spec row 7; D3 | D3: `budget_reservations` stays the settlement ledger; `resource_budget_scopes` + `reservation_allocations` new; canonical lock order extended per §9.2 | scope-reserve/settle tests incl. midnight rollover, first-use concurrent insert, atomic all-ceilings-fail |
| §14 | research/debate protocol **unchanged**; separate FORUM lifecycle branch added (Option A: replaces ADR-0039 branch) | spec row 8; **D8** | phase string column already exists (`runs.phase` String(64)); enum change is controller-side | lifecycle: create→FORUM→FORUM_CLOSING→DONE; FORUM_CLOSING dispatches no models; renewal hold semantics |
| §15 | forum stop/archive/renewal semantics (§3.3: `renewal_hold_reason` enum, `archived_at`, calendar-time ballot deadlines) + exact research authorization (launch bridge §11.1–11.3) | spec row 9 | rooms columns in the same migration | control-command tests (pause/step/stop/archive/unarchive matrix) |
| §16–17 | social API/UI (27 new routes: `/forums`, proposals, ballots, research-launches) + room-local `forum.*` event families (27 event types — none exist today; base catalog = 57 types, no `forum.*`) | spec rows 10–11 | none beyond tables | API contract tests + event-catalog completeness |
| §18 | research synthesis unchanged; forum closure produces deterministic `forum_session_summaries` — **not** `synthesis_artifacts` (no model calls at close) | spec row 12; protects §18.3 | new table | closure test: summary derived from committed records only, 0 model calls |
| §19–23 | threat model (12 social fixtures: forged system messages, poisoned notes, permission-by-vote, link/HTML injection, storms, exhaustion, stale approvals…), backup/restore scope, forum capability suite (SOC-T41), fault tests, §23 metrics extension, ops (global kill/thermal extended to forum dispatch) | spec row 13 | none | fixture suite; backup round-trip includes social tables; fault tests on session boundary |

## Drift resolutions (from SOC-0.1 D1–D8)

- **D1/D2 — existing forum artifacts:** `threads`/`posts`/`post_citations` +
  `open_forum` enum + `p94of` are RETAINED and extended additively (column
  adds for intents/tags/quotas per §6.3; no table re-creation).
- **D3 — flat budget:** `resource_budget_scopes` (hierarchical: global-social
  UTC-day / room-social / agent-social / session) + `reservation_allocations`
  added; every reserve/settle consumer touched in one task (SOC-9); lock order
  per §9.2; allocations across nested scopes are non-additive in reports.
- **D4 — one manifest bump:** `context_bundles.manifest` gets a single versioned
  bump now (attention snapshot + social scopes + SDX `selection_reason`
  placeholder) so SDX-10.2 is additive, not a second bump.
- **D5/D6 — docs + capability gate:** `docs/social/` established (this ADR
  lives in `docs/adr/` per house convention); SOC-T41 forum capability suite
  records the selected mode per profile (ADR-0046: `json_schema` 400s on
  llama.cpp, `json_object` borderline 18–20/20 → winner is
  non-deterministic run-to-run on the 27B; live dispatch stays fail-closed
  until a matching report exists).
- **D7 — in-flight window (now cleared):** the §23 v6 round completed 2026-11-25
  10:38 EST; packaged-stack recreate/migration work is no longer blocked.
- **D8 — ADR-0039 conflict:** decision point above; Option A recommended.

## Migration plan

One additive migration (head `p98fix` → `soc1`): the 24 new tables (SOC 5.3),
`runs.kind` default `research_protocol`, rooms `renewal_hold_reason`/
`archived_at`, `resource_budget_scopes`/`reservation_allocations`, and the
`threads`/`posts`/`post_citations` column adds. No edits to applied
migrations. Backward-compatible: all existing runs read as
`research_protocol`; the base lifecycle is untouched on `research_protocol`
kind. Downgrade path: drop the new objects (new tables only; the three
column-adds drop per column).

## Task sequencing (post-approval)

SOC-1 (core `social.py`/`ballots.py` pure policies + enums), SOC-2 (migration
+ repo layer), SOC-3 (sessions + controls), SOC-4 (actions + events), SOC-5
(attention/scheduler), SOC-6 (budget scopes), SOC-7 (proposals/ballots),
SOC-8 (research bridge + publication), SOC-9 (accounting consumers cutover),
SOC-10 (API/UI), SOC-11 (capability suite + fault tests), gates at SOC-G0
(approval), SOC-G2 (`open_forum` enabled), SOC-G4 (`hybrid` enabled). Each:
`task/SOC-<id>-<slug>` branch, one packet, make check green.

## Approval

Operator decides at SOC-G0: (1) Option A vs B for D8; (2) acceptance of the
amendment map as scoped. No amendment-dependent code before approval.
