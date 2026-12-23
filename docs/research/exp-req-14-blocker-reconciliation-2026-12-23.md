# EXP REQ 14 — blocker reconciliation (2026-12-23)

Status: **all 3 operator decisions made 2026-12-23; C2 frozen** (spec hash `9fd9dfc3...`, see `14-c2-battery-freeze-record-2026-12-23.md`). Remaining: build + fire-time pre-flight. The
2026-12-22 scope doc overstated what is missing; the 2026-12-10/21
C2 draft already specifies the features, metrics, and flip
conditions. What remains is lane/agent selection, two human-review
pins, and freeze sign-off. Nothing here is frozen; no burn is
authorized by this note.

## 1. Lane conflict — resolved in favor of container-arm

`14-c2-battery-spec-draft.md` (curated 2026-12-21) pins `mu_d` on
`:8090` and demands an exclusive slot + 12-point pre-flight. That
predates the 2026-12-22 scope doc and the 2026-12-23 decision-memo
template, both of which place EXP REQ 14 on the **CPU/container
lane** (mcl-lab container-arm machinery, no :8090, no Bolt). The
scope doc's rationale stands: this is a coding-agent A/B, not a
debate seat. **The :8090/mu_d pins in the draft are stale and must
not be fired.** The draft's budgets (250k/arm, 50k repair), metrics,
and flip conditions are lane-neutral and carry over unchanged;
only §0's model/settings block and the scheduling constraint need
re-pinning at freeze time for the container agent chosen.

## 2. What is already specified (no work needed)

- **Features F1–F5** incl. F3 cross-cutting shape change
  (float → decimal/currency/rate_snapshot/as_of) + `Expense →
  Transaction` rename, calibrated to arxiv:2511.04824 modal
  refactorings (Rename Variable 7.6%, Change Variable Type 6.8%),
  bounded to ~6–8 files. (Draft §2.)
- **Arms:** A unconstrained vs B sliced with completion contract
  (a)–(e); F3 as the named exception in B. (Draft §3.)
- **Context-death injection:** hard-kill at 50% of arm token budget,
  new session, fixed repair budget; A sees repo only, B sees repo +
  task packet + STATUS.md. (Draft §4.)
- **5 judge metrics** with operational definitions (feature
  acceptance, peak regression, recoverability, integration debt,
  human repair time) + per-slice token diagnostic. (Draft §5.)
- **Flip conditions** (≥90% acceptance + ≤2× repair → not justified;
  >3× recoverability + ≤1.5× regression → confirmed narrow;
  >2× debt + <2× recoverability → broad). (Draft §6.)
- **Held constants** and scope boundaries. (Draft §7–8.)

The "5 judge metrics are transcript prose" and "no feature specs"
blockers in the scope doc are therefore **closed by the draft**;
what is still missing is *executable* form: acceptance tests per
feature, a frozen integration-debt checklist, and the injector.

## 3. Remaining operator decisions (genuinely change the build)

1. **Agent under test** — **DECIDED 2026-12-23: Hermes.** This
   changes the lane framing: Hermes runs on `:8090` (mu_d) by
   design, so the "no :8090" container-lane rationale applies only
   to OpenHands/mini-swe. Context death for Hermes = kill the
   session at 50% of the token budget, restart a fresh session in
   the same workspace. The injector therefore tracks cumulative
   token usage per arm and SIGKILLs the `hermes` process group at
   the threshold (not a container kill). The `:8090` slot is the
   agent's own model, so this burn is agent-inference, not a
   debate seat — still subject to the ≥1 h pre-flight rule if it
   runs long, and to the CPU-lane contention check (cbbench).
2. **Human pins** — **DECIDED 2026-12-23:** evaluator for metric 5
   is Rob Holston (single standardized engineer, both arms);
   integration-debt checklist frozen as §5.1 (D1–D5) of the frozen
   spec.
3. **C2 selection + freeze** — **DONE 2026-12-23:** C2 selected,
   §0 re-pinned for Hermes, SHA-256 `9fd9dfc3f4685e0c735dca3ec19e59be7218089ef77d0c5f9032ec64febce026`
   recorded in `14-c2-battery-freeze-record-2026-12-23.md`. Any
   post-freeze edit invalidates the run.

## 4. Calibration anchor — still unverified

The 5–10% per-slice overhead figure (C1) rests on mcl-slice-
development workflow records whose log extraction Bolt flagged as
not shown. It must be verified before being quoted in any report
(scope doc blocker 5, unchanged). It is not load-bearing for the
battery itself, which measures overhead directly via the §5
diagnostic — only for the narrative framing.

## 5. Build order (decisions 1–3 landed 2026-12-23)

Fixtures (5 features + acceptance tests) → injector (Hermes
session-kill at 50% of token budget, seeded) →
frozen judge script (prompt version + hash in run log) → pre-fire
checklist in the decision-memo template → burn (~1 day, CPU/
container lane) → decision memo. ETA ≈ 1–2 days build + 1 day burn.
