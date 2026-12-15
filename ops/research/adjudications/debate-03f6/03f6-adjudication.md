# Debate 03-F6 adjudication — ADR-0015 option (c) reconciliation-rule live wiring

Motion 03-F6 (D3 axis, follow-on): wire the run-status store's code-version
reconciliation rule (option (c), spec `motion03f6-reconciliation-mechanicality-spec.md`)
into the live path and measure its operational cost (H1) alongside the
estimation-based cost-proportionality half (H2). Both halves must pass for (c)
to advance.

**Status: CLOSED — H1 LIVE BURN PASS / ADVANCE (re-fire fired 2026-12-15
21:30–21:35 local, 307s end-to-end, room `01a27789-9f23`, run `01a27789-a475`;
H2 PASS 2.3% ≤ 20% per the §H2 block). Both halves pass → option (c) ADVANCES.**
Measured (honest, direct-SQL verified): n_5a=1, n_5b=1, n_5c=0,
n_repaired=1, worker verdict ADVANCE, repair wall 0s ≤ 900s bound; the recovery
reconcile flagged the widened `run_model_step`, invalidated its DBOS checkpoint,
and the recovery replay re-executed exactly that step (activation
`01a27789-a7a8`), then the run drained to 6/6 completed.

**Burn 1 (2026-12-15 19:12) was measurement INVALID** (n_5a=0, n_repaired=0):
two live-vs-hermetic divergences, neither an F6-core failure — (1) the
worker's `executor_id` was random per launch (`runtime/worker.py:123`) so
`recover_workflows_async([executor_id])` (`:309`) could not see the prior
process's PENDING workflows after a `docker restart` (`recovered=0`); (2) the
mid-run restart landed ~21s after the seats' `build_context` rows, before the
~110s `run_model` call completed, so no `run_model_step` checkpoint row existed
to flag even with recovery fixed. **FIX LANDED 2026-12-15 (commit 70edbf6,
operator-authorized): A1 stable executor id** (`AGORA_EXECUTOR_ID` compose
lever, deterministic default `agora-app-worker`, hostname-stable fallback) +
**A2 driver gate** (mid-run change lands only AFTER a `run_model_step`
checkpoint row exists for a still-in-flight seat) + **fail-closed A1 guard**
(executor id asserted stable across the mid-run restart; empty/changed aborts
before the GPU burn). The re-fire proved the fix live: A1 baseline
`executor=agora-app-worker`, guard OK, A2 gate "1 run_model row(s), 3 seat(s)
still in flight", and the recovery pass fired (flagged/invalidated/repaired at
02:31:10). Driver read-path bug found in the aftermath: `F6_READ_SQL` scoped by
`payload->>'room_id'`, but the 5a/5c event payloads carry `activation_id` only
(worker-side emitter is DO-NOT-MODIFY) → first-pass artifact reported n_5a=0;
read path fixed (activation→room join), honest n_5a=1 by direct SQL. Verdict
unaffected (ADVANCE rests on n_repaired=1; FLIP needs flagged>max_reexecute or
5c≥2). Bolt second opinion on the live artifact: agrees_with_primary=True,
verdict consistent with criteria (its n_5a=0 dissent is the artifact's own
stale-field read, superseded by the corrected artifact + direct SQL). Evidence:
`f6_live_burn_result.json` (re-fire) + `03f6-bolt.json`.**

## The frozen rule (mechanical core, in-tree)

- `src/agora/core/reconciliation.py` — `reconcile()` (hash mismatch → flag →
  re-execute flagged steps, bounded `MAX_REEXECUTE=1`; store authority stands
  for non-flagged), `code_signature_hash()`, `detect_by_name()` (deliberately
  insufficient detector), `verify_control()`, frozen ADVANCE/FLIP thresholds.
- Pre-registered F6 control (03-adjudication.md §41-43): widen
  `run_model_step`'s signature in place — hash-detectable (flag → re-execute),
  name-undetectable (no false flag on a same-name rename).
- Decision rule: 0 flagged = no action; ≤ max_reexecute flagged = ADVANCE;
  > max_reexecute flagged = FLIP (operator trust decision, 5c).

## H1 mechanicality — hermetic evidence (COMPLETED 2026-12-14)

The rule's semantics are isolated as pure domain logic so the live burn
measures only operational cost (5a/5b/5c), not logic:

1. **9/9 frozen unit tests** (`tests/unit/test_reconciliation.py`): F6 control
   isolation (hash-detects=True, name-detects=False), the 1-step F6 scenario
   (ADVANCE, 5c=0), determinism on re-run, the >max_reexecute FLIP (5c=1),
   no-op / no-checkpoint cases. All green.
2. **3/3 integration scenarios** (`tests/integration/test_f6_code_version.py`,
   hermetic scratch :5435, real fake-mode worker SIGKILLed at
   `domain_committed` + in-process DBOS recovery):
   - (a) same-code crash/recovery → **0 flagged, 0 re-executed** (no-op path);
   - (b) one-step code change (the F6 control) → **ADVANCE, exactly one
     re-execution** of `run_model_step` (ordinal 3), hash-detectable &
     name-undetectable per `verify_control`;
   - (c) >max_reexecute change → **FLIP** (5c trust decision ≥1, no
     invalidation, store authority stands).
3. **Migration proof** (fresh scratch DB): `alembic upgrade head` →
   `alembic_version = f6cons` (single head); `code_checkpoints` present, 7/7
   columns match the ORM (id/activation_id/step_name/step_key/ordinal/
   code_version/signature_hash, types + nullability).

These prove the rule WORKS as frozen. They do NOT yet measure the operational
cost (5a/5b/5c event volumes + repair wall-time) on the packaged stack —
that is the live burn's job, and the only live-measured term.

## H2 cost-proportionality — PASS (2.3% ≤ 20%)

`motion03f6-h2-cost-proportionality.md`, measured from the real packaged
surfaces (no live burn): `code_checkpoints` ≈ 12 MB full-history (4,808
activations × ~5 rows ≈ 2.5 KB/run) vs the 502 MB full replay-evidence
surface (posts 18 MB + model_responses 48 MB + context_bundles 436 MB) =
**2.3%** against the honest denominator (the evidence the checkpoint rule
protects). Comfortably under the 20% threshold. The posts-only denominator
(62.4%) is the wrong one — `context_bundles` (23.6× posts) is the true bulk.

**H2 is CLOSED.** The live burn therefore measures only H1.

## H1 operational cost — LIVE burn (PENDING, operator-gated)

- Driver: `ops/research/f6_live_burn.py` — 12-point fail-closed pre-flight
  (mirrors launch_debate.sh + the pre-GPU-burn protocol), `--dry-run` proven
  exit 0 (12/12 GO on 2026-12-14), `preflight` subcommand, and the fire path:
  inject the 7 committed F6 files (commit `dbaa9bc`) + the `f6cons` migration
  into the worker site-packages, recreate worker+searxng with
  `AGORA_FEATURE_F6_CODE_RECONCILE=true` (entrypoint migrates packaged PG
  `b9c7a2e4d1f0` → `f6cons`), start a run, mid-run step-3 code change (the
  F6 control), in-process DBOS recovery, read 5a/5b/5c + repair wall-time.
- Repair wall-time bound: **15 min** (the frozen rule).
- Measured fields: 5a = `f6.reconciliation_flagged`, 5b =
  `f6.repair_invalidated`, 5c = `f6.reconciliation_trust_decision`
  (`global_audit_events`, `actor_id='f6-reconcile'`).
- Estimate: ~2 h live burn + ~1 h post-processing. `< 8 h → GO under GPU hold
  semantics; 12-pt pre-flight applies (full, debate-shaped harness).`

### FINALIZE-ON-EXIT (fill after the live burn fires)

- [ ] 5a / 5b / 5c counts + repair wall-time
- [ ] Frozen verdict (ADVANCE / FLIP / no-action) per the rule
- [ ] Bolt second opinion on the live result artifact (this doc §"Bolt")
- [ ] ADR-0015 status line updated per the frozen rule
- [ ] Commit: results-only (H2 already closed; hermetic evidence at `746dfd2`)

## Bolt second opinion (auditor lane :8092)

**Verdict: SUPPORTED** (Bolt-E4B, :8092, 2026-12-14, temp 0.1, n=1 draw, 54s).

- **Evidence sufficiency:** The hermetic evidence (9/9 unit + 3/3 integration +
  migration proof) is sufficient to establish the frozen rule WORKS as designed,
  even with the live operational-cost measurement pending. No material aspect of
  the rule's functionality is missing from the hermetic set.
- **H2 reasoning:** The full replay-evidence surface denominator (502 MB) is
  sound — the checkpoint cost must be measured against the total evidence volume
  it protects, not posts alone. The posts-only 62.4% wrongly ignores
  `context_bundles` (23.6× posts), the true bulk.
- **Live-burn design risks:** Top threats = (1) environmental noise on the 15-min
  repair wall-time bound, (2) mid-run code-change + feature-flag flip triggering
  state transitions outside the frozen rule's scope. Design is adequate: the
  12-point fail-closed pre-flight and the bounded repair wall-time mitigate both.
- **Overall:** SUPPORTED — mechanical correctness is proven by comprehensive
  hermetic testing, H2 is satisfied; the pending live burn is a necessary,
  low-risk validation of operational cost only.

## LFM3 second opinion (LFM3-1.7B-QAD-Q4, :8097 CPU lane — independent family)

**Verdict: PARTIAL** (free-text mode; `finish=stop`, ? prompt tokens). Note: this DISSENTS from the Bolt SUPPORTED above — two independent families disagree, which is the highest-value configuration. Full audit in `docs/research/second-opinion/03f6-lfm3.json`.

<details>
<summary>LFM3 opinion (verbatim)</summary>

VERDICT: PARTIAL

Claims:
- H2 cost‑proportionality is satisfied at 2.3% (12 MB code_checkpoints vs 502 MB replay‑evidence) and under the 20% threshold; hermetic unit, integration, and migration tests prove the frozen rule works as designed.
- Bolt second opinion rates the overall outcome SUPPORTED for mechanical correctness, cost proportionality, and design adequacy.

Dissent:
- H1 live‑burn operational cost is still pending: the 2‑hour F6 config‑c live burn is operator‑gated and not yet fired, so we cannot verify event counts (5a/5b/5c) or that repair wall‑time stays within the 15‑min bound; details of `ops/research/f6_live_burn.py`, pre‑flight exit status, and commit hashes are unverified in the provided text.

Alternative:
- The debate underweighted risks such as environmental noise on the 15‑min repair window, mid‑run code changes triggering state transitions outside the frozen rule’s scope, and the outsized size of `context_bundles` (23.6× posts) that dominate total evidence volume.

Overall:
- Hermetic testing confirms the rule’s logic and H2 is met, but because H1 remains unmeasured due to the operator‑gated live burn, motion 03‑F6 option (c) cannot be fully advanced; thus the verdict is partial rather than fully supported.

</details>
