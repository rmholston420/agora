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
- **SOC-5 (attention/scheduler: demand-driven wake loop)** — NEXT (wires
  `commit_failure`'s live caller + the `social_attention`/wake-item demand
  loop).
- SOC-0.3 onward — NOT STARTED (blocked on SOC-G2 gate).

## Environment notes

- Packaged stack (docker `agora-app-*`) is running the in-flight §23 v6 clean
  round until 2026-11-25 evening — no `app-up`/recreate/migration work against
  it before the round lands (see SOC-0.1 drift D7).
- SDX (social dynamics extension) is parked behind SOC per operator review of
  `agora-social-dynamics-extension-spec-v1.1.md` (accepted with the §1.5
  addendum; SOC-first critical path).
