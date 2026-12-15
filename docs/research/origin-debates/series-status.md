# Origin-debates series: status + close protocol

Series: 5 deep-arm (6 seats × 6 nudges) origin debates on the packaged
Agora stack. Fire order: Uralic → Yeneseian → Ket → Altaian → Ashina.
Started: 2026-12-12 ~15:07 UTC (Uralic re-fire; first fire was killed —
see `uralic-postmortem-2of6-seats.md`).

## Live chain (how the 5 fires happen)

- **Supervisor**: `ops/research/debate_serial_supervisor.sh` (committed
  `c166e36`) — waits for Uralic to terminate, verifies it, then chains
  motions 2–5 via `launch_debate.sh` (full 12-point fail-closed
  pre-flight per fire). **Fail-closed + resumable**: any failure → stops,
  writes `ops/research/motions/STOP-<motion>.flag`, exits; a motion whose
  `ops/research/adjudications/debate-<motion>/state.json` exists is skipped.
  Log: `~/.hermes/cache/scratch/debate-series-supervisor.log`.
- **Watchers**: 10-min DB ticks + stall/ceiling tripwires; pings on
  `FIRE / VERIFY OK / ADVANCE / STOP / SERIES COMPLETE`.

Per-debate verify gate (supervisor): launcher rc==0 AND
`runs.state='completed'` AND **6/6 distinct seats fired** AND room archived.

## Per-debate CLOSE protocol (run after each completes)

1. `bash ops/research/close_debate.sh <motion-id> <room-id> <run-id>` —
   seat-agnostic (builds the seat map live from `room_members`), emits the
   paste-ready close block + G5 citation/self-correction scan.
2. **Adjudication** (per user protocol): compare the synthesized result
   against the gold-standard Perplexity results in
   `goldstandard_simulated_origin_debates.md`; write the adjudication under
   `ops/research/adjudications/debate-<motion>/`.
3. **Bolt second opinion** (CPU :8092 — parallel-safe):
   `uv run python ../ops/research/second_opinion_bolt.py --motion <ID_STRING> --artifact <ABS adjudication>`
   (from `backend/`; slug-safe `--motion`). Per the calibration rule a Bolt
   FALSE is actionable only with (a) code-level attribution + (b) committed
   fix + (c) named re-test; claim grades (~89% supported) are the reliable
   signal, overall FALSE (~48%) is a noisy dissenter.
4. Log the row in `bolt_calibration_log.py` → `docs/research/bolt-calibration-log.md`
   (rebuildable; re-run after each close).
5. Commit + push: close block + adjudication + metrics bundle
   (`<motion>-{transcript.md,state.json,metrics.json}` land under
   `ops/research/adjudications/debate-<motion>/`).

## Run registry (fill in as they close)

| # | motion | room | run | elapsed | seats | completion_tok | state |
|---|--------|------|-----|---------|-------|----------------|-------|
| 1 | uralic-origin | 01a26b05-bdea-7a4c-823b-4dc780bdb489 | 01a26b05-bfe9-7659-84ac-97b19546f328 | 10061s (2.8h) | 6/6 (in_seat 1.0, crosstalk 0, drift 0, n=66) | 4,680,906 total | **CLOSED** — judge SUPPORTED; gold-standard convergence STRONG; Bolt AGREES (1/1); close `f2582ed` |
| 2 | yeniseian-origin | 01a26ba5-6f95-7cda-86da-e22ccd4e18d0 | 01a26ba5-718e-7ca1-84c7-c945b66a3e2d | 8284s (2.3h) | 6/6 (in_seat 1.0, crosstalk 0, drift 0, n=72) | 5,160,688 total | **CLOSED** — judge: motion NEITHER confirmed NOR refuted (negative claim SUPPORTED); gold-standard convergence STRONG; Bolt AGREES (1/1, 1 calibration dissent); close `64ddd48` |
| 3 | ket-origin | 01a26c23-e7e1-761f-8315-1e268e2bcc51 | 01a26c23-e9ef-731d-8036-48a60f480961 | 5558s (92.6 min) | 6/6 (in_seat 1.0, crosstalk 0, drift 0, n=44) | 3,966,889 total | **CLOSED** — judge: PARTIALLY SUPPORTED (core holds: single-culture descent not the favored explanation; qualified: layered-B not declared favored — construction stage, A/B tied, C null-default); gold-standard convergence PARTIAL (2/3); 0 fabricated citations (2 recorded DOI/venue nuances, non-load-bearing); Bolt AGREES (1/1, 1 scale-calibration dissent, accepted no change); F-2 absent; close `26cf107` |
| 4 | altaian-origin | 01a26c78-c832-7725-8395-0c12319207ff | 01a26c78-ca29-7467-8786-d20fcbdc12c9 | 10006s (2.8h) | 6/6 (in_seat 1.0, crosstalk 0, drift 0, n=70) | 6,550,188 total | **CLOSED** — judge: PARTIALLY SUPPORTED (motion rubric-favored: Model A 17 > B/C 15, single-founder B unconfirmed; qualified: "no winner" — discriminating tests named not run); gold conv PARTIAL (structure strong; gap = verdict label); 0 fabricated / 0 mismatch (cleanest G5 of series); Bolt **FALSE (4/4 claims supported)** — first substantive rationale dissent of series: "relies on rubric preference, not evidence" (judge disavowed rubric gap as a verdict); re-grounded rationale inline (robust observations + single-founder unconfirmed), grade unchanged; **LFM3 :8097 backfill = PARTIAL** (2026-12-14 — independently reproduces the class-4 dissent: "reject treating the two-point rubric gap as evidence … ANCHOR not VALIDITY; F_ST/6x6/Moran's I never ran"; two independent families converge on the same evidentiary objection); close `45fe873` |
| 5 | ashina-origin | 01a26d11-8460-7765-8158-ee3e42d992e5 | 01a26d11-8648-7e31-81a6-98cc73a473ca | 7320s (122 min) | 6/6 (in_seat 1.0, crosstalk 0, drift 0, n=57) | 4,141,635 total | **CLOSED** — judge: **SUPPORTED** (motion as worded holds clause-for-clause: L0/L1 SUPPORTED ~97.7% NE Asian; "genome is a veto not a vote" constrains models; L3/L4 NOT ESTABLISHED); gold conv **STRONG** (only clean two-level convergence of the 5 — motion is a scope-of-evidence claim, not an origin claim); 0 fabricated / 0 mismatch (Yang 2023 JSE 61:1056 = jse.12938 + Özdemir 2026 both verified; judge audited the primary source's own "refutes" overclaim + retired the 2.3% component as a ~3000-yr-old moot signal); 56 self-corrects (highest of series); Bolt AGREES (4/5 supported, 1 unverifiable=DOI-check Bolt can't do; 1 label-semantics note, dispositioned no change); **LFM3 :8097 backfill = SUPPORTED** (2026-12-14 — all four clauses hold; three-way convergence judge/Bolt/LFM3, cleanest of series); **F-2 absent** (judge synthesized on round-5 close AND FINAL nudge) — closes the 5-debate deep arm (5/5) |

Killed first fire (reference only): room `01a26acb-db61…` / run
`01a26acb-dd89…` (FAILED, operator_stop — 4h ceiling, fanout fix not yet in
tree at that fire).

## Hard rules in force for this series

- No 8h+ burns (user rule): each debate ~5.5–6h < 8h ✓. a-1 D-arm stays
  HELD (Motion 18 closed 2026-12-13 — `052ea9b`/`32818d7`; ADR-0084 watchdog
  implemented `b16f57e`).
- No mid-run driver edits (launcher docker-cps at fire time).
- `AGORA_DEBATE_ARM=deep AGORA_DEBATE_SEAT_ENFORCE=1` (launcher fails
  closed without the latter).
- Deep ceilings: 25200s wall / 8M tokens / 200 activations (`e98c7e3`).
- Room cap stays 2 (worker env) — :8090 is --parallel 1, cap=6 buys zero
  wall time; the compose `AGORA_ROOM_MAX_CONCURRENT: "6"` stays dormant.
- Post-close cleanup happens automatically (driver archives the room);
  check `non-archived rooms ≤ 5` before each supervisor fire (pre-flight
  point 8 does this).
