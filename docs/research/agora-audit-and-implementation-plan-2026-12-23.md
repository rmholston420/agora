# Agora full audit + implementation plan — 2026-12-23

Auditor: Charles (Hermes), HEAD `26a12e7`, tree clean except
untracked `.scratch/` (17 MB). Method: live code + live gates,
not docs. `docs/STATUS.md` is a historical T-series record and
was treated as untrusted; every claim below was re-verified
against source or by running the gate.

## 1. Inventory

- **Backend**: 287 Python files under `backend/src/agora/`
  (ruff format counts 283 formatted + 4 unformatted).
  Layers: `api/` (10 routers), `runtime/` (DBOS worker,
  scheduler, social scheduler), `services/`, `llm/`,
  `tools/`, `db/` (SQLAlchemy + 126 migrations in
  `backend/migrations/versions/`), `eval/`, `core/`,
  `contracts/`, `plugins/`, `telemetry/`.
- **Frontend**: React/Vite/TS in `frontend/src/`
  (`api/`, `components/`, `lib/`, `routes/`, `stores/`).
- **Tests**: 2,264 unit tests pass. Integration tests use a
  hermetic scratch-DB pair by default (verified: one file,
  35 tests, 11 s, clean env). Frontend: vitest suite with
  3 failures (see §3.1).
- **Docs/ops**: 126 ADRs, 85 research docs, 29 EXP REQ docs,
  26 `ops/research/*.py` harnesses, 105 commits since
  2026-12-15.
- **Deploy**: packaged stack up (api/worker/postgres healthy
  for ~24 h); `agora-app-forage` and `agora-app-openserp`
  report **unhealthy** (search sidecars — degraded, not fatal).

## 2. Wiring analysis

Fully wired, verified in `main.py` / `worker.py`:

- All 10 routers registered (model_profiles, capability_reports,
  model_lineages, agents, rooms, commands, activations, claims,
  social, telemetry).
- Worker boots DBOS, recovers workflows, reconciles, registers
  the activation queue (`runtime/worker.py`).
- `fault_api`, `fault_runner`, `live_preflight`, `offline_guard`
  are all consumed (eval runner, capability tests, conftest,
  unit tests) — no orphan modules found.
- `search.py:366` `raise NotImplementedError` is the abstract
  `build_url` of the ADR-0088 provider base class — legitimate,
  not a stub. Only 2 `TODO|FIXME|NotImplementedError` hits in
  all of `backend/src`.
- Embedder wiring: `deploy/compose.app.yaml` sets
  `AGORA_EMBED_BASE_URL/AGORA_EMBED_MODEL/AGORA_EMBED_DIM`
  inline for the packaged worker — the ADR-0036 hybrid dense
  leg is wired in the packaged stack (dev env still defaults
  it empty by design).
- SDX flags present in settings; `AGORA_SDX_STANDING_RANKING`
  and `AGORA_SDX_OWN_STANDING` default **off** (conservative,
  correct for unsoaked social features).

No pure-stub modules (≥60%) found. The gaps below are
hermeticity, CI, and research-fire gates — not missing code.

## 3. Findings

### P1 — fix now (hours, lane-safe)

1. **Frontend test suite red (3 failures).** Commit `d289554`
   intentionally added `muted: false` to `addMember` call sites;
   `src/api/client.test.ts` still expects the body without it
   (and `MemberManager.test.tsx` likewise). `make check-frontend`
   fails. Fix: update the 3 expectations; re-run vitest.
2. **Integration suite is ambient-env-sensitive.** With shell
   exports `AGORA_SEARCH_PROVIDER`/`AGORA_SEARXNG_URL` present,
   `tests/integration/test_api.py` errors at setup
   (`UnsafeSettingsError: SEC-4: SearXNG must be internal
   loopback or trusted (got 'searxng')`); with a scrubbed env
   the same file passes 35/35. Same failure class as the
   known `AGORA_LIVE` leak. Fix: autouse conftest fixture that
   scrubs `AGORA_*` (with an explicit allowlist) before every
   test, plus `env -u` hygiene in Makefile test targets.
3. **No CI.** No `.github/workflows/` exists; `make check` is
   manual only. A red frontend suite shipped precisely
   because nothing runs the gate on commit. Fix: minimal
   GitHub Actions job (ruff + mypy + unit pytest +
   frontend lint/typecheck/vitest) on push/PR.
4. **4 files fail `ruff format --check`** (e.g.
   `runtime/social_scheduler.py:1065`). Fix: `ruff format .`
   and commit (verify no behavior change via unit suite).
5. **Search sidecars unhealthy** (`forage`, `openserp`).
   Packaged stack runs but degraded search. Fix: inspect
   healthcheck thresholds/logs; Tavily primary should cover
   the gap, but verify with one live search before dismissing.

### P2 — high (days)

6. **EXP REQ 08 Leg 1 trigger unfrozen.** Passage–passage
   max-sim gives identical 0.92/0.95 distributions; novelty
   proxies v2 (2/25 exhausted) and v3 (0/25) both fail.
   The trigger must be defined on harness telemetry and
   frozen from arm telemetry — no telemetry-based definition
   exists yet. This blocks Leg 2 (designed, `f7b30c3`).
7. **F6 production-enable soak.** Flag stays OFF (decision
   note, this batch). Needs a live Postgres/DBOS integration
   test + ≥1 h flag-on soak before any enable (ADR-0015).
8. **CPU benchmark lane gating.** retry4 still running
   (`qwen3-8b` stage-3 full at audit time); four ≥9 GB
   families need retry5 under the patched `max(900, 400 s/GB)`
   cap (`~/cpubench/r3_retry5.sh` pre-written). EXP REQ 01/02
   fires are gated on `:8092` restoration.
9. **STATUS.md is stale as a status source.** It reads as a
   T-series historical record while 105 commits landed after
   2026-12-15. Fix: replace with a generated/maintained
   current-state snapshot, or banner it "historical — see
   git log + docs/research/".

### P3 — medium

10. **EXP REQ 20 Arm A harness not built** — design only
    (`f7b30c3`, 6 faults F1–F6, I1–I5 oracle). Build against
    real Postgres/DBOS; fire last (80 h/arm × 2).
11. **EXP REQ 04 Phase 1.5, 10 sandbox, 14 fixtures** —
    task sets/designs written, harnesses not built.
12. **r4 candidate pool** — draft only; finalize after
    retry4/5 bank `_complete` records.
13. **EXP REQ 09/11/12** — Class C human-panel; n=1 pilot
    ceiling until participants exist. No compute can close.

### P4 — low / hygiene

14. `.scratch/` (17 MB) untracked — add to `.gitignore`
    (only a specific `ops/research/a3_injected_failure/scratch-logs/`
    entry exists today).
15. Full integration suite + Playwright e2e were **not run**
    in this audit (only a sampled integration file). Run the
    full `make check` once P1 fixes land and record the result.
16. Paper (`docs/research/paper/main.md`) vs. EXP REQ
    outcomes drift — Appendix A rows should be re-synced
    after the current fire wave.

## 4. Implementation plan

Order is ROI-ranked; phases are independently shippable.

### Phase 0 — Green gates (ETA ~1–2 h, zero GPU, lane-safe)

- Fix 3 frontend expectations (`muted: false`); run vitest.
- Add conftest `AGORA_*` scrub fixture + Makefile `env -u`.
- `ruff format .`; re-run unit suite + ruff + mypy.
- Add `.github/workflows/check.yml` (ruff, mypy, unit,
  frontend lint/typecheck/vitest; integration on a schedule
  or with a scratch-DB service).
- Verify packaged search health (one live query via Tavily
  + SearXNG fallback); fix sidecar healthchecks if mis-set.
- **Exit gate:** `make check` fully green from a dirty-env
  shell (ambient `AGORA_*` exports present).

### Phase 1 — Lane-unblocking (ETA: retry4 remainder + ~1 h)

- On retry4 completion: verify `_complete` records, then
  fire `~/cpubench/r3_retry5.sh` (triage-cache purge first).
- Restore `:8092` Bolt lane; fire EXP REQ 01 pilot
  (2 motions × 2 arms × 2 draws, ~30 min) and EXP REQ 02
  charter gates 5–6 (`ops/research/preflight.py`).
- **Exit gate:** retry5 banked; EXP REQ 01/02 fired or
  explicitly deferred with reason recorded.

### Phase 2 — EXP REQ 08 trigger (ETA ~2–3 days, :8090)

- Define trigger on harness telemetry (rounds/tokens budget
  or source-diversity saturation over ≥8 rounds under the
  real expansion policy); freeze from arm telemetry.
- Then Leg 2 (stale 154 / contradictory 15 pairs /
  derivative 20 identity-dedup / unanswerable 104).
- **Exit gate:** Leg 1 parameters frozen in an ADR amendment
  with telemetry evidence, not embedding proxies.

### Phase 3 — Harness builds (ETA ~1 week, CPU/container lane)

- EXP REQ 20 Arm A seeded-fault harness (scratch-DB oracle,
  3-consecutive-green bar). EXP REQ 04 Phase 1.5 harness.
  EXP REQ 10 sandbox (P1/P2/P3 + scope tracker). EXP REQ 14
  fixtures + injector + judge script.
- **Exit gate:** each harness runs green on its frozen
  task set; burns scheduled only after Phase 1–2 gates.

### Phase 4 — Soak & closeout (ETA ~1 week, operator decisions)

- F6 flag-on live integration test + ≥1 h soak → operator
  sign-off (ADR amendment). Finalize r4 candidate pool from
  banked retry4/5. Refresh STATUS.md (generated snapshot) and
  paper Appendix A. EXP REQ 09/11/12: n=1 pilots only.
- **Exit gate:** every EXP REQ row is fired, deferred, or
  closed with a recorded reason; no "in progress" zombies.

## 5. What was NOT verified

- Full integration suite (only `test_api.py` sampled, 35/35
  clean-env) and Playwright e2e — deferred to Phase 0 exit.
- Live `:8090`/`:8095` model quality (audit was code/ops
  focused; lanes were occupied by retry4).
- Frontend build (`pnpm build`) — lint/typecheck/vitest only.
