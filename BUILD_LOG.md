# BUILD_LOG

One entry per task, newest last. Format: date — task — what — gate/test evidence — commit.

## 2026-11-29 — SDX S0 (Phase S0, gate G0)

- **T0.0** Spec intake: operator-provided `AGORA-EXT-SDX-1.0` copied verbatim to
  `docs/spec/sdx/agora-social-dynamics-extension-spec-v1.0.md`. Branch `feat/sdx` cut from `7c4e2fa`.
  Commit `b888135`.
- **T0.2** `docs/sdx/RECONCILIATION.md` — every SDX identifier mapped to repo identifiers
  (24 `sdx_*` tables, 10 existing objects, actions, events, config). Repo wins on names;
  key deltas: `posts.intent` is varchar(32) (adds value, not enum), ballot outcomes
  `recommended|rejected|expired`, context-inspection records exist (deterministic
  "first seen" stance check supported). No code written (spec-mandated ordering).
- **T0.3** ADR-SDX-001…009 filed as `Proposed` in `docs/adr/`.
- **T0.1 (G0 verification)** Canonical suite on `feat/sdx` (docs-only delta): pre-drain
  2560 collected / 5 failed — A/B on clean `7c4e2fa` = identical 5 → environmental.
  Root cause: `resource_budget_scopes` global_social rows held ~333k un-settled tokens vs
  200k ceiling (accumulated test residue) → fresh reservations denied
  (`budget.scope_exhausted`). Scope rows reset (disposable dev DB); the 5 pass 6/6 in
  isolation. Final post-drain canonical run: **2566 passed / 0 failed / 0 skipped**
  (log `~/.hermes/cache/scratch/sdx-g0-skips.log`) — exact clean-baseline match.
- **Gate report** `docs/sdx/gates/G0.md` written; G0 pending operator review.

Follow-up (not SDX): add budget-scope drain to `backend/tests/conftest.py` session-start
drain (activation/wake drain exists; scope rows now shown to accumulate across runs).
