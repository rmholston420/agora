# Agora — Social Research Commons (SOC) Status

Board for the SOC extension (base: `docs/spec/AGORA_SOCIAL_EXTENSION.md`).
Task packets: `docs/tasks/social/`. Handoffs: `docs/handoffs/social/`.

## Status

- **SOC-0.1 Repository and gate inventory** — **COMPLETE (PASS)**, 2026-11-25.
  Full identifier map (A–F) + 8-item drift report in
  `docs/tasks/social/SOC-0.1.md`; handoff `docs/handoffs/social/SOC-0.1.md`.
  Baseline: pytest 2065 passed / ruff + mypy clean at `8dc0cbb`. Headline for
  SOC-G0: drift D8 — ADR-0039's unbounded `OPEN_FORUM` phase vs SOC 3.1 bounded
  `FORUM` sessions (operator decision at SOC-0.2).
- SOC-0.2 Amendment package (ADR-0061) — **ACCEPTED at SOC-G0** (operator
  2026-11-25, "A" = Option A supersede + map approved):
  `docs/adr/0061-soc-02-amendment-package.md`. ADR-0039 superseded in part
  (`OPEN_FORUM` phase + cadence producer retired; mode/composition retained);
  base spec §1.4 updated additively. Amendment-dependent implementation may
  now proceed.
- **SOC-1 (core `social.py` / `ballots.py` pure policies)** — **COMPLETE (PASS)**,
  2026-11-25. `backend/src/agora/core/social.py` (enums, §4.1 policy defaults,
  action-eligibility seam, proposal/ballot lifecycle guards, §3.3 control
  eligibility, §6.1 payload validators) + `backend/src/agora/core/ballots.py`
  (exact-integer closure, infeasible-quorum rejection, window bounds,
  vote-change protocol). 36/36 unit tests; full canonical 2103 passed /
  18 deselected; ruff+format+mypy clean. Packet
  `docs/tasks/social/SOC-1.md`; handoff `docs/handoffs/social/SOC-1.md`.
- **SOC-2 (additive migration `soc1` — Map B's 24 tables)** — **COMPLETE (PASS)**,
  2026-11-25. `migrations/versions/soc1_soc_social_schema.py` (down `p98fix`):
  24 new §5.3 tables + 31 column-adds on 7 existing tables (§5.2) + 2
  cycle-breaking deferred FKs + 9 indexes (2 partial uniques + FTS GIN ×2).
  ORM: 24 new model classes + 7 extended in `db/models.py` (single source of
  truth; T1.1 `create_all` and `soc1` converge). Live-verified: dev DB at
  `soc1` (69 tables), disposable cycle upgrade→69/downgrade→0/upgrade clean.
  Full canonical 2105 passed / 18 deselected; ruff+format+mypy clean. Packet
  `docs/tasks/social/SOC-2.md`; handoff `docs/handoffs/social/SOC-2.md`.
- **SOC-3 (sessions + controls: `services/forum_sessions.py` /
  `forum_controls.py`)** — **COMPLETE (PASS)**, 2026-11-26. Bounded FORUM
  session lifecycle (`FORUM → FORUM_CLOSING → DONE`, `runs.kind=forum_session`,
  deterministic closure summary, 0 model dispatch) + §3.3 stop/archive/
  failure controls + renewal holds; ADR-0039 unbounded `OPEN_FORUM` cadence
  producer RETIRED (Option A, `open_forum` → `mode_not_enabled` until SOC-G2).
  Full canonical 2120 passed / 18 deselected; ruff+format+mypy (99 files)
  clean. Merged to main at `dda965f`. Packet `docs/tasks/social/SOC-3.md`.
- **SOC-4 (forum agent actions + §13.2 event catalog)** — **COMPLETE (PASS)**,
  2026-11-26. `core/forum_actions.py` (NEW): 13-type forum action union
  (schema v2) + `parse_forum_batch` (string + dict) + `forum_read`
  discriminated union; salvage engine made model-parameterized
  (`salvage_batch(raw, model)`); `core/events.py` full §13.2 catalog (27
  room-local types, typed extra-forbid payloads, SOC-3 interim names
  reconciled); `secondary_events` mechanism (same-tx, advancing `room_seq`);
  §13.2 control dispatch + forum resume routing. Research union regression
  unchanged. Full canonical **2182 passed / 18 deselected** (baseline 2120 +
  41 gate + 21 catalog parametrize); ruff+format (182 files) + mypy (100
  files) clean. No :8090 (pure core). Packet `docs/tasks/social/SOC-4.md`;
  handoff `docs/handoffs/social/SOC-4.md`.
- **SOC-5 (attention/scheduler: demand-driven wake loop)** — **COMPLETE
  (PASS)**, 2026-11-26. `core/social.py` (pure §7.1–7.3 helpers:
  `ATTENTION_PRIORITY_ORDER`, `attention_wake_priority`,
  `attention_group_key`, `attention_eligible`, `causal_breaker_block`
  projected-total, `exploration_due`) + `runtime/social_scheduler.py` (NEW,
  ~800): `SocialAttentionScheduler` (the §7.2 tick — outbox-intent drain →
  event→attention → §7.1 priority/coalesce → §7.3 per-thread causal breakers
  → checkpoint advance + exploration → `scheduled` wakes) reusing the T3.6
  consumer unchanged, `ForumFailureReconciler` (the `commit_failure` live
  caller), `passive_only` §7.3 MUST guard (reactions/ballots → notification
  only, no inference), `session_policy` helper. Worker runs both passes
  before `scheduler.run_once()`. 22/22 unit; 11/11 integration (dev DB, 0
  model calls). Full canonical **2215 passed / 18 deselected** (baseline 2182
  + 22 `test_forum_attention.py` + 11 `test_forum_soc5.py`);
  ruff+format + mypy (**101 files**) clean. No :8090. Packet
  `docs/tasks/social/SOC-5.md`; handoff `docs/handoffs/social/SOC-5.md`.
- **SOC-6 (hierarchical budget scopes)** — **COMPLETE (PASS)**, 2026-11-26.
  `core/budget_scopes.py` (NEW, pure §9.1/§9.2 policy: `BudgetScopeRef`,
  `session_scope_refs`, `canonical_scope_key`/`order_scopes` §9.2 lock order,
  `scope_ceilings` §4.1 frozen maps, `fits_ceilings`/`all_ceilings_fail`,
  UTC-day window + rollover, `settle_scope_quantity` delegation) +
  `services/budgets.py` (`ScopeLedger.reserve` upsert-in-canonical-order +
  atomic all-ceilings-fail + `scope:`-namespaced flat-ledger row;
  `ScopeLedger.settle` non-additive §9.2 settlement, idempotent, locks
  scopes in canonical order first). 29/29 unit; 10/10 integration (dev DB, 0
  model calls — midnight rollover, first-use concurrent insert, atomic
  all-ceilings-fail, partial fail, non-additive settle, availability
  serialization, §9.4 zero allowance). Full canonical **2254 passed / 18
  deselected** (baseline 2215 + 29 `test_budget_scopes.py` + 10
  `test_budget_scopes_soc6.py`); ruff+format + mypy (**102 files**) clean. No
  :8090, no migration (tables already in `soc1`), no consumer cutover (that
  is SOC-9). Packet `docs/tasks/social/SOC-6.md`; handoff
  `docs/handoffs/social/SOC-6.md`.
- **SOC-7 (proposals/ballots API: lifecycle + opening/voting/closure)** —
  **COMPLETE (PASS)**, 2026-11-26. `services/proposals_ballots.py` (NEW,
  ~1330): `ProposalBallotService` — §10.1 proposal lifecycle (DRAFT →
  DISCUSSION → BALLOT_OPEN → RECOMMENDED | REJECTED | EXPIRED, WITHDRAWN
  before an open ballot, revision to a new DRAFT version), §10.2 operator
  open (electorate version-pinned at opening, disabled member blocks NEW
  votes only), CAS vote cast/change/withdraw, operator cancel (→ DISCUSSION,
  votes remain history), §10.3 deadline closure with exact-integer fractions
  (0 model calls, never launches). Uniform returned `X | DomainError`
  surface via `_run_effect` (the only raise is the fail-closed
  `mode_not_enabled` breaker, before any DB lookup); §7.2 replay fidelity
  (re-close/re-cancel = original committed result, no double write);
  `list→dict` permission conversion (`_permission_flags`) at both
  `_agent_allowed` and the electorate scan; SOC-5 attention intents on
  `proposal.created` / `ballot.closed`. `core/social.py`: state/outcome
  enum `.value`s → lowercase (wire form == DB check constraints; pure
  validators stay member-identity based). **Real schema bug fixed:**
  `ballots.state VARCHAR(8)` could not hold `'cancelled'` (9 chars) —
  widened to VARCHAR(16) + migration `soc7a` (applied to dev DB; head now
  `soc7a`). 15/15 integration (dev DB, 0 model calls). Full canonical
  **2269 passed / 18 deselected** (baseline 2254 + 15
  `test_proposals_ballots_soc7.py`); ruff+format + mypy (**103 files**)
  clean. No :8090. Packet `docs/tasks/social/SOC-7.md`; handoff
  `docs/handoffs/social/SOC-7.md`.
- **SOC-8 (research authorization + launch bridge + publication)** — **COMPLETE**
  (ADR-0054/0055; `soc8a`/`soc8d` migrations; research challenge→confirm→launch
  two-step approval, publication approve/publish, §23 kind-agnostic eval path).
- **SOC-9 (forum scope cutover, §9.4)** — **COMPLETE** (`ScopeLedger`,
  `resource_budget_scopes` flat-path token reserve + tool-path settle,
  `scope_report` single-row, wake-claim activations cap).
- **SOC-10 (social API/UI)** — **COMPLETE** (ADR-0064): 10a forum reads,
  10b proposals+ballots (12 routes), 10c research authz+launch (7 routes),
  10d publication (4 routes) + event-catalog completeness gate, 10e UI
  (client.ts 24 social methods + forum-console component + events.ts +
  OpenAPI regen), 10f ADR-0064 close. 26 routes / 25 paths (reconciles the
  ADR-0061 "27" planning estimate). Mode gate fail-closed (SOC-G4 / SOC-G2).
- **SOC-11 (forum safety + capability, §19–23)** — **COMPLETE / CLOSED**
  (ADR-0065, on `main`): 11a 12 fixtures (`f01b0bd`); 11b 3 forum fault points +
  full `pytest -m fault` 7/7 → 8/8 (`6620895`); 11c backup/restore round-trip
  over the 25 SOC social tables, restore 7/7 (`bd7ba60`); 11f global-kill +
  thermal → forum dispatch, fault 8/8 (`a4e342a`); 11e §23 forum metrics (kind +
  uncertain + §23.3 envelope), 42/42 (`6aa2322`); **11d forum capability suite
  (SOC-T41) code + tests — `family` threading through the §21.5 suite/service/
  route + the fail-closed family-scoped dispatch gate, `soc11d` migration, unit
  27/27 + integration 7/7, full gate ruff clean / mypy 107 files / unit 1749 /
  integration 740 / fault 8/8 / restore 7/7** (`b2d211c`); **11d-live — two
  :8090 forum runs on the real 27B: run 1 `usable=False` (long_context
  structural_rejection @124,935 tok), run 2 `usable=True` (valid@124935tok) —
  identical bundle, struct 19/20 / repair 20/20 / args 19/20 / tools 10/10 both
  runs = borderline ~125k deep context at temp 0.4 (genuine 27B boundary, ADR-0046
  class; fail-closed gate tracks latest report)**; **11g ADR-0065 close**.
  **SOC-11 CLOSED.** Remaining ladder item = the operator's G2/G4 gate decision.
- **ADR-0066 (forum agent-execution applier slice + G2/G4 flip)** — **COMPLETE
  (PASS)**, 2026-11-27 (`f0ede42` + `ea97263`). `ForumActionController`
  (subclasses `ActionController`) + 13 appliers + forum `_EVENT_MAP` + model-step
  family wiring; G2 (`AGORA_SOC_FORUM_ENABLED`) + G4 (`AGORA_SOC_HYBRID_ENABLED`)
  defaults flipped to True. f4 unit 28/28 + f5 integration 3/3 (dev DB, fake
  model) + full canonical suite 2520 passed / 24 deselected. **ADR-0066f**
  (cascade fix, `ea97263`): the SOC-5 `emit_attention_intent` docstring assigns
  the emission to the forum content appliers, but ADR-0066's class-a appliers
  (post/reaction) + the operator nudge never fired it — a committed AGENT post
  generated NO inference wake (the live run exposed a degenerate cold forum).
  Three emission sites added: post applier (active: `direct_reply`/
  `direct_mention`/`subscribed_update`), reaction applier (passive-only, §7.3
  MUST), `apply_content` operator nudge (active: `operator_assignment`,
  top-priority). New live integration test `test_forum_attention_soc66f.py`
  (3 tests) caught + pinned a real latent bug: the post applier's `mention_ids`
  was wrapped in an outer list (always truthy) → every post mis-derived as
  `direct_mention` with `mention_agent_ids=['[]']`. Full canonical suite
  2523 passed / 24 deselected. **f7 LIVE :8090 verified** (real 27B, dev stack):
  real HTTP operator nudge on the open_forum room drove
  `apply_content` emission -> live worker attention pass -> 3 scheduled wakes ->
  scheduler -> activations -> real :8090 dispatch: 5/5 model calls ok (0
  invalid_output, 35,658 tokens), 6 accepted action outcomes, one substantive
  agent-committed forum post. The forum is a live, agent-executed research
  surface. This closes ADR-0066 (f0–f8).
- SOC-0.3 onward — NOT STARTED (blocked on SOC-G2 gate).


## Environment notes

- **Packaged stack (docker `agora-app-*`)** — the §23 v6 round of record is
  CLOSED (2026-11-25; v5 paused per operator decision). The 4-container
  stack is Up; **no migration work against it in this commit** (the `soc11d`
  head is applied to the DEV podman DB on :5435; the packaged DB only moves
  on the next `up --build` image rebuild, which runs `alembic upgrade head` at
  boot).
- SDX (social dynamics extension) is parked behind SOC per operator review of
  `agora-social-dynamics-extension-spec-v1.1.md` (accepted with the §1.5
  addendum; SOC-first critical path).
