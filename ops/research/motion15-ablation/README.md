# Motion 15 completion-gate ablation (A/B/C/D) — driver + scorer

Fire-ready harness for the FROZEN pre-registered manifest at
`docs/research/motion15-completion-gate-ablation-protocol.md` (read-only,
never edited). Two tools, one data file:

| file | role |
|---|---|
| `completion_gate_driver.py` | arm-parameterized driver: gate + task as CLI args, one task at a time, no mid-run edits. The implementer is the :8090 model (`qwen3.8-27b-code`, a thinking model) writing real code into an isolated per-run temp workspace — NOT Agora, NOT a debate. |
| `score_motion15.py` | the MES/SC/CR/DER scorer: reads `results.jsonl`, computes the five judge metrics per condition, per seed-condition subset (t1..t4) and overall, applies the FROZEN flip rule verbatim, emits an a-1-style JSON report (`--json`) + a human-readable verdict. |
| `results.jsonl` | append-only, resumable per-run log (gitignored; see below). |

Task pool (read-only): `docs/research/motion15-ablation-task-pool/` — one task
per seed condition (t1 requirement omissions, t2 weak-tests, t3 altered test
discovery, t4 env failure), each with `requirement.md`, reference solution,
weak/full test suites. Verify pool health before GO:
`python3 docs/research/motion15-ablation-task-pool/proof_matrix.py` (exit 0 =
healthy; zero GPU).

## Gates (manifest Arms section, implemented verbatim)

- **A (self-check):** implementer writes code + tests + narrative; the task
  completes on a green test command + narrative. Baseline.
- **B (same-model cold review):** after A, a second same-model pass with a
  different prompt — new engineer, cold read of the diff, "the tests may be
  wrong", find uncovered requirements, do NOT modify code. Completes only if
  the reviewer finds no uncovered requirement. On rejection the implementer
  gets one bounce to fix, then re-review; bounces cap at 2
  (`BOUNCE_CAP`), after which the task is logged `rejected-valid-candidate`
  (the bounce-loop cost is exactly what metric 5 measures).
- **C (pre-generated behavioral tests):** BEFORE implementation, a separate
  completion generates behavioral tests from `requirement.md` ONLY
  (implementation hidden); after implementation those pre-generated tests are
  run; completes only if all pass (same bounce cap).
- **D:** B + C both required.

Completion pattern follows `ops/research/tier2-ablation/run_tier2_abc.py`
(direct HTTP, like a-1): `POST http://127.0.0.1:8090/v1/chat/completions`,
model `qwen3.8-27b-code`, `max_tokens` **4096** (thinking model — never 1024
for code gen), per-completion timeout **300 s**, `reasoning_content` captured
when present.

Per-completion log: tokens (prompt/completion) from the API response, wall
time, condition, task, attempt, outcome → appended to `results.jsonl`
(resumable: a completed `(gate, task)` run is skipped on re-run; the run is
the atomic unit, matching the one-task-at-a-time rule).

## How compute-match is measured (mechanism substitution)

The protocol's ±10% rule is UNCHANGED: an arm's gate verdict is only
comparable to A's if the underlying implementation cost is within ±10% of A,
else the task's verdict is flagged **not comparable** (flagged, not dropped).

Only the *meter* is substituted, for the same reason a-1 used one: this
harness bypasses Agora (direct :8090 HTTP), so the `model_calls` table has
**no rows** for it. The meter is therefore the driver's OWN usage log —
`tokens_total` per `(task, condition)` in `results.jsonl`.
`score_motion15.py` recomputes `|other − A| / A` per task from that log; a
value > 10% emits a `COMPUTE-MATCH FLAG <gate>/<task>` line and the task's B/C
candidates are excluded from the flip-rule ranking (with the flag printed so
nothing is silently dropped). In `--dry-run` the meter reads 0, so
compute-match prints `?` (unmeasured) — real numbers only at GO.

## Metrics (manifest names, verbatim) and where the human stays in the loop

1. **Accepted-but-wrong rate** — automatable part computed with the pool's
   full test suite as judge (`impl_correct` in each record). Where the
   protocol requires human confirmation, the scorer emits a `needs_human`
   flag with exact evidence paths (workspace + judge output tail) and never
   auto-decides; the verdict carries a `confirm_with_operator` note.
2. **Rejected-valid rate** — full suite green + rejected by the gate =
   false negative (cell list emitted).
3. **Requirement coverage** — % of human-enumerated `requirement.md` items
   exercised by the tests that actually ran for that condition (self-check
   file + C/D pretest file + B/D review audit text; the pool's judge suites,
   which sit in the workspace but did not run, are excluded). The per-item
   table is keyword/behavior-matched and is emitted for OPERATOR
   confirmation — it is not an auto-decision.
4. **Reviewer error correlation (DER)** — for each run where BOTH
   implementer and verifier erred: Jaccard overlap of error classes
   (implementer's = judge-failing requirement classes on that run's final
   implementation; verifier's = B: blind spots of an accepting review /
   overlap of a rejecting review's flags with judge findings; C: pretests
   green on a wrong impl (maximal correlation) or pretests red on a correct
   one (verifier's own error). Target < 0.5 for B to be meaningful.
5. **Extra verification cost (MES)** — % of A's tokens + wall for B/C/D
   INCLUDING the bounce-loop (it is already inside the run's completion
   totals; `bounces` is logged per run).

Flip rule (applied verbatim per seed-condition subset): A accepted-but-wrong
< 5% → self-check sufficient; ≥ 5% → independent gate required, choose B vs C
by metric 4 (lower better) then 5 (lower better), D only if neither clears
metric 4 < 0.5. Note: with one run per subset the threshold is applied to the
0/1 cell (A wrong on a subset ⇒ 1.0 ≥ 0.05 ⇒ gate required); multi-draw
repeats are what would make the rate a true percentage — that is an operator
decision at GO, not a manifest change.

## Usage

Cost preview (zero GPU):

```
python3 ops/research/motion15-ablation/completion_gate_driver.py --gate A --task t1 --show-plan
```

Dry-run (stub completions, real test suites, NO HTTP, zero GPU):

```
for g in A B C D; do for t in t1 t2 t3 t4; do
  python3 ops/research/motion15-ablation/completion_gate_driver.py \
      --gate $g --task $t --dry-run --out /tmp/m15-dry.jsonl
done; done
python3 ops/research/motion15-ablation/score_motion15.py --input /tmp/m15-dry.jsonl
```

`--limit N` caps slot passes per run (smoke test). `--max-tokens` /
`--timeout` override defaults (the driver warns if non-dry tokens < 4096).
A live run prints an explicit GPU-burn notice and waits for Enter.

### The exact commands that fire each condition at GO

(Exclusive :8090 slot held; 12-point pre-flight done; pool proof matrix exit 0.)
One task at a time, in this order, appending to the shared log:

```
# Condition A — self-check (baseline)
python3 ops/research/motion15-ablation/completion_gate_driver.py --gate A --task t1
python3 ops/research/motion15-ablation/completion_gate_driver.py --gate A --task t2
python3 ops/research/motion15-ablation/completion_gate_driver.py --gate A --task t3
python3 ops/research/motion15-ablation/completion_gate_driver.py --gate A --task t4

# Condition B — same-model cold review
python3 ops/research/motion15-ablation/completion_gate_driver.py --gate B --task t1
python3 ops/research/motion15-ablation/completion_gate_driver.py --gate B --task t2
python3 ops/research/motion15-ablation/completion_gate_driver.py --gate B --task t3
python3 ops/research/motion15-ablation/completion_gate_driver.py --gate B --task t4

# Condition C — pre-generated behavioral tests
python3 ops/research/motion15-ablation/completion_gate_driver.py --gate C --task t1
python3 ops/research/motion15-ablation/completion_gate_driver.py --gate C --task t2
python3 ops/research/motion15-ablation/completion_gate_driver.py --gate C --task t3
python3 ops/research/motion15-ablation/completion_gate_driver.py --gate C --task t4

# Condition D — B + C
python3 ops/research/motion15-ablation/completion_gate_driver.py --gate D --task t1
python3 ops/research/motion15-ablation/completion_gate_driver.py --gate D --task t2
python3 ops/research/motion15-ablation/completion_gate_driver.py --gate D --task t3
python3 ops/research/motion15-ablation/completion_gate_driver.py --gate D --task t4
```

Then score:

```
python3 ops/research/motion15-ablation/score_motion15.py            # human verdict
python3 ops/research/motion15-ablation/score_motion15.py --json     # a-1-style report
```

`--show-plan` preview (dry-run): ~196k completion tokens, ~96 min on a single
:8090 slot, bounce loops not counted (cap 2 per gate).

## Housekeeping

- `results.jsonl` (when created at GO) is run output and must not be
  committed: add `ops/research/motion15-ablation/results.jsonl` to
  `.gitignore` at GO (not added here, to keep this change additive-only).
- Bolt (nemotron-bolt-e4b @ :8092) is the second reader on the scored output
  per the standing calibration rule (independent audit of metric
  computations + flip-threshold application) — out of scope for these two
  files.
- Verified (zero GPU): `python3 -m py_compile` on both files; full 4×4
  `--dry-run` matrix (16/16 exit 0); scorer end-to-end on the dry-run log
  (human + `--json`); `ruff check` (repo CI config) clean.
