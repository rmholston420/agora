# EXP REQ 14 — unit-of-work battery scoping (2026-12-22)

Status: **spec in prose only — build-first, different lane.**
The adjudication calls the battery "fully specified"; ground
truth: the specification lives in the debate record, no
executable artifact exists. This is not a debate fire — it is
a coding-agent A/B, so it uses the mcl-lab container-arm
machinery, not :8090 seats.

## Row

Appendix A row 14 (motion 14, D3): verdict "hybrid with
explicit exceptions policy (c)"; experiment required: "5-feature
compute-matched battery with context-death injection + 5 judge
metrics". Tests slice-first vs unconstrained-session as the
default unit of work for long-running coding agents.

## What is specified (adjudication, 2026-12-10)

- **Arms:** identical spec × {unconstrained, sliced}, compute-matched.
- **5 features**, Feature 3 a genuine cross-cutting requirement
  calibrated to arXiv:2511.04824 modal types (Rename Variable
  7.6% + Change Variable Type 6.8%), not adversarial worst case.
- **Context-death injection at 50% on BOTH arms** (mid-run).
- **5 judge metrics** with operational definitions (per the
  adjudication; the definitions are in the transcript prose).
- **Flip conditions:** unconstrained ≥90% feature-acceptance
  AND repair ≤2× → slice-first NOT justified; sliced
  recoverability >3× AND regression ≤1.5× → confirmed;
  Feature 3 integration-debt >2× AND majority recoverability
  <2× → exception broadens.
- **Held-constants list**, per-slice token diagnostic.

## Unknowns (blockers)

1. **No feature specs.** The 5 features exist as prose
   descriptions in the transcript, not as task fixtures with
   acceptance tests. Building them is the bulk of the work.
2. **No harness / context-death injector.** No driver exists;
   the injection mechanism (kill the agent mid-run at 50% of
   the session and measure recovery) is unbuilt. The
   container-arm launch discipline applies (patch both
   `NETWORK_MODE` and `IMAGE_NAME` globals at launch, or the
   workspace comes up empty).
3. **Judge prompts not frozen as files.** The 5 metrics'
   operational definitions are transcript prose; they need
   extraction into a frozen scoring script before any run.
4. **Which agent under test?** The adjudication does not name
   the agent (OpenHands vs mini-swe-agent vs Hermes). The
   result is agent-specific; the choice must be pre-registered.
5. **Calibration anchor unverified.** The 5–10% per-slice
   overhead figure rests on "mcl-slice-development workflow
   records" whose log extraction Bolt flagged as not shown
   (transcript dissent). Verify before quoting it in a report.

## ETA

Build: feature fixtures + injector + frozen judge script ≈
1–2 days. Burn: coding-agent arms at container-arm pace ≈
1 day. Total ~2–3 days, on the CPU/container lane (not :8090,
not Bolt) — so it does not contend with cbbench retry4 or the
EXP REQ 01 pilot. The triage's "~1 day" was burn-only.
