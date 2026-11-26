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
- **SOC-2 (additive migration `soc1` — Map B's 24 tables)** — NEXT.
- SOC-0.3 onward — NOT STARTED (blocked on SOC-G2 gate).

## Environment notes

- Packaged stack (docker `agora-app-*`) is running the in-flight §23 v6 clean
  round until 2026-11-25 evening — no `app-up`/recreate/migration work against
  it before the round lands (see SOC-0.1 drift D7).
- SDX (social dynamics extension) is parked behind SOC per operator review of
  `agora-social-dynamics-extension-spec-v1.1.md` (accepted with the §1.5
  addendum; SOC-first critical path).
