# EXP REQ 13 round-4 mechanism-gate audit (2026-12-27)

Design: `docs/research/exp-req-13-round4-mechanism-design-2026-12-27.md`.
Gate status: **NOT FIRE-READY — mechanism (1) unbuilt.**

- Mechanism (1) (coder-profile tool restriction for the discovery
  phase: read `INDEX.md` + read-by-path only) has no implementation:
  `grep` over `ops/research/exp_req_13/*.py` finds only the prompt-side
  INDEX.md instructions in `variants.py` (round-3 style), no profile
  variant that disallows search/grep tools.
- Smoke gate (one `stale-index+generated` semantic cell must show
  ≥1 stale read before the 40-cell grid) is therefore untestable.
- Fallback (c) decoy-first search requires a fresh M3 re-freeze;
  do not fire under (c) with the (1)-frozen judge.
- Judge freeze itself is sound: `judge.py` from round 3 reused
  verbatim (M2/M3/cost/flip definitions unchanged).

Next step before any round-4 fire: build the discovery-restricted
profile variant, run the single-cell smoke, then preflight.
Estimated: ~1 h build + 1 smoke cell.
