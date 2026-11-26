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
- SOC-0.2 Amendment package (ADR-0061) — **DRAFTED (PROPOSED)**, 2026-11-25:
  `docs/adr/0061-soc-02-amendment-package.md`. Full §1.3 amendment map
  (13 rows: base requirement → replacement → migration → tests), D8 decision
  point (ADR-0039 `OPEN_FORUM` supersede — Option A recommended), drift
  resolutions D1–D8, single additive migration plan, task sequencing SOC-1…11.
  **Blocked on operator SOC-G0 approval** (per SOC §1.2: no
  amendment-dependent code before approval; fake-only scaffolding may proceed).
- SOC-0.3 onward — NOT STARTED (blocked on SOC-0.2 acceptance + SOC-G2 gate).

## Environment notes

- Packaged stack (docker `agora-app-*`) is running the in-flight §23 v6 clean
  round until 2026-11-25 evening — no `app-up`/recreate/migration work against
  it before the round lands (see SOC-0.1 drift D7).
- SDX (social dynamics extension) is parked behind SOC per operator review of
  `agora-social-dynamics-extension-spec-v1.1.md` (accepted with the §1.5
  addendum; SOC-first critical path).
