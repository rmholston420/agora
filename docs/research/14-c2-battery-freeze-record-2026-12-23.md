# EXP REQ 14 — C2 freeze record (2026-12-23)

- **Frozen spec:** `docs/research/14-c2-battery-spec-frozen-2026-12-23.md`
- **Frozen SHA-256:** `9fd9dfc3f4685e0c735dca3ec19e59be7218089ef77d0c5f9032ec64febce026`
- **Freeze date:** 2026-12-23 (operator decisions 1–3 made in-session:
  agent under test = Hermes; evaluator = Rob Holston; C2 selected).
- **Source draft:** `docs/research/14-c2-battery-spec-draft.md`
  (2026-12-10, curated 2026-12-21) — unchanged; the frozen file is a
  re-pinned copy. Draft §0's `mu_d`/`:8090` model pins were already
  correct for Hermes; what changed is agent/injector framing (session
  kill, not container kill), §5.1 integration-debt checklist added,
  §9 checklist ticked.
- **Not yet done (fire-time, not freeze-time):** 12-point pre-GPU-burn
  pre-flight GREEN + exclusive :8090 slot + cbbench retry4/5 finished.
  No arm has run. Any edit to the frozen spec file invalidates the
  run — re-freeze (new dated copy + new record) to change anything.
- **Verify:** `sha256sum docs/research/14-c2-battery-spec-frozen-2026-12-23.md`
  must equal the hash above before any arm fires.
