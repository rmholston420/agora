# INT-EV-07 — GAL evidence layer validation record

Date: 2026-12-25
ADR: ADR-0093 (Accepted 2026-12-25, `50ea48d`)
Packets: INT-EV-00 audit (`ce1d5f0`) · INT-EV-01 ADR/amendment
(`b267820`, `50ea48d`) · INT-EV-02 schema (`16d23b9`) · INT-EV-03
appraisal (`2df84bc`) · INT-EV-04 dependency (`<INT-EV-04 commit>`) ·
INT-EV-05 statistics (`<INT-EV-05 commit>` + fixture fix) ·
INT-EV-06 API/synthesis (`<INT-EV-06 commit>`)

## Gates

| Gate | Command | Result |
|---|---|---|
| Lint | `ruff check src tests` | All checks passed |
| Format | `ruff format --check src tests` | 343 files already formatted |
| Types | `mypy src/agora` | Success: no issues (all modules) |
| Tests | `pytest -q` (full backend) | see below |

## Full-suite result

`pytest -q` — **3384 passed, 24 deselected, 10 warnings in 292.88s**
(PIPESTATUS `0 0 0`; full run after INT-EV-07 contract fixes).
Per-slice runs during construction: appraisal 9 passed; dependency 4
passed; statistics 10 passed; API/synthesis 30 passed;
affected-contract set 47 passed.

## What was validated

- Additive schema: migration `ev0093` upgrades/downgrades cleanly on a
  disposable database; ORM metadata and migration table counts agree
  (105 tables at `ev0093` head).
- Appraisal: pure core verdict derivation + service supersession and
  blind masking; API propose/list gated by
  `AGORA_FEATURE_EVIDENCE_APPRAISAL`.
- Dependency: cycle rejection, basis-required verified edges,
  verified-path independence, stale claim-version propagation.
- Statistics P1–P4: exact Dirichlet-multinomial, beta-binomial,
  exact uniform-interval temporal order, grouped sensitivity;
  approval-gated execution; durable `agora-statistics` queue;
  replay-safe `execute_model_run_job`.
- API: appraisal/dependency/statistics routes registered and
  allowlisted in the OpenAPI contract; synthesis validation gates
  supported findings on `critical`/`unsupported` appraisal verdicts.

## Known limitations / pending

- P5 / PyMC statistics remain **blocked** pending dependency/lockfile
  review (ADR-0093). P1–P4 are pure Python.
- Lockfile review completed 2026-12-25: `uv add scipy>=1.14 pymc>=5.20
  arviz>=0.19` resolves against the current lock with +23 packages and
  0 existing versions changed (numpy already 2.5.5). The addition was
  reverted — adoption stays gated on a reviewed P5 model, per spec.
- DBOS queue dispatch under a launched worker is now verified for the
  `agora-statistics` queue (`test_statistics_dbos_e2e.py`): real
  `DBOS.launch()` dispatch, persisted result, replay-safe re-enqueue.
  Gather/experiment queues remain plain-core + enqueue-seam verified only.
- A separate Hermes verification pass is not independent human
  scientific review (ADR-0093 §1). Human scientific review and
  operator approval gates for rubric/model definitions are unchanged;
  definitions ship `unapproved` and never execute until approved.
- Feature flags `AGORA_FEATURE_EVIDENCE_APPRAISAL` and
  `AGORA_FEATURE_STATISTICS` default to off.
