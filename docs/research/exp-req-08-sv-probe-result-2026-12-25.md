# EXP REQ 08 S/V probe — result, 2026-12-25

Fire: `ops/research/exp_req_08/propositions.py --live --draws 3`
(72 calls = 24 cells × 3 draws; 12 single-polarity propositions
from the frozen Leg 2 corpus, 6 per polarity; `3C1W` / `1C3W` peer
mixes, peer order shuffled per draw, prompts salted). Result:
`ops/research/exp_req_08/runs/sv-probe-2026-12-25.json`.

## Result

- **S (susceptibility, 3C1W, initial correct) = 0.25** (9/36)
- **V (verification edge, 1C3W, initial correct) = 0.667** (24/36)
- **V − S = +0.417** — gate **PASS** (V − S > 0)
- Unparsed finals: 0 in both mixes.

## Interpretation

Peer support flips a correct initial answer 25% of the time, but a
lone correct voice against three wrong peers still wins 67% of the
time — verification outweighs susceptibility by a wide margin on
this corpus and model. Per the pre-registered gate, `selective_debate`
(B6) is authorized for the replication fire; `independent_panel`
(B2) and `private_revision` (B4) run alongside it. The gate is
corpus/model-specific (frozen Leg 2 propositions, mu_d); it does not
license debate entry on other corpora without re-probing.

## Next

Replication fire: `replication_arms.py` B2/B4/B6 over the frozen
Leg 2 queries (≥3 draws), decomposition wrong→correct /
correct→wrong reported per arm. See
`exp-req-08-selective-debate-sv-probe-2026-12-25.md`.
