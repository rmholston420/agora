# EXP REQ 16 — ρ-enrichment design (2026-12-26)

Design only, unfired. Companion to
`exp-req-16-power-note-2026-12-26.md`: the fired batch had ρ =
0.1034, so ~90% of instances gave the same first-attempt outcome
under every `--reasoning` setting and n=29/arm had ≈8% power.
ρ-enrichment attacks the ρ, not just the n: re-select the tuning
set so reasoning-sensitive instances dominate, then the frozen
margin becomes reachable at a fraction of 348–774/arm.

## 1. What ρ measures here

ρ is the share of instances where the three configs disagree on
first attempt. Low ρ means the configs are indistinguishable on
the set, regardless of n. Enrichment = oversample instances with
high *a priori* reasoning sensitivity.

## 2. Sensitivity screen (pre-registered, offline)

Before any re-fire, screen a candidate pool (the existing
tuning set plus the held-out-adjacent instance bank, minus any
instance used to set the frozen verdict) with a cheap proxy:

- **Proxy A — reasoning-token spread**: run one draw per config
  at the frozen settings; flag instances where the reasoning
  trace length differs by ≥2× between any pair of configs.
- **Proxy B — attempt-count spread**: flag instances where
  first-attempt success differs across configs in a 3-draw
  pilot (any config succeeds, another fails ≥2/3).

An instance is *enriched* if it trips either proxy. Proxies are
computed once, frozen, and reported with the fire; they do not
use the fire's outcome data.

## 3. Enriched set construction

- Target: 60% of the re-fire set enriched (ρ ≈ 0.5–0.6 expected),
  40% random controls from the original distribution (so the
  enriched estimate can be reweighted to the population).
- Size: 120 instances/arm (vs 348–774 unenriched) — at ρ = 0.5
  and a 10-point margin, McNemar needs ≈71 discordant instances,
  i.e. ≈142 total at ρ = 0.5; 120/arm with paired analysis is
  the floor, 160/arm is the preferred size. Re-freeze the
  margin in percentage points (the ≥3-at-n=29 rule does not
  scale).
- Arms and settings unchanged from the fired batch (only the
  instance mix changes); same runner, same `--usage-file`
  capture, same ≥1 h pre-flight.

## 4. Analysis plan

Primary: paired first-attempt win/loss (McNemar) on the
enriched stratum, reported with the control stratum separately
and a ρ-reweighted pooled estimate. Secondary: multi-attempt
counts. A winner requires the paired margin to clear the
re-frozen percentage-point bar in the enriched stratum *and*
not reverse in controls.

## 5. Gates

Sensitivity screen run + frozen enriched set (with proxy
evidence per instance) → ≥1 h pre-flight → exclusive :8090.
Until the screen lands, ρ-enrichment is a design, not a fire.
