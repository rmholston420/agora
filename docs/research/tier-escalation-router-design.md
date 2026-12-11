# A-1 Tiered-Escalation Router — design + spike

**Provenance:** A-1's verdict (draw #32, `docs/research/tier2-existence-ablation-protocol.md`
and `ops/research/adjudications/debate-a-1/a-1-adjudication.md`): multi-agent debate is a
**three-tier escalation policy** — T0 single-agent → T1 parallel sampling + majority →
T2 adversarial debate — with **provisional thresholds** pending the four-arm calibration.
This doc specs the **router** that decides, per task, which tier to escalate to, and stages
a lean pure-Python decision spike so the experiment's output has somewhere to land.

**Status:** DESIGN + SPIKE (lane-safe, zero GPU). The spike is a *skeleton* with
provisional thresholds; the A-1 experiment is what fills in the calibrated numbers.
This is NOT production code — the router is a research-program / ops-layer decision.

## 1. What the router decides (and what it does NOT)

**Decides:** for a given task, which of {T0, T1, T2} to run — i.e. how much reasoning
budget the task is worth. This is the *cost-justification* decision A-1 makes provisional.

**Does NOT:**
- Route *within* a tier (how many seats, how many samples — that's the tier's own config).
- Be a production per-token/per-call router. The tiers are whole *pipelines* (single
  completion / k parallel completions + aggregation / a full debate run), not token routes.
  So it lives in **ops/research** (the research-program layer, like `debate_session.py`,
  `seat_telemetry.py`, `bolt_calibration.py`), not in the kernel LLM path.
- Set the thresholds from preference. The numbers are **calibrated by the A-1 experiment**
  and consumed as data; the router's logic (the decision *shape*) is what is designed here.

## 2. Real insertion points (verified against the tree)

The router wraps *existing* pipelines; it adds no new model-serving surface:

| Tier | Pipeline (already exists) | Entry point |
|------|---------------------------|-------------|
| **T0** | single strong-agent completion | the `llm` layer (`llm/sampling.py` / `llm/gateway.py`) — one `complete()` call |
| **T1** | k parallel completions + majority | a loop over `llm` completions (k=5 default per A-1) + `agreement()`; the majority/aggregation is NEW but thin |
| **T2** | adversarial debate | `ops/research/debate_session.py` (the series driver) — already built, ADR-0083 seat-enforced |

The router's only genuinely NEW code is (a) the `choose_tier` decision function and (b) a
thin **T1 aggregator** (majority-over-structured-fields) that does not exist yet. Both are
pure-Python, unit-testable, and zero-GPU.

**Why ops-layer, not kernel:** A-1 is a *research program* — the tiers are whole runs
(minutes to ~1h each), scheduled by the operator, not a latency-path decision inside the
serving loop. Putting the router in the kernel LLM path would be the wrong altitude and
would couple the debate driver (a research harness) into production dispatch. Keep it where
the other research-program harnesses live.

## 3. The decision function (spike: `ops/research/tier_router.py`)

Pure function, thresholds as **data** (a `TierPolicy`), so the A-1 experiment only has to
write numbers, not logic:

```
choose_tier(features: TaskFeatures, policy: TierPolicy) -> (Tier, reason: str)
```

**`TaskFeatures`** (computed from the task *before* any GPU is spent — this is the cheap
triage the router makes on):
- `n_boundaries` / `n_options` — how many named options or edges the task partitions.
- `difficulty` — easy / medium / hard (the A-1 pre-assigned stratification).
- `evidence_bounded` — bool (frozen source pack vs live search).
- `disagreement_risk` — est. probability the seats would land on different options
  (from the task's structural tension; high when the tension cuts both ways).

**Escalation ladder (provisional — A-1 calibrates):**
1. **T0** if `difficulty == easy` AND `disagreement_risk < policy.t0_max_disagreement`.
   (Cheap tasks with little room to disagree don't pay for sampling.)
2. **T1** if NOT(T0) AND `disagreement_risk < policy.t1_max_disagreement`
   AND NOT the task is *adversarial-by-nature* (the debate is worth it only when the
   load-bearing question is a *genuine two-sided* claim, not a lookup).
3. **T2** otherwise (hard + genuinely two-sided + bounded evidence).

**Budget guard (`route_with_budget`):** even if the ladder says T2, if the task's
estimated T2 cost exceeds `policy.max_t2_budget` for the current window, *downgrade* to T1
and record the downgrade (the A-1 "price of Tier 2" measurement). The router never *exceeds*
the matched budget the A-1 protocol fixes — it routes *within* it.

**Reason string** is mandatory (the router is an *explanation* of spend, not an oracle):
every `(tier, reason)` is logged so the A-1 per-task budget-delta table can be joined to
*why* each task was routed where.

## 4. The T1 aggregator (the only other new code)

`majority_over_fields(draws: list[dict], fields: list[str]) -> dict` — majority vote per
structured field (ties → the field is marked `contested` and the task is flagged as a T2
candidate, since "the sampled single-agent can't agree" is exactly the signal T2 exists to
resolve). Pure, testable, mirrors the "majority-of-structured-fields" the A-1 protocol names.

## 5. Calibration contract (how the A-1 experiment fills this in)

The A-1 four-arm run produces, per task and per difficulty band:
- per-tier correctness rate,
- per-tier completion-token cost,
- the C-vs-D non-inferiority verdict.

The router consumes these as:
- `policy.t0_max_disagreement`, `policy.t1_max_disagreement` ← set at the disagreement
  level below which T1 does NOT beat T0 (from B-vs-A in the A-1 run).
- `policy.max_t2_budget` ← Arm D's per-task total (the ±10% budget-match anchor).
- the escalation *shape* (ladder) is validated/refuted by whether T2's advantage
  concentrates in the hard + contested band (it should, if A-1's tier claim holds).

If the A-1 run collapses to two tiers (C ≈ D), the router simplifies: T2's rung is
*removed* and the ladder becomes T0/T1 only — the spike already models that (T2 is a data
rung, not hard-coded structure).

## 6. Deliverable + test

- `ops/research/tier_router.py` — the spike (Tier enum, TierPolicy dataclass, `choose_tier`,
  `route_with_budget`, `majority_over_fields`, `--self-test`).
- Design doc (this file) committed alongside.
- The spike's `--self-test` asserts the ladder on a few hand-checked feature vectors
  (easy/low-disagreement → T0; medium/two-sided → T1; hard/contested → T2; budget cap
  downgrades T2→T1) — zero GPU, runs in `make`-style CI if wired.
