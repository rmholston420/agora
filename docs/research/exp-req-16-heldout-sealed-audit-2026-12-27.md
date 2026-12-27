# EXP REQ 16 — heldout-sealed audit (2026-12-27)

Lane-safe integrity check only. No sealed instance was opened
beyond its `instance_id` / `repo` / `base_commit` / `version`
metadata, and no code was pointed at the file.

## Findings

- `docs/research/exp-req-16-heldout-sealed.json` — sha256
  `1a1e2f7b374ec465853e7d7fcb92b998dc8118501b62b9f7671968c937ef2e76`
  (1845 bytes), `frozen: 2026-12-22`, seed `exp-req-16/v1`,
  `SEALED` banner intact.
- `held_out`: **10 entries, all unique**, every one carrying
  `base_commit` and `version`; repos django / matplotlib /
  pytest-dev / sympy.
- `docs/research/exp-req-16-manifest.json` — same seed and
  frozen date; `tuning`: **30 entries**; overlap between
  tuning and sealed instance IDs: **none** (disjoint 30/10
  split as frozen).
- No Python under `ops/research/exp_req_16/` reads the sealed
  file — the seal is structural, not just a banner.

## Status

Seal intact. Held-out set remains unopened for selection
purposes; the ρ-enrichment pilot (GPU queue #14) must select
on the tuning set only, and the sealed set is for the final
read once a config is chosen.
