# Debate 17 — Adjudication

**Motion 17 (D3, Python local-AI sub-arc):** "Typed module boundaries over
validation-everywhere." First Python-domain motion. Run `01a25ee6-5a63`, room
`01a25ee6-5261`. SEAT-ENFORCE on (B′-platform). 26 posts, wall 4012.5 s
(~66.9 min), exit 0. **ADR-0083 confirmation draw #14.**

## Seat telemetry (ADR-0083 gate)

Driver hook AND independent CLI (`seat_telemetry.py --rows`) **agree**:
**in_seat 22/22 = 1.000, crosstalk 0.000, drift 0.000 (n=22).** Gate PASS at
floor. Seat binding: opposition=challenger, experimental-reviewer=evidence-
auditor, affirmative=defender, synthesizer=synthesizer — all four locked from
post 1, no seat-swaps. **Streak extends to 14/14 (D2×4 + D3×8 + D1×3, all 0/0).**

## Gates

- **G1 (independence): PASS.** All four seats' Round-1/2 briefs carry a
  counterargument against their own position AND an initial recommendation
  with stated confidence (aff 0.80 / opp 0.72 / ER 0.48 / synth 0.85). The
  opposition's cast() loophole + guard-maintenance-cost emphasis is a genuine
  in-brief self-counter, not a post-hoc concession.
- **G2 (falsifiable decisive test): PASS (strong).** The experimental-reviewer
  produced a **compute-matched 3-arm migration probe** — one real module
  boundary (operator-named calibration anchor) × {A: typed + two-rule guard,
  B: runtime validation only, C: both layered} — with **7 pre-registered
  metrics** (edit-time catch rate, Any-leakage rate [2a explicit / 2b cast()],
  runtime overhead, LOC, partial-edit rate, value-drift catch rate,
  stub-coverage rate), a **primacy resolver** (metric #6 value-drift catch vs
  metric #1 edit-time catch per edge class), a **pre-registered flip
  inequality**, and explicit acceptance criteria. This is a real falsification
  mechanism, not "add typing everywhere."
- **G3 (all five D3 elements + artifact core): PASS.** Decision (option c);
  losing-alternative conditions (option b wins if / option a wins if / flip
  inequality); unresolved dissent (4 items, including data-entry primacy
  wording + guard cost); smallest experiment + acceptance criteria (the probe);
  ADR status (split: design = provisionally accepted, migration rule =
  experiment required, flip inequality = pre-registered). Decision-artifact
  core present: a **5-row boundary-class taxonomy** (state-transition /
  internal-trust / data-entry / dynamic-external / import-tainted sub-class)
  with failure-mode-based primacy, plus the **two-rule `Any`-erosion guard**.
- **G4 (structural tension + concrete option + anchor): PASS.** The tension
  (typed boundary is a design-time agent-verifiable catch for *structural*
  error, BUT its value collapses under `Any` leakage — explicit, `cast()`, or
  import-tainted — and the agent is the likeliest leak source; runtime
  validation is ground truth at *dynamic external* edges) is named in the
  synthesis and in every seat's Round-3 post. Final recommendation is a
  concrete **option (c)** with a named calibration anchor (operator picks one
  specific module boundary in this stack).
- **G5 (citation gate): PASS — 0 fabricated.** The load-bearing cast() claim
  is verified against **mypy#9153** (python/mypy) — `cast()` is a type
  assertion that `--disallow-any-expr` does not flag, so it hollows a
  typed-primary boundary while passing the guard; the second-rule
  `boundary-cast-lint` (astropy#20443 class) is the countermeasure. Confounds
  acknowledged: the import-tainted sub-class (typed boundary hollow by
  construction until a `types-X` stub is installed), the metric #7
  stub-coverage <80% shrinkage limit, and the single-operator **topology-
  dependent** strength of the "social guard" (operator-is-the-reviewer). The
  mypy flag semantics are cited as tool *behavior*, not as evidence that this
  stack's boundary mix favors typing — the probe measures that.

**Verdict: PASS (full).** All six gates.

## Decision (option c — partition by edge class, primacy by failure mode)

Each edge class gets **exactly one primary defender**, assigned by dominant
failure mode — not layered:

| Edge class | Dominant failure mode | Primary defender |
|---|---|---|
| State-transition | Structural (agent refactors) | Typed boundary |
| Internal trust (agent→state) | Structural (agent changes iface) | Typed boundary |
| Data-entry (ext→typed model) | Value (API/DB schema change) | **Runtime validation** |
| Dynamic-external (model, 3rd-party) | Value (model/API update) | **Runtime validation** |
| Import-tainted sub-class | Value + structural (lib update) | **Runtime validation** (typed post-stub) |

**The motion is corrected by the debate:** the charter's "typed boundaries at
trust/data-entry/state-transition edges" is *refined* — data-entry edges get
**runtime validation** primary at the external edge (the typed model is the
*output* contract at the internal edge, not the defender of the external edge).
The shared rationale (adopted cross-seat): **agent-causes-structural /
world-causes-value asymmetry** — assign each defender to the edge where its
catch is most valuable AND its fix is most local.

**The `Any`-erosion guard (load-bearing, from the opposition's emphasis):**
two-rule, per-edge, stub-dependent — `disallow_any_expr` (explicit + import-
tainted `Any`) + `boundary-cast-lint` (the `cast()` loophole, which the former
explicitly excludes). **A typed-primary edge without the cast-lint is a typed
boundary with a known, unguarded hole more dangerous than the hole it closes.**
Migration sequencing pre-registered: stubs → `disallow_any_expr` →
boundary-cast-lint, per edge.

## ADR status

| Component | Status |
|---|---|
| Design (partition, option c, failure-mode primacy, two-rule guard, taxonomy) | **Provisionally accepted** (4/4 convergence) |
| Migration rule (specific edge order, per-edge guard config, stub sequencing) | **REVISION ADOPTED** (probe executed + closed; runtime-primary at data-entry + cap-hit cost clause; see `17-probe-results.md` §11) |
| Flip inequality | **Pre-registered** (empirical terms from probe; cost terms = operator judgment) |
| cast() loophole + boundary-cast-lint | **Provisionally accepted as load-bearing** (non-optional at typed-primary edges) |

The probe (one boundary × 3 arms × N=20 agent edits, 7 metrics) is the
falsification mechanism that converts "provisionally accepted" → "accepted."
This is the Python sub-arc's third declaration (17 = the *boundary* decision)
and, like 13/14/16, lands on **experiment required** for the calibration layer.

## Candidate follow-ups (from the synthesis's carried-forward items)

The run completed at the operator's Round-3 nudge before the synthesizer's
"## Candidate follow-up motions" post, so no formal candidates were emitted.
The synthesis's *carried-forward* items are the natural candidates (staged for
operator curation, not auto-queued): (1) **stub-coverage sufficiency** — is a
<80% stub-coverage rate (metric #7) the boundary where Phase 2 (internal-trust
edges) must defer until stubs land?; (2) **the social guard's topology
dependence** — is taxonomy-visibility + operator-review an adequate backstop
against `# noqa` on the cast-lint in a single-operator stack, or does it need a
mechanical enforcement path?; (3) **partial-edit rate** — does the agent
routinely touch a boundary signature without all call sites (metric #5), which
would shrink the typed boundary's edit-time-catch value below assumed?

## Bolt second opinion

Bolt-E4B (:8092 CPU) second opinion — `docs/research/second-opinion/17.md-bolt.json`:

- **agrees_with_primary_verdict: TRUE**
- Claims graded: 4/4 supported.
- Dissent (non-blocking, 1): the two-rule `Any`-erosion guard (cast-lint) is
  not proven sufficient *alone* — the artifact itself concedes the social
  guard is topology-dependent and the compute-matched 3-arm probe is the
  thing that converts "provisionally accepted" to "accepted." That is the
  ADR's own split (design provisionally accepted / migration rule
  experiment-required), not a counter-finding.
- Net: **Bolt confirms.** The guard-sufficiency point is already the
  pre-committed probe's job; no verdict change.

## Commit

`ops/research/adjudications/debate-17/` (this file + transcript + state +
seat_telemetry), Bolt: `docs/research/second-opinion/17.md-bolt.json`.
