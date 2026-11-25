# Agora — Social Research Commons (SOC) Status

Board for the SOC extension (base: `docs/spec/AGORA_SOCIAL_EXTENSION.md`).
Task packets: `docs/tasks/social/`. Handoffs: `docs/handoffs/social/`.

## Status

- **SOC-0.1 Repository and gate inventory** — IN PROGRESS (packet:
  `docs/tasks/social/SOC-0.1.md`, draft grounded 2026-11-25 at base commit
  `8dc0cbb`, migration head `p98fix`). Base check baseline running; gate not yet
  recorded.
- SOC-0.2 onward — NOT STARTED (blocked on SOC-0.1 gate + SOC-0.2 operator
  approval of the amendment package).

## Environment notes

- Packaged stack (docker `agora-app-*`) is running the in-flight §23 v6 clean
  round until 2026-11-25 evening — no `app-up`/recreate/migration work against
  it before the round lands (see SOC-0.1 drift D7).
- SDX (social dynamics extension) is parked behind SOC per operator review of
  `agora-social-dynamics-extension-spec-v1.1.md` (accepted with the §1.5
  addendum; SOC-first critical path).
