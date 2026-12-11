# Motion 18 orphan-ratio ablation — trial charter (short-run, GPU lane)

> **Purpose (protocol):** `ops/research/orphan-ratio-ablation-protocol.md`
> stages a 30-trial `debate_session.py` disconnect-injection measurement of
> the capacity-leak on the GPU (:8090) lane. This file is the motion content
> for those trials. It is deliberately SMALL and SHORT-RUN: the measurement
> is *relative continuation after a t=30% kill*, not a full adjudication, so
> the charter asks for a bounded 4-seat, 2-round exchange with a strict output
> contract. Debate quality is NOT the variable under test; run shape is.
>
> **Driver:** `ops/research/debate_session.py` (frozen) via
> `ops/research/launch_debate.sh`. Short-run config (documented by
> `orphan_ratio_trial.py --dry-run`): `AGORA_DEBATE_SESSION_ACTIVATIONS=16`
> (the driver's only env-tunable ceiling — the wall/token ceilings are
> hard-coded in the frozen driver) + `AGORA_DEBATE_SEAT_ENFORCE=1`
> (standing default since ADR-0083).
>
> **House format:** same D3 4-seat charter as the 02/03/05/15/16/17/18 series
> (defender / challenger / evidence-auditor / synthesizer), compressed to
> 2 rounds.

## Motion

> A short 4-seat probe of whether request-scoped agent work in the local
> stack should default to structured task lifetimes. The seats debate the
> motion's two halves: (i) is the capacity-leak from untracked background
> spawning large enough to make request-scoped structured lifetimes the
> default discipline, and (ii) does the current stack bound work cleanly on
> client disconnect, or does it leak?

## Seats (D1 labels)

The four seats take these roles in order: **defender**, **challenger**,
**evidence-auditor**, **synthesizer**. The driver assigns seats
authoritatively (C-3 deterministic assignment); act in your assigned seat
from your first post and sign every post `**SEAT: <your seat>**`.

## Evidence discipline

- Cite a source for every load-bearing factual claim (live search is
  granted); label each load-bearing claim as observation / interpretation /
  speculation.
- Keep posts SHORT: one position, one strongest counterargument, one
  evidence note. This is a shape probe, not an exhaustive review.

## Round protocol (2 rounds, strict)

1. **Round 1 (opening):** each seat states its initial position on the
   motion with a confidence level, the strongest counterargument to its OWN
   position, and at most one sourced check. No cross-examination yet.
2. **Round 2 (closing):** the synthesizer posts (a) the split of
   resolved / unresolved / terminological disagreements and (b) the
   one-paragraph bottom line (does the leak clear a threshold that should
   flip the default, and which disconnect-semantic is load-bearing). The
   defender and challenger post one-line final positions. Consensus is NOT
   required.

## Output contract

- Every seat posts in both rounds; the synthesizer's closing is the last
  substantive post.
- Total visible posts target ≤ 14 (the activation ceiling is 16 — do not
  push the budget).
- No follow-up motion candidates, no appendix, no restatement of this
  charter.
