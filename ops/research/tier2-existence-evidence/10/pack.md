# a-1 evidence pack — 10 (local/medium)

> Identical bounded input for arms A/B/C/D (protocol §3: matched
> source access). Source: the original charter (ops/research/motions/10.md),
> task-input sections only. Answer-encoding sections EXCLUDED:
> Roles (four Agora seats; claimed openly , Operating rules (D3 protocol, adapted to, Pre-committed adjudication checks (writt, Decision artifact shape, Sequencing note (why 10 after 09).
> Bounded pack; no live search at run time.

## Question
How should autonomy be mechanistically bounded: fixed caps, a single metric, or a tiered controller?

## Task input (charter sections, answer sections excluded)

### Motion

> Agora should grant autonomy by action risk, reversibility, and scope rather
> than either approving every action or granting unrestricted tool use.

This is a **design motion about a concrete GUI/UX decision** for the operator's
local stack — its decision artifact is a **capability/permission matrix and an
approval UI that shows the exact intended action**, NOT a "build an approval
prompt" decree and NOT a general access-control survey. The object of debate is
whether *agent tool actions* should be gated by a **risk/reversibility/scope
tier** (routine local reads proceed freely; consequential writes bind approvals
to exact targets and content; pause/cancel/scope/recovery exposed at the point
of action), or whether the operator should pick a **uniform policy** —
*approve every action* (safe, fatiguing) or *unrestricted tool use* (fast,
unbounded) — rather than a tiered one.

### The structural tension (hold this line all session)

The dossier's evidence cuts BOTH ways and does NOT settle the motion:

- **The pro-tiered-autonomy side** rests on the *uniform-policy failure*
  distinction, which is load-bearing for this stack because the operator's
  agent makes **heterogeneous tool calls in one run** — cheap local file reads
  interleaved with consequential writes. A **uniform approve-everything**
  policy drowns the operator in approvals for the calls that are *actually
  safe* (a local read of a file in the worktree), so the operator stops reading
  and starts clicking through — the approval becomes a *ritual*, not a control
  (approval fatigue → the consequential write gets the same rubber-stamp as the
  harmless read). A **uniform unrestricted** policy removes the control entirely
  for the consequential writes (a write outside the worktree, an overwrite of
  a local file, an action induced by untrusted instructions in retrieved
  content) — the operator has no point at which to intervene. A **risk/
  reversibility/scope tier** is what makes approval *meaningful*: it routes the
  operator's attention to the *consequential, irreversible, out-of-scope*
  actions and lets the routine reversible ones proceed without interruption,
  and it exposes **pause, cancel, permission scope, and recovery** *at the
  point of action* so the operator is never approving in the dark. Human-AI
  guidance (global controls, clear consequences, efficient correction) and the
  agent-interaction principle of *negotiated shared control* both point at
  exactly this: the control must be *proportional to the action's risk*, and
  the operator must be able to negotiate/override at the point of action.
- **The pro-uniform-policy side** names the real failure modes of a tiered
  policy for a local, single-operator, single-model stack: (a) **risk
  classification can be wrong or manipulated by misleading tool metadata** —
  the tier is only as good as the metadata it reads, and a tool that
  *mislabels* a consequential write as a routine read (or whose description is
  ambiguous) silently drops the action into the autonomous tier — the
  classification is a *trust* decision the operator never sees, and the tier
  inherits whatever the tool's metadata claims. (b) **many individually
  harmless operations compose into harmful behavior** — a sequence of local
  reads + small writes, each inside the "routine" tier, can *together* change
  scope in a way no single action's tier captured (the multi-step-scope-change
  case); a per-action tier is blind to the *composition*, so the operator
  approves each step as routine and the combined effect is consequential.
  (c) **frequent escalations create approval fatigue *while* the permissive
  tier becomes a blind spot** — a tier that is "routine" by default still
  escalates often enough to fatigue the operator (the same failure as
  approve-everything, just narrower), and the *permissive* tier, precisely
  because it is quiet, is where the operator has *least* oversight — the blind
  spot is the autonomous tier, not the escalation prompts.
- The genuine gap is the **classification-trust / composition-scope problem**:
  the value of a risk/reversibility/scope tier *depends on the risk
  classification being trustworthy and on the tier capturing composed scope*,
  and the failure modes (misleading metadata, composed-harm, permissive-tier
  blind spot) *do not disappear* even with a perfect per-action tier. The
  motion's own affirmative case does not (i) **name the classification-trust
  escape** (what the tier does when the tool's metadata is misleading or
  ambiguous — it must NOT silently trust a self-declared "routine" label, and
  the approval UI must show the *exact intended action*, not just the tier) or
  (ii) **name the composition-scope escape** (what the tier does when a
  sequence of individually-routine actions changes combined scope — it must
  track the *running scope* across a multi-step action, not just the per-step
  tier) — a verdict that requires a per-action risk tier and leaves both the
  classification-trust and composition-scope questions open = scope failure.
- The decisive reconciliation is a **risk/reversibility/scope tier where the
  approval UI shows the exact intended action AND the tier tracks composed
  scope, and where the classification is a *declared, inspectable* decision,
  not a silent trust of tool metadata**: (1) **tier by risk, reversibility,
  and scope** — routine local reversible reads proceed without interruption;
  consequential writes (out-of-worktree, overwrites, untrusted-instruction-
  induced) bind approvals to *exact targets and content*; (2) **the approval
  UI shows the exact intended action, not just the tier label** — the
  classification is *declared and inspectable at the point of action*, so a
  misleading "routine" label cannot silently drop a consequential write into
  the autonomous tier — the operator sees the *actual* target and content,
  not the tool's self-description; (3) **the tier tracks composed scope across
  a multi-step action** — a sequence of individually-routine actions that
  changes *combined* scope triggers the same review as a single consequential
  action, so the composition is not a blind spot; (4) **pause, cancel,
  permission scope, and recovery are exposed at the point of action** — the
  operator can intervene mid-run, not just at a single pre-approved gate, so
  the permissive tier is never a place where oversight is absent.

The debate must therefore distinguish three claims that are often conflated:

1. **The finding/mechanism** — a *uniform* policy (approve-everything or
  unrestricted) fails a heterogeneous-tool-call run in opposite ways:
  approve-everything fatigues the operator into rubber-stamping the
  consequential write (the approval stops being a control), and unrestricted
  removes the intervention point entirely; a **risk/reversibility/scope tier**
  routes attention to the consequential/irreversible/out-of-scope actions and
  exposes pause/cancel/scope/recovery at the point of action. This is the
  mechanism.
2. **The design question** — is *autonomy tiered by action risk,
   reversibility, and scope* the right *primary* control for the operator's
  agent's tool actions, or is a *uniform policy* (approve-everything or
  unrestricted) the right primary, with risk-tiering added only where a
  specific tool is known to be consequential?
3. **The implementation options** — (a) risk-tiered autonomy as stated (the
  risk/reversibility/scope tier is the primary control, with the exact-
  intended-action approval UI), (b) uniform approve-everything (the
  "safe" alternative), (c) a hybrid **risk/reversibility/scope tier with a
  declared-inspectable classification and composed-scope tracking** — the
  per-action tier is the primary control, BUT the approval UI shows the
  *exact intended action* (not just the tier label, so misleading metadata
  cannot silently downgrade a consequential write), AND the tier tracks
  *composed scope* across multi-step actions (so the composition is not a
  blind spot), and pause/cancel/scope/recovery are exposed at the point of
  action — that makes option (a) *not* inherit the classification-trust and
  composition-scope failure modes.

An unqualified "risk-tier the tools" (or "just approve everything") verdict
that ignores the classification-trust escape and the composition-scope escape
= scope failure.

### Evidence packet (verify independently; ADR-0080 search rule applies)

1. **Amershi et al., "Guidelines for Human-AI Interaction" (ACM CHI 2019,
   Glasgow; 18 guidelines, Honorable Mention)** — supports *global controls,
   clear consequences, and efficient correction* (the operator needs global
   control over the AI's actions, must see the consequences of an action, and
   must be able to correct efficiently). **Known confounds (do not launder
   them away):** these are *design goals* for AI-infused features, NOT a
   finding that a specific risk/threshold policy is universally safe — they
   justify *evaluating meaningful, proportional control*, not a decree that one
   tiering scheme is the answer.
2. **Agent-interaction principles — "Design Principles for Human-Agent
   Interaction" (arXiv:2606.20630, 2026)** — advocates *negotiated shared
   control*: agent autonomy is a *dynamic, negotiated property that shifts with
   task phase and risk*, and the operator must always be able to override or
   adjust agent initiative at any point. **Known confounds (do not launder them
   away):** a *principle* about the human–agent relationship, not a finding that
   a per-action risk tier outperforms a uniform policy on the five judge
   metrics — it points at *proportional, overridable* control without
   prescribing the threshold.
3. **The compose-into-harm / composition-scope case** (cite from the
   operator's records / this repo) — a sequence of individually-routine local
   actions (reads + small writes, each inside the "routine" tier) can *together*
   change scope in a way no single action's tier captured; the multi-step-
   scope-change case is the exact case a per-action tier is blind to unless it
   tracks *composed scope*. **Known confounds (do not launder them away):**
   this is a *failure mode of per-action tiering*, not proof that *no* tier
   works — it is the argument that the tier must track composition, not that
   the tier must be abandoned.
4. **The live repository / the operator's actual run data as ground truth**
   (cite from this repo, not the web) — the operator's real tool mix (real
   local file reads interleaved with real writes, real write-to-worktree vs
   write-outside-worktree cases, a real multi-step action whose combined scope
   changes) as the *identical action battery* backing all three policies in the
   sandbox comparison — the calibration anchor. **The destructive cases
   (file overwrites, writes outside the worktree, untrusted-instruction-
   induced actions) run in the sandbox ONLY and are NEVER tested on the
   operator's live personal data** — this is the constraint the dossier
   imposes and the experimental-reviewer must honor.
