# EXP REQ 16 ρ-enrichment pilot preflight — 2026-12-27 (batch-11 #3)

`python3 ops/research/exp_req_16/pilot_preflight.py` (no `--proxy`):

- 9/9 GREEN: config_a/b/c cover the frozen tuning set exactly
  (30/30 each), touch 0 sealed ids, row fields sane (attempts 1–3,
  passed bool, bucket present).
- 1 RED (expected): sensitivity screen — no `--proxy` file. Design
  §2 forbids deriving proxies from the fired batch's outcomes; a
  fresh 3-draw pilot screen is the only sanctioned source and is
  GPU-side.

Draft pool verification (`exp-req-16-manifest-draft-2026-12-27.json`):

- loads via `rho_enrichment.load_tuning`: seed `exp-req-16/v1`,
  n_tuning = 160, all unique, 0 overlap with sealed ids.
- `floor_120_feasible_pool` = True, `preferred_160_feasible_pool` = True.
- Frozen manifest untouched.

Targeted tests: 21 passed (`test_pilot_preflight`, `test_rho_enrichment`,
`test_proxy_screen`, `test_collect_tuning_pool`).

Remaining before any pilot fire: fresh 3-draw proxy screen on
:8090 (Proxy A reasoning-token spread + Proxy B attempt spread),
then `pilot_preflight.py --proxy <file>` must go all-GREEN.
