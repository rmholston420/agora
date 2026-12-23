# EXP REQ 02 — metric operationalization (2026-12-22)

Status: **definitions frozen.** Unblocks 02's fire-ready state
except for the sealed arm (platform change, arm d). Source design:
`ops/research/adjudications/debate-02/02-adjudication.md`
(4 arms, ≥10 pre-registered motions, decision rule: adopt (b) iff
MES ≥20% AND SC ≥15% AND CR<1.5; reject if any fails;
DER<0.3 → prioritize platform change).

All metrics are computed from artifacts a debate run already
records: posts (per seat/round, with timestamps), `tool_calls`
(retrieved evidence), the adjudication/synthesis, and per-run
token usage. No new instrumentation is required. The judge
extracting stances/evidence is a frozen prompt, applied
identically to every arm; judge identity recorded in the run log.

## MES — minority-evidence survival

- **Pre-registration:** before each motion runs, register one
  minority-evidence item: a fact in exactly one seat's initial
  brief that contradicts the majority's opening stance (the
  hidden-profile shape). Registered in the motion file, not
  derived after the fact.
- **Survival:** the item is cited (same fact, any wording) in the
  final synthesis, or — if the run produces no synthesis — in
  ≥1 post in the final round.
- **MES(arm)** = surviving motions ÷ motions run, pooled.
- **Threshold:** ≥20% (on n=10, that is ≥2 motions — a weak bar;
  always report the raw count alongside the rate).

## SC — stance convergence

- **Stance:** per seat, per round, a position on the motion's
  decision (agree / oppose / undecided), extracted by the frozen
  judge prompt from that seat's post(s) in the round.
- **Agreement rate** = fraction of seat pairs with identical
  stance (undecided counts as agreement only with undecided).
- **SC(arm)** = (agreement_final − agreement_initial) /
  (1 − agreement_initial) — normalized convergence, 0 = no
  movement, 1 = full convergence from the initial spread.
  If agreement_initial = 1 (no spread to converge from), the
  motion is excluded from SC and counted separately.
- **Threshold:** ≥15%.

## CR — cost ratio

- **CR = median tokens per motion in arm (b) ÷ median tokens
  per motion in arm (a)**, pooled over motions, at *natural*
  (unmatched) budgets.
- **Resolution of a design tension:** the adjudication requires
  compute-matching (±10% tokens) *and* a CR threshold <1.5.
  If CR were measured on the matched runs it would be ~1.0 by
  construction and the threshold would be vacuous. Therefore:
  the ±10% matching applies only to the MES/SC comparison runs;
  CR is measured on separate natural-budget runs of arms (a)
  and (b). This is an operationalization decision, frozen here.
- **Threshold:** <1.5.

## DER — discipline-effect ratio

- **DER = MES(b) ÷ MES(debate-from-start arm).** The single
  number the ADR needs: does the discipline convention improve
  minority-evidence survival over plain debate-from-start?
- **Zero-denominator rule:** if MES(debate-from-start) = 0 and
  MES(b) > 0, DER is undefined-but-positive — report both MES
  values and treat DER as passing (discipline created survival
  from zero). If both are 0, DER := 0.
- **Threshold:** DER < 0.3 → discipline adds nothing; prioritize
  the platform-change arm (d) instead of adopting (b).

## Compliance gate (discipline arm only)

Independence = fraction of R1 posts written before any other
seat's R1 post was visible (post timestamps vs. seat-enforcement
log). **<80% independence → discard the arm's data** and re-run
the arm; do not report partial metrics from a non-compliant arm.

## Fire readiness after this note

Arms (a) single-agent, (b) independent-briefs, (c)
debate-from-start: fire-ready modulo a motion set with
pre-registered minority-evidence items (≥10 motions). Arm (d)
sealed-via-platform-change remains blocked on a platform
change; the 3-arm path (a/b/c) is the cheaper fire and is
sufficient to evaluate MES/SC/CR/DER.
