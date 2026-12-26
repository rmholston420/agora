> **CORRECTED 2026-12-26 (operator): Agora uses only Hermes Agent. No OpenHands, no mini-swe, no mcl-lab engine. The agent for EXP REQ 16 is `hermes -p coder -z` run in the seeded repo dir (same harness pattern as EXP REQ 13), followed by FAIL_TO_PASS/PASS_TO_PASS test execution. The mcl-lab framing below is superseded — only the seed materialization, instance adapter, and evaluation core carry over. Remaining build: the Hermes driver + per-repo test execution.**

# EXP REQ 16 — SWE-bench harness integration plan (2026-12-24)

Problem: tuning instances are SWE-bench entries (`repo`,
`base_commit`, `version`); the live runner needs a real eval
harness. No SWE-bench eval code exists in `~/dev/agora` or
`~/dev/mcl-lab`. Dry-run plumbing is complete
(`ops/research/exp_req_16_tuning_run.py`, seal verify GREEN).

## Options

1. **Upstream SWE-bench harness (recommended).** Vendor the
   `swebench` package + its Docker eval images; drive it from a
   thin adapter: clone repo at `base_commit` → agent container
   (patched `IMAGE_NAME=mcl-agent-runtime:3.0.0`,
   `NETWORK_MODE=slirp4netns`) produces a model patch → harness
   applies test patch, runs `FAIL_TO_PASS`/`PASS_TO_PASS` → exit
   0/1 by FAIL_TO_PASS, other = infra. Cost: image pulls per
   instance family (~1–3 GB each), harness version pinning.
   Estimate: 1–2 days build + 1 smoke instance.
2. **Custom minimal eval.** Re-implement per-instance test
   selection from the SWE-bench dataset JSON. Cheaper to start,
   but test-command extraction is per-repo fragile and risks
   silently wrong PASS/FAIL — exactly the vacuous-green class
   this program exists to catch. Not recommended.
3. **Defer.** Keep EXP REQ 16 fire-last; revisit after C2 v2 and
   Leg 2 draw 3 land. Zero cost now, zero evidence.

## Adapter contract (fixed by tuning_run.py)

Runner command receives `instance_id` as final argv; exit 0 =
passed, 1 = task-failure, any other = infra. The adapter must
resolve `instance_id` → manifest entry (repo/base_commit/version),
never touch the sealed held-out file, and pull diagnostics
(`.mcl_stderr`, events, usage) host-side before container teardown.

## Gates before any fire

Seal verify GREEN → single-instance smoke (exit code matches
harness verdict by hand) → 30-instance tuning fire, exclusive
:8090. Do not substitute a fixture-style runner.
