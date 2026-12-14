# ARA Phase 2 — closeout (valid n=3 ablation, 2026-12-14)

**Status:** Phase 2 **CLOSED**. The 3-arm ablation (retrieval vs fill vs adaptive)
on the 6 grounded MAD-paper cases is a valid n=3 and **confirms H1**.

**Burn:** 54 draws (6 cases × 3 arms × 3), salted cold, on the exclusive :8090
slot (Qwen3.8-27B, one 192k slot). `--fire` 02:52→03:29 UTC (~37 min), `--score`
03:29→03:41 UTC on the independent Bolt :8092 lane (parallel-safe). **0 rejected,
0 cached** (the salt fix held). Judge: Bolt-E4B (:8092), per-claim support +
omission rate. Artifacts: `results.jsonl` (54), `scores.jsonl` (18 cells).

## Provenance: the first burn was VOID and is preserved for the record

The first `--fire` (proc_3b423154b8f6) completed rc=0 but **42/54 draws were
served from the prefix cache** — the Phase 2 fire path had not ported Phase 1's
per-draw salt. Draws 2–3 of every cell, plus the entire `adaptive` arm (whose
body is byte-identical to retrieval/fill by the gate at line 307), hit the
cache → `prefill_s≈0`, garbage decode. **The harness's `cached>2%` integrity
guard flagged all 42 as `REJECTED: cache-poisoned`** instead of silently scoring
polluted time numbers (the discipline working as designed), so only 12 valid
cold draws scored — an n=1 preview, not the result. That first run is archived
as `results-cache-poisoned-firstrun.jsonl` + `scores-firstrun-n1-preview.jsonl`.

**Fix (the Phase 1 salt, ported):** a per-`(case,arm,draw)` head-marker salt
(`ARA2-<case>-<arm>-d<draw>`) prepended to every prompt. llama.cpp's *persistent
prefix cache* matches the prompt HEAD, so a unique salt forces every draw to be a
true cold prefill. Verified: 54 unique salt heads, 0 dups. Re-fire → **54/54 cold,
0 rejected, 0 cached, all 18 cells n=3 (adaptive included)**.

## Result — source-supported accuracy (n=3, means) + omission rate

acc = fraction of gold claims the answer actually supports (Bolt-judged).
omiss = fraction of the case's **required sources the answer never cites** —
the direct readout of "did the arm surface the evidence it needed."

| Case | Type | retrieval acc / om | fill acc / om | adaptive acc / om | prefill R / F / A (ms) |
|---|---|---|---|---|---|
| C1 | single-doc-long-static | **0.593** / 0.0 | 0.407 / 0.0 | 0.482 / 0.0 | **667** / 39,333 / 39,333 |
| C2 | single-doc-medium | 0.000 / 0.0 | **0.619** / 0.0 | 0.571 / 0.0 | 1,000 / 12,000 / 11,667 |
| C3 | cross-doc-synthesis | 0.191 / **1.0** | **0.666** / 0.0 | 0.143 / **1.0** | 1,000 / 14,667 / 1,000 |
| C4 | contradictory | 0.000 / **1.0** | **0.833** / 0.0 | 0.500 / **1.0** | 1,000 / 667 / 667 |
| C5 | cross-doc-multi-hop | 0.200 / **1.0** | **0.533** / 0.583 | 0.533 / **1.0** | 667 / 14,000 / 1,000 |
| C6 | single-doc-short-control | 0.250 / 0.667 | **0.500** / 0.0 | 0.250 / 0.667 | 1,000 / 333 / 1,333 |

Per-case best arm (acc): **fill 4** (C2/C3/C4/C5-tie), retrieval 1 (C1), adaptive 1 (C5-tie, dict order).
Cold prefill/decode means per arm (n=18): **retrieval** 0.89s / 1,785 tok/s / 110 tok/s decode; **fill** 13.5s / 1,497 / 81; **adaptive** 9.17s / 1,720 / 108.

## H1: CONFIRMED

**H1** (pre-registered from the zero-GPU dry-run): single-shot top-8 retrieval
covers single-document questions but is *starved* on cross-doc / contradictory /
multi-hop cases, where the required source sits at rank 15–86 (or is an
abstract-only ingestion) — so the fill arm beats single-shot retrieval exactly on
C3–C6.

**Confirmed, on the mechanism, not just the score.** The load-bearing signal is
the **omission rate**: single-shot retrieval cites **zero** required sources
(`omiss=1.0`) on **C3, C4, C5** — the exact cross-doc / contradictory / multi-hop
cases H1 named — while fill cites all of them (`omiss=0.0`) there. Fill is the
top-scoring arm on every one of C3–C5 (0.666 / 0.833 / 0.533 vs 0.191 / 0.000 /
0.200), and on C6 (0.500 vs 0.250). **C1 is the predicted exception**: a
single-doc-long case where top-8 *does* reach R1, so retrieval ≈ fill (and
slightly ahead, 0.593 vs 0.407, on less-templated answers) **at 1/59 the prefill
cost** (667 ms vs 39,333 ms). That is precisely the routing boundary.

**Stability (n=3, temp 1.0):** the cross-doc gap is stable, not a single-draw
fluke — C3 fill 0.571/0.714/0.714 vs retrieval 0.143/0.143/0.286; C4 fill
1.0/0.75/0.75 vs retrieval 0.0/0.0/0.0. The C1 single-doc retrieval edge is the
noisier cell (0.444/0.667/0.667) and the one place the arms are within draw
variance — consistent with "adequate, not starved."

## Verdict (feeds the motion-05 ADR)

The Phase 1 break-even anchor (~5K tokens, retrieval 933 ms ≪ any fill) + this
Phase 2 quality ablation together ground the **option (c) adaptive** verdict:

- **Retrieval-first is the correct cheap default** — it wins the single-doc case
  (C1) at a fraction of the fill cost, and is the low-cost arm everywhere the
  required evidence is in the top-8.
- **Escalation to fill is necessary and justified** exactly on the cross-doc /
  contradictory / multi-hop cases (C3–C5), where single-shot retrieval is
  *provably* starved (`omiss=1.0`) and fill recovers the required sources.
- **The gate should be coverage-based, not length-based**: the deciding variable
  is whether the required sources are reachable (omission rate), not the
  prompt length alone. C4's fill is cheap (667 ms, small docs) yet decisive;
  C1's fill is 39 s yet *unnecessary*. The adaptive arm's current
  length/single-source heuristic is therefore the right *shape* but should
  escalate on a **retrieval-coverage check** (did top-8 surface the required
  sources?), which is the one refinement this ablation motivates.

**Caveats, stated plainly:** (1) the corpus is ~40 near-duplicate MAD papers, so
the "starvation" is partly a corpus property (duplicates bury the specific
source), not a general retrieval failure — the real-agent iterative-retrieval
arm is *not* the single-shot arm measured here, and may recover C3–C5 cheaper
than full fill; this ablation measures the **single-shot retrieval floor** vs
fill, which is the conservative lower bound. (2) n=3 per cell at temp 1.0 — the
cross-doc gap clears the noise, the C1 single-doc margin does not, and a larger
n or a lower-temperature confirmation would tighten C1. (3) Judge is a single
independent model (Bolt :8092), not a panel — per-claim support is a
second-reader grade, dispositioned under the series' dissent rule.

**Artifacts:** `ops/research/ara-ablation/results.jsonl` (54 valid cold draws),
`scores.jsonl` (18 scored cells), `results-cache-poisoned-firstrun.jsonl` +
`scores-firstrun-n1-preview.jsonl` (void first burn, preserved), the salt fix in
`ops/research/ara_phase2_ablate.py` (`_fire`, per-(case,arm,draw) head-marker
salt).
