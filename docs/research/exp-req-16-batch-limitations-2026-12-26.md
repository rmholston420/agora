# EXP REQ 16 — known limitations of the 2026-12-26 batch

Recorded while config_a was running; nothing here changes the
frozen verdict criteria (docs/research/exp-req-16-verdict-criteria-2026-12-26.md).

1. **No token capture.** The Hermes driver does not pass
   `--usage-file`, and neither `live_runner` nor `tuning_run`
   records tokens or per-instance wall-clock. Therefore
   `exp_req_16_rho.compute_gate` (the ±10%-of-median cost check)
   cannot run on this batch. Compute-matching rests on design
   alone: same model, same prompt, same profile, single
   `--reasoning` axis. Fix for the next burn: pass
   `--usage-file` in the driver, record `total_tokens` per
   instance in the `--out` artifact. Do not patch mid-batch —
   token data would then exist for config_b/c only.

2. **Two different "rho"s.** The scorer's ρ is instance-level
   config sensitivity (first-attempt outcome differs across
   configs). `exp_req_16_rho.compute_rho` is Spearman correlation
   between local-30 and public SWE-bench-500 pass rates — a
   different question requiring public500 rates that do not exist
   for `--reasoning` variants. The verdict doc must not conflate
   them.

3. **config_a log is end-of-run.** The batch loop was launched
   before the incremental `--out` flag existed; config_a results
   print only when it finishes. Configs b/c still use the same
   loop command, so they get no `--out` either. The scorer parses
   the printed lines, which is sufficient, just less durable.

4. **2317 rows are infra by design.** `psf__requests-2317` has no
   earned preset (131/133 P2P, live-network artifacts) and is
   excluded from rates per the frozen criteria.

5. **CPU servers on 8101–8103** (cpubench, `-ngl 0`) share cores
   with batch env builds. No GPU contention with :8090; wall-clock
   per instance is inflated, pass/fail is unaffected.
