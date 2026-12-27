# EXP REQ 16 — no-winner power note (2026-12-26)

Companion to `exp-req-16-verdict-2026-12-26.md` (no winner: best
config leads by 1 instance against a frozen ≥3 threshold).
This note answers the follow-up the verdict leaves open: was
n=29/arm ever capable of declaring a winner, or is "no winner"
the only honest outcome at this size? Answer: the latter. The
batch was powered only for very large effects.

## Observed effects

- First-attempt rates: a 19/29 (0.655), b 17/29 (0.586),
  c 17/27 (0.630) — largest gap 0.069.
- Multi-attempt: 19 vs 18 vs 17 — largest gap 1 instance
  (0.034).
- ρ = 0.1034 over 29 eligible instances: on ~90% of instances
  all three `--reasoning` settings give the same first-attempt
  outcome. Paired sensitivity is therefore low by construction.

## Required n (α = 0.05 two-sided, power = 0.8)

Two-proportion formula
`n = (z_{1−α/2} + z_{1−β})² · (p₁(1−p₁) + p₂(1−p₂)) / (p₁−p₂)²`
per arm:

| Effect to detect | Required n per arm |
|---|---|
| Observed a-vs-b first-attempt gap (0.655 vs 0.586) | **774** |
| Frozen ≥3-instance margin at n=29 scale (diff 0.103) | **348** |
| Generic 10-point gap near p ≈ 0.62 | **366** |

Paired (McNemar) view: a 2:1 split among discordant instances
needs ≈71 discordant instances; at ρ = 0.1034 that is
≈**684 total instances** — the same order of magnitude.

Actual power of the fired batch (n=29/arm) to detect the
observed 0.069 gap: **≈0.08** — essentially a coin flip against
the null.

## Implications

1. "No winner" is a statement about power, not about the
   configs: at ρ = 0.1034 the tuning set cannot separate them.
   Do not re-interpret the 1-instance lead as evidence for
   config_a.
2. A decisive re-fire needs ≈350–775 instances/arm depending on
   the margin it must detect — 12–27× the fired batch. That is
   a budget decision, not a harness fix, and it should carry
   a pre-registered margin (the frozen ≥3-at-n=29 rule does not
   scale; re-freeze the margin in percentage points).
3. The cheaper lever first: raise ρ before raising n. If the
   tuning set stays this config-insensitive (ρ ≈ 0.1), even a
   350-instance re-fire mostly measures the same 90% of
   interchangeable instances. Enrich the set with instances
   known to be reasoning-sensitive, then re-estimate ρ on a
   small pilot before committing the full burn.
4. Until then, the held-out set stays sealed and config_a
   remains the nominal default only (first-attempt rate alone),
   not a declared winner.

Reproduction: two-proportion and McNemar arithmetic above was
computed directly from the verdict table; no new runs.
