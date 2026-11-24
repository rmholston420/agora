# §23.1 benchmark v1 — cross-arm analysis (§23.3)

- **Topic:** `agent-debate-value` (research mode) — *"Does structured
  cross-examination + adversarial follow-up in multi-agent LLM debate
  improve the factual accuracy/robustness of final synthesis vs. a single
  agent or a no-discussion panel? Cover empirical evidence, failure modes,
  and when discussion is worth its token cost."*
- **Arms (serial, single :8090 slot — no cross-arm queue time in wall):**
  `solo` → `panel_no_discussion` → `full` (2 investigators + cross-exam +
  follow-up).
- **All three arms:** `completed | synthesis_complete` (clean terminal, not a
  fallback).
- **Model/server:** qwen3.8-27b-code / llama.cpp. Code revision `f14d630`.

## Cost deltas (vs. solo)

| arm                | calls  | wall_s  | tokens_total | tok/call | %invalid | tools | %tool_fail |
|--------------------|--------|---------|--------------|----------|----------|-------|------------|
| solo               | 45     | 954     | 404,808      | 8,996    | 11.1     | 16    | 6.2        |
| panel_no_discussion| 42     | 1,033   | 306,892      | 7,307    | 14.3     | 30    | **43.3**   |
| full               | 67     | 1,675   | 744,565      | 11,113   | 19.4     | 39    | 23.1       |
| **panel vs solo**  | −7 %   | +8 %    | **−24 %**    | —        | —        | —     | —          |
| **full vs solo**   | **+49 %** | **+76 %** | **+84 %** | —       | —        | —     | —          |

## Output / grounding (the accuracy proxy)

| arm                | supported findings | contested | with refs | ledger claim `computed_status` |
|--------------------|--------------------|-----------|-----------|-------------------------------|
| solo               | 0                  | 1         | 0         | (single agent, no ledger claims debated) |
| panel_no_discussion| 0                  | 4         | 0         | **0 claims filed**            |
| full               | **2**              | 1         | **2**     | 2 `supported` + 3 `proposed`  |

Both of `full`'s supported findings reference claims whose ledger
`computed_status` is `supported` (`01a20d50-d6ca` v1, `01a20d51-c0c7` v1) —
so the ADR-0048 placement is correct, not a residual. (Note: the report's
`assess_supported_rate` 0.111 counts `assess_claim` *actions* 1/9, a finer
granularity than claim-level status — see §23.2 caveat.)

## Findings

1. **Only the discussion arm (`full`) produced grounded, cited findings.**
   `solo` and `panel_no_discussion` both ended with **zero** supported
   findings (everything parked `contested`). `full` is the only arm whose
   synthesis contains findings backed by ledger-`supported` claims **with
   refs**. Directly answers the topic: on this research question, the
   discussion phase is what converted unverified claims into 2 supported,
   passage-cited findings.

2. **That grounding costs +84 % tokens / +76 % wall** vs solo. The third
   sub-question ("is discussion worth its token cost") is answered
   conditionally: **yes, if the deliverable requires cited, ledger-supported
   findings** (the debate's auditor + cross-exam is the mechanism that
   pushes claims to `supported`); **no** if a fast, uncited answer suffices —
   the discussion arm is the most expensive on every cost axis and also the
   most error-prone (below).

3. **`panel_no_discussion` is a degenerate-but-honest run — and it exposes a
   real no-discussion failure mode.** 43 % of its tool calls failed
   (`fetch_url` unsupported_content_type ×6 / invalid_arguments ×4 /
   http_error ×2), so it filed **zero claims**; all four sub-questions were
   routed to `contested_or_unresolved` with `supported_findings: []`. The
   synthesis's own method note states the auditor set a high evidence bar
   (benchmark+model+number triad, counter-evidence, failure mechanism) that
   no agent met. **Without a discussion phase there is no mechanism to catch
   the failed evidence-gathering** — agents simply pooled their little and
   the run closed "clean" on an empty ledger. That is §18.3-compliant
   (never label a failed synthesis successful) and ADR-0048's empty-claim
   branch, but it is the empirical failure mode the topic predicted.

4. **Malformed-batch rate scales with the number of decision points:**
   invalid_output 11.1 % (solo) → 14.3 % (panel) → 19.4 % (full). More
   agents / rounds → more malformed ActionBatch emissions from the 27B. A
   real discussion-side cost *beyond* tokens.

## Reproducibility / caveats

- **Single trial per arm** (no repeats): per §23.3, this is a directional
  comparison, not a statistically-resolved one. Seeding does not prove
  deterministic live inference. The cost deltas are robust (large, single-run
  measurable); the "grounding only with discussion" result rests on one run
  each and should be re-confirmed with repeats before being treated as a
  general claim.
- **Ledger `supported` ≠ objective truth** (§23.2): the 2 supported findings
  are ledger labels from the model's own cross-exam, not ground-truth
  correctness.
- **GPU telemetry unavailable** (ADR-0049 gap 2): `gpu_*` are "not
  observed"; power/thermal conclusions are out of scope here.
- **Wall time** uses the ADR-0049 collector fallback (production
  `wall_elapsed_seconds` was 0 on natural completion pre-`f14d630`); the
  derived wall = `ended_at − started_at` is authoritative-clock, pause-free
  (`paused_s = 0` on all three arms).
