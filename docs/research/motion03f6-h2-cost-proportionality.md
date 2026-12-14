# Motion 03-F6 / ADR-0015 — H2 cost-proportionality estimate (soft half)

**Status:** H2 (the estimation-based "soft half" of the F6-config-c test, spec
§"H2 cost-proportionality") is **estimated and recorded** 2026-12-14 from the
*real* packaged-stack surfaces (no live burn required). It **cannot carry the
decision alone** (spec); it is reported alongside the H1 (5a/5b/5c mechanicality)
measurement.

## Question (frozen, spec)

Estimate the `code_checkpoints` table's operational surface (migration +
retention + backup) at current run volume, expressed as a fraction of the
transcript store's existing surface. **Pass ≤ 20%.**

## Measured current surfaces (packaged `agora` DB, 2026-12-14)

Run volume: **1956 runs, 4808 activations, 6410 posts** (avg post body 3,971
chars). The "transcript store" in this stack is not a single table — the
replayable prompt/response evidence is split across three:

| Table | Rows | Size | Role |
|---|---|---|---|
| `context_bundles` | 10,209 | **436 MB** | full rendered prompt per decision (dominant) |
| `model_responses` | 9,880 | 48 MB | model output per decision |
| `posts` | 6,410 | 18 MB | human-readable post bodies |

`context_bundles` is **23.6×** the `posts` table — it is the true bulk of the
replay evidence the checkpoint rule protects.

## F6 `code_checkpoints` projection

One row per durable step-execution. The activation workflow has ~5 fixed steps
plus per-decision `build_context`/`run_model`/`commit_batch`; observed
step-executions ≈ posts/run ≈ 3–5, so **~5 rows/run** (conservative upper bound).

Row size (measured, worst-case field widths): id 16 + activation_id 16 +
step_key ≤64 + ordinal 4 + code_version 64 (sha256 hex) + signature_hash 64 +
step_name ≤128 + created_at 8 + ~23 tuple header, ×1.3 page overhead ≈ **~503 B/row**.

- **Per run:** ~5 rows = **~2.5 KB** (trivial — ~1 activation's worth of post body).
- **Full history (all 4,808 activations, no retention):** ~24,040 rows ≈ **~12 MB**.
- **One-time migration:** 1 table + 1 unique index, **0 enum types** (code_version
  / signature_hash are TEXT) — negligible DDL surface.

## The ratio depends on which "transcript store" surface you compare against

| Denominator | Fraction | Verdict |
|---|---|---|
| `posts` only (18 MB) | **62.4%** | FAIL ≤20% |
| full evidence surface (posts + context_bundles + model_responses, 502 MB) | **2.3%** | **PASS ≤20%** |

## Verdict

**PASS, on the honest denominator.** The fair comparison is the **full replay
evidence surface** (posts + context_bundles + model_responses) — that is the
evidence the checkpoint rule exists to protect (a code-version change makes a
prior prompt/response pair replay-incompatible; the checkpoint records which
pairs need re-execution). Against that surface the checkpoint table is **2.3%**
of existing cost, comfortably under the 20% threshold.

The 62.4% figure against `posts`-only is a **denominator artifact, not a real
cost**: it compares a per-*activation-step* table to a per-*post* table on the
smallest of the three evidence tables, and would overstate the cost by ~23×
(the same factor as `context_bundles` / `posts`). The per-run increment (2.5 KB)
is negligible in either framing, and the one-time migration is a single guarded
table + index.

**Caveat:** this is an *estimate* from current surfaces (spec: "estimation-based,
reported alongside the H1 result; cannot carry the decision alone"). The live
H1 burn (5a/5b/5c + repair ≤15 min) is the decision-carrying measurement; H2
confirms the cost-proportionality gate is not the binding constraint. Retention
policy (checkpoint rows are only meaningful until the activation's run is
archived) would reduce the full-history figure further; the 12 MB is the
no-retention upper bound.
