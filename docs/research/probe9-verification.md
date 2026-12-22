# §23 probe 9 — live verification of the v7 synthesis-yield fixes

Run: `solo/01a29c6f-85f1-7501-8456-f41aef8b0273` (room `01a29c6f-8590-7c37-82d2-75aff31f91bd`),
code `ad17202`, `mu_d`, PVID `01a29721-bf95-76a8-8029-20747be084c0`.
Fired 2026-12-22 ~01:22 EST; completed 01:42 EST (wall 874.0 s).

## Acceptance results

| Criterion | Probe 8 (`db48850`) | Probe 9 (`ad17202`) |
|---|---|---|
| Synthesis artifacts | 4 (loop re-submitted) | **1** — loop stops after accepted `submit_synthesis` |
| Investigator fetches | 6 (never posted) | 3 fetches, then post |
| Posts | 0 | 1 finding |
| Post citations | 0 | 3 |
| `citations_total` | 0 | **6** |
| `findings_total` | 0 | **3** |
| `findings_supported` | 0 | **1** |
| `quote_verified_rate` | n/a | **1.0** |
| Tool failures | 1 / 14 | **0 / 14** |
| `synthesis_complete` | yes | yes |

## Fixes exercised

- `ad17202` — decision cap 4 → 6 (settings default + `.env.local`);
  investigator post-on-first-fetch duty; `DecisionStepOut.synthesis_submitted`
  breaks the decision loop after an accepted `submit_synthesis`.
- Underlying: `b3f4099` (authorized_tools rename + fetch-first /
  synthesizer duties), `ea8e6c6` (phase-exit never-submitted fingerprint),
  `db48850` (merged-provider title dedupe).

The pipeline now produces evidence end-to-end: search → fetch → cited
post → supported, quote-verified synthesis findings. A full §23 round
on this build is the next step when the operator calls for it.
