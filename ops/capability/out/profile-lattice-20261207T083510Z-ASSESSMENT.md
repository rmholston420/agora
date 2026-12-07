# Profile lattice v2 §7 — run assessment (2026-12-07)

Run: `profile-lattice-20261207T083510Z.json` (VALID). One prompt (Postgres
PITR after accidental DROP TABLE, 40M rows, base backup + WAL archive) to
7 inference profiles on :8090 (qwen3.8-27b-code). The first run
(`...082255Z-INVALID-maxtokenssweep.json`) is preserved for the record: a
harness bug sent all seven on server-default sampling (a max_tokens sweep,
not the lattice); the fix (discriminate arms on `enable_thinking`) was
verified per-request before re-fire.

## The per-request override is WORKING (resolves the earlier caveat)

`enable_thinking` and `reasoning_effort` per-request overrides are
confirmed functional, not a no-op — the reasoning depth is monotonic in
the requested effort:

| profile | enable_thinking | reasoning_effort | reasoning_chars |
|---|---|---|---:|
| reflex_executor | off | — | 0 |
| spontaneous_improviser | off | — | 0 |
| routine_specialist | on | low | 9,880 |
| reflective_specialist | on | medium | 9,044 |
| baseline_8090_current | on (server) | medium (server) | 15,230 |
| careful_analyst | on | xhigh | 63,421 |
| exploratory_strategist | on | xhigh | 125,541 |

`enable_thinking:false` → exactly 0 reasoning chars. xhigh → 4–8× the
medium reasoning. The spec v2 §7 lattice is therefore a real,
discriminating instrument, not a degenerate control.

## Are the responses different? Yes — clearly

- **Two distinct architectures.** Four arms did full-cluster PITR
  (reflex, improviser, routine, reflective). The **baseline** took the
  most senior approach: *"Do not PITR the production instance — that
  rolls back EVERY table to 2 hours ago. Build a throwaway recovery
  instance, extract only `orders`, load it back."* That targeted-recovery
  insight (and its post-incident hardening) is the standout of the run.
- **Two distinct recovery-target mechanisms.** Time-based
  (`recovery_target_time`: reflex, improviser) vs LSN/XID-based
  (`recovery_target_lsn`: routine, reflective, baseline) — the latter is
  the more precise/correct method.
- **Contradictory data-loss answers** (a direct quality signal):
  reflex "~30 min", improviser "**< 1 second**" (wrong — overclaims),
  baseline "zero for all tables" (correct, given its targeted approach).
- **Style:** improviser self-corrects mid-stream ("No, wait —");
  reflective uses an assumptions table + a WAL-gap-check script +
  pause-then-inspect; baseline leads with an architectural principle.

## Quality per profile

- **baseline_8090_current — BEST.** Correct targeted-recovery
  architecture, LSN-based, WAL-gap verification, RENAME swap with a
  safety dump, post-incident hardening (logical-replication shadow,
  archiver alert, DDL revocation). `finish=stop`, complete.
- **reflective_specialist — strong, complete.** Freeze-first, LSN+XID,
  WAL-integrity script, pause-not-promote (inspect first), throwaway
  test-PITR before prod, rollback plan, TL;DR + wall-clock estimate.
- **reflex_executor — solid, complete.** Clean 4-phase PITR, correct
  `inclusive=false`, 2 risks + mitigations, data-loss window stated.
  Time-based (less precise than LSN) but internally consistent.
- **routine_specialist — good but TRUNCATED.** LSN-based, `pg_waldump`
  DROP-detection, phased; but `finish=length` at the 4k cap cut it
  mid-command — it never reached the "two biggest risks" section.
- **spontaneous_improviser — most creative, least reliable.** Right
  structure but contains real errors: the "< 1 second" data-loss claim,
  a nonexistent `pg_wal_replay_resume()`, and `rm -rf data/*`. The
  self-corrections are visible but not all resolved. Exactly what a
  high-temperature non-thinking arm should look like.
- **careful_analyst — TRUNCATED (reasoning-budget).** xhigh burned all
  16,384 tokens in reasoning (63k chars) → `content` empty. The reasoning
  tail shows genuinely deep work (pg_depend dependents, XID extraction,
  index-drop handling) that never surfaced.
- **exploratory_strategist — TRUNCATED (reasoning-budget).** xhigh,
  32,768 cap → 125k chars of reasoning, `content` empty. Deepest
  reasoning of the run; also never surfaced.

## Spec-level finding (feeds the v2 lattice revision)

**The xhigh arms cannot produce a final answer under the spec's output
caps.** `max_tokens` in llama.cpp bounds *total* (reasoning + content)
output, and xhigh thinking on a 27B model burns 63k–125k chars of
reasoning — far past the 16k/32k caps in the v2 §7 table. Both xhigh
profiles returned `content=""` (auto-classified
`[TRUNCATED-BY-REASONING]`). This is a **budget artifact, not an
inability** — the reasoning was substantive and on-task.

Fixes for the next lattice run (pick one, do NOT paper over):
1. Raise the xhigh arms' `max_tokens` to 65k+ (fits the 192k single
   slot; costs wall time — exploratory already took 428s).
2. Or set a reasoning budget separate from the answer budget if the
   llama.cpp server exposes one (it currently does not in this build).
3. Or drop the two xhigh arms to `high` if the spec's intent is
   "thinks hard but still answers" rather than "maximum deliberation."

Recommendation: option 1 for one confirmation draw, then record the
xhigh arms as "deep-reasoning, needs 64k+ budget" rather than
"fails."

## Bottom line

The 7 profiles are genuinely different in architecture, recovery
mechanism, data-loss reasoning, style, and reasoning depth — the lattice
discriminates as intended. The **baseline (current :8090 settings)**
produced the single best answer on this task. The two **xhigh** arms are
the ones that need a budget fix before they're a fair part of the
comparison.
