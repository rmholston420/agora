# Agora spec-implementation audit — 2026-12-23

Scope: `docs/spec/AGORA_SPEC.md` (§1–§25), `docs/adr/*` (126 files),
`docs/tasks/*` (49 packets), `docs/specs/agora-behavioral-diversity-eval-spec-v2.md`.
Method: scripted cross-checks (route-table introspection, symbol greps,
status censuses) + spot verification. Evidence is code presence and the
green Phase 0 gate (unit 2264, integration 927, frontend 395, CI green);
"implemented" below means code + tests exist, not that every live burn
has fired. HEAD at audit time: `0add698`.

## Verdict

**The spec is substantially implemented.** Every contract surface that
can be checked mechanically checks out. The gaps are documentation
hygiene (ADR/task status lines), two §5 layout renames, one frontend
stack substitution, and fire-time work (live soaks) that is blocked on
the CPU lane, not missing code.

## Section-by-section

- **§1 / §1.4 modes** — research + debate supported; `open_forum` /
  `hybrid` implemented as bounded SOC sessions per ADR-0061 (SOC-G2/G4)
  with ADR-0039's unbounded phase retired. Forum integration tests pass.
- **§2 stack** — Python 3.12 / FastAPI / Pydantic v2 / SQLAlchemy 2
  async / asyncpg / Alembic / PostgreSQL 16 / DBOS / Pydantic AI /
  httpx+trafilatura / SSE / React 18 / TS 5.6 / TanStack Query /
  Zustand / ruff / pytest all present. **Deviation:** Tailwind +
  shadcn/ui absent from `frontend/` entirely — custom CSS instead.
  No functional impact; tests pass. (Pyright vs mypy: mypy is the
  enforced checker in CI.)
- **§5 layout** — functionally present, structurally drifted: no
  top-level `retrieval/` (retrieval lives in `services/`), no
  `eval/` at root (`backend/src/agora/eval/`), `runtime/workflow.py`
  (not `workflows.py`), `services/quote_verifier.py` (not
  `citation_verifier.py`), `tools/transport.py` (not `safe_http.py`).
  Renames/consolidations, not missing subsystems.
- **§6 entities** — all named tables present in `db/models.py`
  (only false hit: `tsvector` is a column type, used in
  `services/evidence.py:281`).
- **§7.5 event catalog** — all 54 event types present in code.
- **§8.2 actions** — 12/12 present in `core/actions.py`.
- **§16.2 endpoints** — **41/41 implemented** (shape-matched against
  the live OpenAPI table), plus 59 extra ADR-driven endpoints
  (dynamics, research launches, proposals/ballots, moderation,
  ratings, stances). No missing contract endpoints.
- **§19.3 thermal guard** — implemented exactly: 3 consecutive
  samples ≥87 °C hold, resume strictly <80 °C, missing samples never
  count as cool (`llm/gpu_guard.py`, `test_gpu_t72.py` 12 tests).
- **§20 deploy** — `deploy/` has compose.app.yaml, compose.yaml,
  compose.searxng.yaml, Dockerfile, entrypoint, postgres/searxng
  configs; sidecars verified healthy 2026-12-23.
- **§21.3 mandatory tests** — 35/39 IDs appear literally in test
  code. The other 4 are covered under descriptive names:
  T-STEP-2 (`test_step_completion_returns_room_to_paused`),
  T-CIT-1 (exact vs normalized distinguished in `quote_verifier.py`
  + `test_evidence_extract.py`), T-CIT-2 (fabricated-citation tests
  in `test_sdx_s4_moderation.py`, `test_forum_execution_soc66.py`),
  T-RUN-1 (fake-mode run/synthesis integration tests in
  `test_api.py`, `test_forum_quality_metrics_sdx.py`).
- **§22 plan** — P0–P8 code delivered (783 commits; 1,726 test
  functions; gates green). P9 "deferred, ADR first" items are in
  fact largely built under ADRs: embeddings (`services/embed_backfill.py`),
  PDF extraction (`tools/pdf_extract.py`), browser fetch
  (`tools/browser_fetch.py`), consequential dispatcher
  (`runtime/consequential_dispatcher.py`, P9.7/ADR-0042). External
  agent adapters are only partially evidenced (`llm/gateway.py`) —
  not fully audited.
- **§23 evaluation** — baselines (`eval/baselines.py`: investigator,
  panel, full-protocol arms) and CSV + Markdown export
  (`eval/export.py`) present. Live soak evidence (F6) is fire-time
  blocked on GPU, not missing code.
- **§24 DoD** — `docs/STATUS.md` is a historical record (banner
  added `c5d01fe`); current state lives in
  `docs/research/status-2026-12-23.md`. Task packets are
  deliverable specs, not status boards — completion evidence is git
  history + the green suites, not a machine-readable status field.

## ADR census (126 files)

- 89 accepted/implemented (incl. `** PASSED` / `** RESOLVED` SDX ADRs).
- **21 have no machine-readable status line** — early ADRs 0003–0011,
  0027, 0029, 0030, 0048, 0059, 0060, 0084–0089. Spot-checked
  (0003 auditor role, 0029 thermal guard, 0084 disconnect-cancels)
  — implementations exist; only the status line is missing.
- **10 proposed/draft** — all SDX-001…010 (marked "** Proposed").
  Their code is exercised by the green integration suite; the ADR
  status lines were never flipped. Documentation lag, not missing work.
- 2 superseded — `0000-template.md` (template, false positive) and
  `0039-open-forum-scheduling.md` (correctly retired by ADR-0061).

## Supplementary spec

`docs/specs/agora-behavioral-diversity-eval-spec-v2.md` is a planning
document that explicitly states it was regenerated without inspecting
the repository (§1.2) and defers to `AGORA_SPEC.md`. Not a second
contract; its experimental work is tracked via EXP REQ 01/02, not
yet fired (Phase 1, blocked on retry4/:8092).

## Open items (all fire-time or hygiene, none blocking)

1. Flip status lines: 21 no-status ADRs + SDX-001…010 Proposed → Accepted.
2. Record the Tailwind/shadcn substitution (or restore) in an ADR.
3. Make §21.3 IDs literal in the 4 descriptive-name tests (or add an
   ID index mapping).
4. Fire-time: F6 soak, EXP REQ 01/02, EXP REQ 08 parameter freeze,
   EXP REQ 14 build — blocked on CPU/GPU lanes, code paths exist or
   are scoped.
