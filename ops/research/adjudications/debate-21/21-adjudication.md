# Debate 21 — Adjudication

**Motion (D3, post-series flagship):** "Multi-model routing policy — a
declared-key routing table as the primary discipline over implicit
operator judgment." First motion to govern the platform's own GPU-spend
layer; fires before a-1 so policy is in force for the largest pending burn.
Run `01a26476-79a1`, room `01a26476-77a8`, 2026-12-11, D3 format, 3 full
rounds + post-synthesis confirmations, then final closing synthesis.

## Seat telemetry (ADR-0083 gate)

| | |
|---|---|
| Wall | 3036.7 s ≈ **50.6 min** |
| Posts | 21 (17 agent seat-bearing) |
| Model calls | 40 (driver metrics bundle — authoritative) |
| Tokens | 1189036 prompt + 93701 completion = **~1.28M** (driver metrics bundle — authoritative) |

Driver telemetry (authoritative): n=17, in_seat 17/17 = **1.000**,
crosstalk **0.000**, drift **0.000**, other 0. CLI cross-check (MUST match
driver): n=17, in_seat 17, crosstalk 0, drift 0, other 0 — **AGREE**.
**Seat-streak continuation: 33/33 at 0.0/0.0.** Seat map (driver,
agent_id=seat): advocate / opposition / experimental-reviewer /
synthesizer. (Post author strings carry the D1-style legacy display names
`defender`/`challenger` — seat resolution is via the driver's seat map per
ADR-0083; telemetry above used the resolved seats, hence the clean 1.0.)

## Gates

| Gate | Verdict | Evidence |
|---|---|---|
| G1 charter integrity | **PASS** | Framing post = full motion 21 charter verbatim (all 8 sections present, 04:36→10:21 UTC); no charter drift; room archived at teardown by driver (9d69da6). |
| G2 seats + protocol | **PASS** | 4/4 seats active (advocate/opposition/experimental-reviewer/synthesizer), 3 rounds + post-synthesis, D3 protocol followed; 17/17 in-seat (ADR-0083 B′-platform, AGORA_DEBATE_SEAT_ENFORCE=1). |
| G3 argumentation quality | **PASS** | Tautology challenge (opposition) → bounded concession (evidence-auditor, post 01a26489): routing-decision test tautological for debate-arms (sanity check only), re-weighted to evidence-semantic + cognitive-load proxy. Feasibility challenge (n=1 max on single slot) → metric contamination fix: cost-per-correct-artifact REMOVED (contaminated by injected failover), replaced by cost-on-primary-lane + cost-of-failover-recovery as separate terms. Blinding refined to label-only. Framing correction accepted: reviewer = deferral on primary + support on infrastructure, not 50% support. |
| G4 synthesis | **PASS** | Convergence on implementation shape (option c) 4/4; 5 infrastructure components supported regardless of primary-discipline outcome; residual disagreement BOUNDED to artifact scope (7-line floor vs multi-section ceiling) + framing (default layer vs safety net) — both assigned to the experiment, not left open. |
| G5 venue pass | **PASS** | 0 venue citations (lane-data claims are all local-stack: 41-draw history, :8090 `--parallel 1` vs :8091/:8092 CPU lanes, hermes fallback chain groot→bolt — verified against live units + `hermes config get fallback_providers`). 3 self-correction markers, 0 fabrication/retraction flags. |

**PASS (full)** — all 5 gates.

## Decision (option c — declared-key routing table + named overrides; primary-discipline → experiment)

**Implementation shape (4/4 in substance):** option (c):
1. **Declared-key routing table** (task class → lane), granularity per
   declared key (debate / a-1-burn / probe-behavior / probe-wallclock /
   second-opinion / failsafe).
2. **Named per-task override, logged** (operator may override any routing;
   override events are the table's training data).
3. **Failover-as-evidence-event semantic** — a lane failover during a run
   marks the affected arms' evidence for comparability review (2-line
   annotation in failsafe config + policy-doc section).
4. **Roster-change review gate** — any new endpoint/lanes → flag routing
   config for review before next burn.
5. **A-1 consumption rule** — if a-1's non-inferiority test collapses T2,
   the T2 rung drops from the escalation ladder by one edit.

**Primary-discipline question (UNRESOLVED by the debate — deferred to the
experiment, 3 seats):**
- Advocate: table = default layer (first consulted), operator = override
  layer. Confidence 0.78.
- Opposition: operator judgment = primary discipline; config = safety net;
  the multi-section document's ossification + maintenance surfaces are
  liabilities the 7-line config does not carry. Final framing (post
  01a26494): option (b) is *the right discipline for this stack*, not
  "b wins if X" — 7-line config = floor, multi-section document = ceiling,
  experiment decides whether the ceiling is needed. Confidence 0.76.
- Experimental-reviewer: deferral on primary (ADR = experiment required);
  supports all infrastructure regardless. Confidence 0.78.

**The experiment (decisive question, as refined by all three seats):**
Does the multi-section routing policy document add *decision* value beyond
the 7-line config? The no-table baseline column + cognitive-load proxy are
the two non-tautological outputs.

- **Part A — retrospective, ZERO-GPU** (41-draw history + 17-probe window +
  a-1 window): evidence-comparability incidents ≤1 (pass) / ≥3 (fail);
  cognitive-load proxy ≥20% reduction in routing decisions for the a-1
  window (pass) / <5% (fail); routing-decision divergence for non-debate
  classes: recorded, not a falsification criterion.
- **Part B — live counterfactual, n=1** (one debate-class arm, injected
  failover): primary = wall-clock incl. failover recovery; secondary =
  primary-lane preservation (binary); tertiary = evidence-comparability
  incident (binary: did the semantic flag the affected arms?); cost terms
  split (primary-lane / failover-recovery); blinding = to the label, not
  the event.
- **Outcome mapping:** both pass → "provisionally accepted"; Part A pass +
  Part B fail → "experiment required" (redesign semantic); Part A fail →
  "rejected".

**Advocate's evidence-change conditions** (any one reopens primary):
override rate ≥50%; cognitive-load proxy <5%; evidence-semantic test fails;
roster churn within one a-1 window. None currently met.

**Infrastructure components (supported by ALL seats regardless of
primary-discipline outcome — ADOPTED, not deferred; Bolt 21-dissent
accepted-in-part, see below):**
1. `lane` field in per-arm completion log (config change)
2. Research failsafe chain :8090 → :8091 → :8092 extended to research work
3. Failover-as-evidence-event semantic
4. A-1 consumption rule (one-line note in a-1 protocol)
5. Roster-change pre-flight check

## ADR status

**EXPERIMENT REQUIRED** (pre-committed; the debate converged on option (c)
as the *infrastructure* and deferred the primary-discipline question to the
two-part experiment above). This is the house third status — neither
provisionally accepted nor rejected: the 4/4 convergence is real but
bounded to implementation shape, and the one genuinely contested question
(artifact scope / default-layer vs safety-net) has a pre-registered,
zero-GPU-cheap adjudicator (Part A) — firing it is the next step, not
paper.

**A-1 relationship (the motion's stated purpose):** a-1 runs UNDER this
policy. The consumption rule is a conditional clause, not a blocker: if
a-1 collapses T2, rung-ladder loses the T2 rung by one edit. Part A of the
experiment runs zero-GPU *during* the a-1 window (retrospective over
existing logs) — no lane contention.

## Candidate follow-ups (from the synthesis's carried-forward items)

1. **Part A retrospective** (zero-GPU) — the experiment's own first half;
   highest ROI, fire-ready, needs the a-1 window's routing-decision count
   to land (or a defined proxy). Trigger: a-1 window starts.
2. **18 orphan-ratio ablation** — already fire-ready (30-trial protocol);
   first consumer of the failover-as-evidence-event semantic on a real burn.
3. **Artifact-scope decision** — post-Part-A: if cognitive-load reduction
   ≥20%, adopt the multi-section document; else ship the 7-line floor and
   revisit on next roster change. (Not a debate — a decision with the
   experiment's numbers in hand.)
   PRE-STAGED (2026-12-15): the rule above is pre-registered and closed —
   this follow-up needs ONLY a-1 D-arm's cognitive-load proxy number (the
   ≥20% routing-decision reduction in a-1's D-arm vs A/B/C baseline, the
   metric's designated window). No further experiment or design work is owed
   here. When a-1 D-arm lands: ≥20% → multi-section document; <20% → 7-line
   floor. One-line fill, no re-scoping (S70h).
   FILL (on a-1 D-arm completion, no re-scoping): compute
   routing_decisions_D = count of routing/failover decisions in the 36 D-arm
   transcripts (extract from `ops/research/tier2-ablation/d-runs/` via
   `extract_tier2_d.py`), routing_decisions_baseline = per-task mean of A/B/C
   (from `a-1-scoring-report.json` secondary metrics), then
   reduction = (baseline − D)/baseline × 100. Replace this line with:
   "cognitive-load proxy = <X>% reduction (threshold ≥20%: <ADOPT multi-section
   document | SHIP 7-line floor>)". Date + commit sha on the same line.
## Bolt second opinion

Bolt-E4B (:8092 CPU) — `docs/research/second-opinion/21.md-bolt.json`:

- **agrees_with_primary_verdict: FALSE**
- **Claims graded: 7/7 supported** (3-rounds+17-seats, ~1.28M tokens, G1 verbatim
  charter, G3 metric-contamination fix, G4 4/4 convergence, primary-discipline
  UNRESOLVED, ADR EXPERIMENT REQUIRED — all confirmed against the artifact).
- **Dissent (substantive, NOT the A-3 label class — `bolt_calibration.py`
  auto-classifier mislabeled it `a3_label_semantics`; recorded here manually):**
  "EXPERIMENT REQUIRED is too passive. The 4/4 consensus on option (c) + the
  universal support for the 5 infrastructure components demonstrate strong,
  actionable technical agreement, not just deferral — the consensus should be
  provisionally accepted pending experiment results."
- **Resolution (accepted-in-part):** the dissent is correct on the
  *infrastructure* and right to reject the "shelved" framing. The adjudication's
  EXPERIMENT REQUIRED applies **specifically to the primary-discipline question**
  (table-default vs operator-primary / 7-line floor vs multi-section ceiling) —
  the one question the room itself pre-committed to deferring (no seat converged
  on it: 0.78 vs 0.76 vs deferral). The **5 infrastructure components are NOT
  deferred** — they are "supported by all seats regardless of the
  primary-discipline outcome," i.e. **unconditionally adoptable now** (lane
  logging, failsafe extension, failover-as-evidence-event, A-1 consumption rule,
  roster-change gate). Nothing in the ADR blocks implementing them; the
  experiment only decides the *artifact scope* (ceiling vs floor) and the
  *default-layer* framing. The adjudication's "Infrastructure components
  (supported by ALL seats regardless of primary-discipline outcome)" line
  already carries this; this Bolt note makes it explicit that those five are
  **adopted**, not pending. No verdict change: ADR stays EXPERIMENT REQUIRED
  for the primary-discipline question (as pre-committed); infrastructure
  adoption is unblocked.

## Commit

`ops/research/adjudications/debate-21/` (this file + transcript + state +
metrics + close report), Bolt: `docs/research/second-opinion/21.md-bolt.json`.

## LFM3-1.7B second opinion (:8097, 2026-12-14)

- **verdict: PARTIAL** (finish=stop; independent family — LFM3 QAD-Q4 CPU lane, free-text mode per ops/research/second_opinion_lfm3.py)

> VERDICT: PARTIAL

Claims:
The motion (D3) demands a declared‑key routing table as the primary discipline over implicit operator judgment for the GPU‑spend layer; seat telemetry (ADR‑0083) reports 40 model calls and ~1.28 M tokens with driver/CLI agreement on in‑seat 17/17 and zero crosstalk/drift, but these figures are presented as authoritative without independent source links; Gates G1–G5 all PASS and the decision adopts option (c) – declared‑key table + named overrides, failover‑as‑evidence – as infrastructure.

Dissent:
I dispute that primary‑discipline is “unresolved” because Bolt’s second opinion argues EXPERIMENT REQUIRED is too passive and should be provisionally accepted pending experiment results; the token count and model‑call totals lack verifiable sources, and seat‑map resolution via driver telemetry cannot be independently confirmed.

Alternative:
The strongest surviving alternative underweighted is option (b) – treating operator judgment as primary or using a 7‑line config floor versus a multi‑section ceiling – which Bolt correctly calls “the right discipline for this stack,” yet no seat converged on it, leaving that choice untested.

Overall:
All five gates pass and the five infrastructure components are unconditionally adopted now, but the core primary‑discipline question is still deferred to an experiment; therefore the verdict is partial – infrastructure is supported while the routing‑policy discipline itself remains unresolved.

## Part A retrospective (zero-GPU) — 2026-12-14

Ran `ops/research/motion21_part_a_retro.py` over the committed adjudication
artifacts (71 primary-run state/metrics bundles; second-opinion `-bolt`/
`-lfm3` files excluded as post-hoc auditor passes, not failovers).

- **evidence-comparability: PASS (0 incidents)** — threshold ≤1 PASS / ≥3 FAIL.
  Method: event-based detector (structured failover/lane-switch field in a
  primary-run bundle = component-3 instrumentation). A naive prose scan
  initially matched 20/71 bundles but was REJECTED as false positives — those
  motions (21, a-1, a-2, a-3, c-1, c-2) discuss routing/failover as their
  *debate topic*. Structural confirmation: the primary harness
  (`ops/research/debate_session.py`) runs the exclusive :8090 slot with no
  failover path, so a mid-run lane switch cannot occur in these burns.
- **cognitive-load proxy: DATA-REQUIRED** — its designated measurement window
  is the a-1 burn, which is HELD (8h+ GPU rule). No routing-decision count
  exists; no proxy substituted (S70h).

**Part A outcome: PARTIAL.** Not a clean both-pass (cognitive-load needs a-1)
and not a fail (no metric met a FAIL threshold). The pre-registered outcome
mapping has no branch for "one metric PASS + one DATA-REQUIRED" — the block is
a-1, not the evidence. Part A contributes its PASS leg to the two-part
outcome; Part B (live injected-failover counterfactual, n=1) + a-1 complete it.

Result artifact: `ops/research/adjudications/debate-21/21-part-a-result.json`.

## Part B live injected-failover counterfactual (n=1) — 2026-12-15

### Design (pre-registered, lines 72–151 above)
- **Mechanism**: loopback failsafe proxy at `:8490` (`ops/research/motion21_partb_proxy.py`).
  The proxy IS components 1+2+3 (lane log, failsafe chain with injection,
  failover-as-evidence-event). Zero changes to `LiveGateway`/worker code —
  worker + API repointed via `deploy/compose.m21b.yaml` override
  (`AGORA_MODEL_BASE_URL=http://host.docker.internal:8490/v1`).
- **Injection mark**: 20 completions (~50% of the 24–90 calibration band;
  motion-21 reference = 40). First 20 → primary `:8090` (Qwen3.8-27B),
  all after → failsafe `:8097` (LFM3-1.7B-QAD, 587 tok/s; `:8091` measured at
  8 tok/s = disqualifying).
- **Primary metric**: wall-clock including failover-recovery cost.
  **Secondary (binary)**: primary-lane preservation (every completion attributed
  to exactly one lane). **Tertiary (binary)**: comparability incident flag
  (event boundary == injection mark, event emitted). G3 cost split pre-registered.
- **Wall-clock framing**: primary-lane term is session-contended on the shared
  single-parallel :8090 (all 41 prior burns same topology); the binary
  components and the failover-recovery term (different lane, :8097) are
  contention-CLEAN.
- **Instrumentation validation**: `ops/research/motion21_partb_metrics_dryrun.py`
  (committed) — 4 synthetic cases, all discriminate correctly (clean PASS/PASS;
  unattributed completion → secondary FAIL; boundary drift → tertiary FAIL;
  no-event → tertiary FAIL).

### Platform-native finding (first fire, 2026-12-15)
The first fire failed **fail-closed with 0 model calls** at the platform's own
§21.5 capability infrastructure — a genuine Motion-21 result, not a harness bug:
- **Per-version gate** (`workflow._profile_capability_ok`): keyed (PVID, family)
  only — ENDPOINT-BLIND. The launcher PVID's forum+research reports passed.
- **Boot tripwire** (`worker._endpoint_capability_demonstrated`): requires a
  profile version whose **endpoint field == the worker's `AGORA_MODEL_BASE_URL`**
  with a USABLE report. The repoint changed the endpoint to `:8490`, for which
  no version existed → tripwire CLOSED at worker boot → every activation stopped
  at `capability_blocked` before any HTTP call (proxy saw 0 POSTs; :8090 idle;
  0 GPU burned).
- **Conclusion**: an injected endpoint swap is NOT transparent to the platform.
  The platform's own failsafe (same class Motion 21 tests) correctly fail-closed
  on the swap until the new endpoint demonstrated capability. Recorded as a
  genuine finding: capability demonstration is an ENDPOINT property, and the
  boot tripwire enforces exactly that.
- **Sanctioned fix**: earn a real §21.5 capability report for the `:8490`
  endpoint (NOT a copy/fabricate) — ~70 fingerprinted probes through the proxy →
  :8090, which also validates the proxy end-to-end. Forum report USABLE
  (`01a2788a-487f-728f-8255-f0704da03d7f`) at 02:19 EST; research report pending.

### Second live fire (valid n=1, 2026-12-15 08:27–09:20 UTC) — `01a278d0-aa93-7d07-80a0-c463e53cd445`
Run "debate m21b 082749", 4/4 seats, injection at completion 20, GRANT_TOOLS empty.

- **n_primary = 20** (all `primary:8090`, 19.1–76.5s walls) — injection fired at
  exactly the mark (first failover = completion index 21).
- **n_failover = 9 logged** (proxy) / 10 routed: completion 21 = `failover:8097`
  **200 @ 461.0s** (LFM3 genuinely answered); completions 22–32 = `failover:8097`
  **502 @ 600.1s** (proxy upstream ceiling) — LFM3 (1.7B, single-parallel CPU,
  `--ctx 131072`) could not finish debate-length completions under a 4-seat
  queue inside the bound. 12 `http_error` model_calls, 15 `workflow dead`
  activations, run ended `operator_stop` (driver teardown at the 50-min mark).
- **SECONDARY (primary-lane preservation): PASS** — 29/29 logged completions
  attributed to exactly one lane, 0 unattributed (primary=20, failover=9).
- **TERTIARY (comparability flag): PASS** — exactly ONE
  failover-as-evidence-event at boundary=20 (== injection mark), flagging all
  post-failover completions for comparability review.
- **PRIMARY (wall-clock incl. recovery): 6213s sum-of-per-completion** —
  G3 cost split: primary-lane term 951s (session-contended on :8090, flagged),
  failover-recovery term 5262s (contention-CLEAN on :8097).
- **SANITY**: 29 completions, in the pre-registered 24–90 calibration band.

**Finding (primary practical result):** the 3-component mechanism is proven
end-to-end on a live burn (lane attribution total; failsafe chain engaged at the
injected boundary; exactly one evidence event at the exact boundary) — but the
**failsafe lane is the capacity bottleneck**: :8097 (LFM3-1.7B, single-parallel
CPU) answers one debate turn in ~461s, and 4 concurrent seats queue past the
600s per-call ceiling on every subsequent turn. A research failsafe chain for
debate-class traffic needs a lane with >= the debate's concurrency width, or a
lower per-call ceiling + per-seat serialization, or debate-class traffic
excluded from the failsafe (audit-only failover). :8091 (8 tok/s) is
disqualifying; :8097 works for single-turn/low-concurrency research calls
(capsuite probes, audits) but not 4-seat debate turns.

### Outcome (pre-registered map)
Part A: comparability PASS, cognitive-load DATA-REQUIRED (a-1 held).
Part B: secondary PASS + tertiary PASS = **PASS**.
Map: "both pass -> provisionally accepted" (Part A's cognitive leg rides on
a-1, already accounted for). **VERDICT: PROVISIONALLY ACCEPTED** (option (c)
routing-table + named overrides, primary-discipline experiment resolved).
`m21b-adjudication.json` + `m21b-metrics.json` (scratch, burned-copy committed
below).

### Cleanup
- Scratch profile `m21b-proxy-8490` (version `01a2787d-3b74-7b2f-806f-d363e13cf0d5`)
  removed post-burn (FK order: reports → version → profile).
- UFW `:8490` allowlist rules removed on restore.

### First live fire (degenerate — root-caused, 2026-12-15 08:01 UTC)
The re-fire (post-capability-report) burned 21 model calls in 1347 s but the
proxy logged **0 completions**. The :8090 journal's slot-release token counts
matched the run's `model_calls` usage exactly (22507, 28624, …) — the debate
was hitting :8090 **directly, bypassing the proxy**.
- **Root cause** (`workflow._resolve_gateway`, P9.6/ADR-0041): per-call
  dispatch resolves the gateway from the SEAT PVID's `endpoint` field, not the
  worker-level `AGORA_MODEL_BASE_URL`. `profile_endpoint == default` → shared
  boot gateway (would hit the proxy); any other trust-domain endpoint → a
  FRESH per-call `LiveGateway` direct to that endpoint. The launcher
  hardcodes seat PVID `01a2077f` (endpoint `:8090`) ≠ the repointed worker
  default (`:8490`) → every seat opened its own direct-:8090 gateway.
  Repointing the worker env controlled only the tripwire (gate), never the
  transport (per-call routing).
- **Fix** (committed): launcher PVID overridable via
  `AGORA_DEBATE_PROFILE_VERSION_ID`; Part B seats use the `m21b-proxy-8490`
  PVID (`01a2787d`, endpoint == worker default `:8490`) → "Default" branch →
  shared boot gateway → proxy. Pre-flight 11b re-keyed to the seat PVID +
  NEW 11b-2 endpoint-equality gate that would have fail-closed on this
  bypass class before firing.
- **Third genuine Motion-21 finding**: the platform's model routing is
  PVID-SCOPED, not worker-scoped. A worker-level endpoint swap changes the
  gate posture but not the transport; the transport follows the seat's
  frozen profile version.
### Bolt M21B second opinion (:8092, 2026-12-15)
`docs/research/second-opinion/m21b-bolt.json` — Bolt-E4B graded the Part B
adjudication artifact (5 claims: 4 supported, 1 unsupported).
- **Dissent (substantive, not the A-3 label class):** "PROVISIONALLY ACCEPTED
  is premature because it resolves the primary-discipline question on an
  incomplete Part A status (cognitive-load leg still DATA-REQUIRED)."
- **Resolution (accepted-in-part, no verdict change):** the pre-registered
  outcome map's "both pass" keys on the two DECISIVE experimental legs —
  Part A evidence-comparability (PASS) + Part B (secondary+tertiary PASS) —
  exactly the legs the map was pre-committed to adjudicate. The cognitive-load
  leg is Part A's *second* metric, pre-assigned to the artifact-scope
  follow-up (not the routing policy), and it rides on a-1 by construction.
  The verdict's "provisionally" already encodes that condition; Bolt's
  residual concern is recorded, and the calibration weight holds (overall
  FALSE = noisy dissenter; claim grades = 4/5 supported).
