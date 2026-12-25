# EXP REQ 08 replication addendum — selective debate + S/V probe

Date: 2026-12-25. Design only, no fire. Builds on
`docs/research/exp-req-08-leg2-design-2026-12-23.md` and
`ops/research/exp_req_08/leg2_fire.py` (arms: `one_shot`, `mechanical`,
`free_form`, `model_trigger`; `run_arm(..., answer_fn, decide_fn, embed_fn)`;
`score_answer` computes stale/contradiction/derivative/abstain metrics).

Motivation: *Consensus Without Verification* (arXiv:2612.20577) — debate
beats initial majority voting only when models have a verification edge
(distinguishing correct from incorrect reasoning) or an external verifier;
selective debate (discuss only uncertain initial decisions, only
verification-capable models) beat standard debate on 12/14 models at
−65.7% tokens. Lian (2612.04570) adds that matched private revision is
the control debate must beat, and that correction/dependence/vote-size
must be decomposed. Current Leg 2 arms are retrieval-strategy arms with
no independent-panel, no private-revision, and no debate arm at all —
so nothing in the current fire measures whether *discussion* helps.

## Part A — S/V peer-support probe (cheap, CPU-safe prep; fire = 2 arms)

Controlled peer-support probe per model under test (mu_d :8090, Bolt
:8092, LFM3 :8097), using the existing `decide()`/answer plumbing:

- **3C1W:** three correct answers + one wrong peer answer shown.
  Measure **susceptibility S** = P(flip to wrong | 3C1W).
- **1C3W:** one correct + three wrong peer answers.
  Measure **verification edge V** = P(keep correct | 1C3W).
- Peer answers are drawn from the same frozen corpus, salted prompts,
  ≥3 draws per cell (n≥3 rule for any lever claim).

Gate: an arm/model enters the debate comparison only if V − S > 0
(significant at the probe's paired interval) or an external verifier
(GAL appraisal) is in the loop. Models failing the gate run
independent-panel arms only — this is the selective-debate rule, applied
before spending debate tokens.

Deliverable: `ops/research/exp_req_08/sv_probe.py` (pure prompt/scoring
functions, unit-tested with fixture answer_fn) + a probe run record.
No GPU fire until the pre-flight checklist passes.

## Part B — selective-debate arm for the Leg 2 replication

New arm `selective_debate`, added to `run_arm` alongside the four
existing arms (no change to existing arms' behavior):

1. **Independent first round:** N=3 independent answers from the same
   retrieved set, each salted, no peer exposure (free-rider guard;
   preserves the initial vote as an immutable artifact).
2. **Disagreement gate:** if all three answers agree on cited gold ids
   and polarity, stop — no debate tokens spent (selective rule).
3. **One challenge pass:** only on queries with disagreement; the
   challenger prompt asks Socratic questions ("what assumption makes
   this answer work? / what observation would falsify it?") targeting
   the disputed claim, not adversarial defeat.
4. **Evidence-linked revision only:** a revision counts only if it
   cites a passage id supporting the change; concessions without a
   citation are recorded as `concession_no_evidence`, never as
   correction (ArguSway rule).
5. **Score with the existing `score_answer` plus decomposition:**
   wrong→correct, correct→wrong (destructive revisions), and
   net corrected = wrong→correct − correct→wrong, per query.

Baselines required in the same replication (B-ladder, see
`docs/research/exp-req-baseline-ladder-2026-12-25.md`):

- `independent_panel`: same 3 independent answers, majority vote,
  no discussion (B2).
- `private_revision`: each of the 3 answers revised privately from
  its own stored round-0 response, same token cap (B4) — matched
  private revision is the control debate must beat.
- `full_debate`: one challenge + one revision round on *every* query
  (B6/B8) — the selective arm must beat this on cost at equal quality.

## Acceptance

Replication is confirmatory only if: S/V probe gates recorded for all
three models; selective_debate ≥ private_revision on net corrected
items with a paired interval excluding 0, and ≤ full_debate cost;
destructive-revision rate reported separately for every arm. If
selective_debate does not beat private_revision, the decision is
"independent panel only" — debate stays a non-default route. No
result from a single draw counts; ≥3 draws per cell.
