# EXP REQ 10 + 01 — scoping note (2026-12-22)

Status: **design-first, not fire-ready.** Both Appendix A rows are
substantive verdicts with no experiment design behind them. Do not
burn GPU on either until the unknowns below are resolved and
pre-registered.

## EXP REQ 10 — sandbox 3-policy (motion 10, D3)

Verdict: "Risk/reversibility/scope tier + scope tracker."
Experiment required: "sandbox 3-policy".

Unknowns (no code, no doc, no policy definitions exist in the repo):
1. **What are the 3 policies?** No candidate set is specified.
   Plausible reading: (a) read-only sandbox, (b) write-with-approval,
   (c) full-write sandbox — but this is a guess, not a spec.
2. **What is a scope tracker?** No model, table, or event exists.
   Minimum viable definition needed: which scope dimensions
   (files? tools? budget? time?), how a violation is detected, and
   what the tracker records.
3. **What is the sandbox?** Container (podman), chroot, or
   tool-permission gating? Cost and containment differ by an order
   of magnitude.
4. **What is measured?** Escape/overshoot rate? Task completion?
   Operator interventions? Without a metric the 3-policy comparison
   is uninterpretable.

Minimum viable design before firing:
- Pick the 3 policies explicitly and write them as one page.
- Define scope tracker = append-only event log of (tool, target,
  tier, decision) per activation; violation = action outside the
  tier's allowance.
- Sandbox = podman container (matches existing cbbench isolation),
  same task set across policies, n≥3, pre-register primary metric
  (overshoot rate) and guardrail (completion rate).
- ETA once designed: harness ~1 day; burn ~2–4 h on :8090 only if
  the sandbox runs model calls inside it — otherwise zero-GPU.

## EXP REQ 01 — audit-cost A/B (motion 01, D3)

Verdict: "One substrate, per-mode config; thin default (settled)."
Experiment required: "audit-cost A/B".

Unknowns:
1. **What is "audit cost"?** Tokens? Wall time? Human review
   minutes? The A/B is undefined until the cost function is fixed.
2. **Which modes?** "Per-mode config" — which modes are being
   compared (thin default vs what)?
3. **What is the audit?** Second-opinion lane (Bolt/LFM3) cost per
   debate is the only measured audit cost in the repo so far
   (Bolt calibration log: 59 draws). A/B could compare thin vs
   full audit on the same debates.

Minimum viable design before firing:
- Fix cost = model tokens + wall time of the audit lane per motion,
  measured on a fixed set of already-closed motions (no new debates
  needed — replay the audit lane over stored transcripts).
- Arms: thin audit (claims only) vs full audit (claims + evidence
  re-check). n≥3 draws per arm, pre-register a quality floor
  (supported-claim agreement vs full audit) so "cheaper" is not
  just "less work".
- ETA once designed: harness ~half a day; burn is CPU-lane only
  (Bolt :8092 / LFM3 :8097), zero :8090.

## Bottom line

Neither row is cheaper than a design doc first. EXP REQ 01 is the
better next candidate (replayable on stored transcripts, CPU-only);
EXP REQ 10 needs the policy/tracker definitions before anything
else. ie-3 / ie-4 remain external-data blocked and are excluded.
