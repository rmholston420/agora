> **CORRECTED 2026-12-26 (operator): Agora uses only Hermes Agent. No OpenHands, no mini-swe, no mcl-lab engine. The agent for EXP REQ 16 is `hermes -p coder -z` run in the seeded repo dir (same harness pattern as EXP REQ 13), followed by FAIL_TO_PASS/PASS_TO_PASS test execution. The mcl-lab framing below is superseded — only the seed materialization, instance adapter, and evaluation core carry over. Remaining build: the Hermes driver + per-repo test execution.**

# EXP REQ 16 Blocker 1 survey — SWE-bench runner in mcl-lab (2026-12-25)

Scope of the blocker (from `docs/research/exp-req-16-scope.md`): the
tuning run needs per-config pass rates on the frozen 30-instance
tuning set, which is a SWE-bench-500 subset. `exp_req_16_multiconfig.py`
is config-agnostic and ready; the missing piece is a runner that
executes SWE-bench instances through mcl-lab.

## What exists (verified 2026-12-25)

- `mcl-lab/src/mcl/adapters/mini_swe_engine.py` — mini-swe-agent
  2.4.6 engine implementing the frozen `ExternalEngine` contract
  (prepare/start/capability/validate_environment). Task input is a
  plain dict keyed by `task_id`; budgets via `SharedBudgets`.
- `mcl-lab/src/mcl/adapters/agent_container.py` — podman container
  supervision (hold container per run, `podman cp` seeding, image
  `mcl-agent-runtime:1.0.0`).
- `mcl-lab/src/mcl/adapters/openhands_engine.py`,
  `hermes_engine.py` — other engines on the same contract.

## What is missing (Blocker 1, narrowed)

- No SWE-bench instance loader: no code anywhere in mcl-lab maps a
  SWE-bench instance (repo/commit, base_commit, problem_statement,
  FAIL_TO_PASS / PASS_TO_PASS) onto the `task_id` dict the engine
  expects.
- No evaluation harness: nothing applies a test patch, runs the
  FAIL_TO_PASS / PASS_TO_PASS suites, and records pass/fail per
  instance.
- No SWE-bench-500 dataset pin in mcl-lab (grep for `swe-bench` in
  mcl-lab Python: zero hits).

## Unblocking path (estimated)

1. Instance adapter (~150 lines): SWE-bench JSONL → engine task dict
   (problem statement, base commit, repo checkout spec).
2. Evaluation harness (~200 lines): apply test patch, run targeted
   tests in the hold container, parse results into pass/fail.
3. Pin the dataset + the frozen 30-instance tuning subset in the
   manifest (already exists in `docs/research/exp-req-16-manifest.json`).
4. Wire `exp_req_16_multiconfig.run_multi_config` runners to the
   mcl-lab engine via container arms (both globals patched:
   `NETWORK_MODE='slirp4netns'`, scored image pin).

Until 1–2 land, the EXP REQ 16 tuning-run fire stays blocked; the
ρ module and multi-config driver are fixture-proven and wait.
ETA for the unblock build: ~1 day, CPU-only, no GPU.
