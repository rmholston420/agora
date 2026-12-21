# Motion 02 — Independent-initial-findings ablation protocol (DRAFT)

- **Status:** DRAFT, not frozen. Extracted 2026-12-21 from the adjudication
  (`ops/research/adjudications/debate-02/02-adjudication.md`, verdict:
  D3 protocol PASS (full), ADR status "experiment required").
- **Scheduling constraint:** NOT fireable while §23 v7 holds the single
  :8090 slot. Requires exclusive slot + 12-point pre-flight.
- **Sign-off:** operator only. Freeze = compute SHA-256 of this file and
  record it below; any edit after freezing invalidates the run.

## 0. Pre-registration block

- **Pre-registered:** `<date of sign-off>`
- **Frozen SHA-256:** `<to be computed after sign-off>`
- **Model + settings (PROPOSED, operator to confirm):** `mu_d`
  (Muse-Glimmer-1.5-30B-INT4-Q4_K, router :8090, `mu-d-main`,
  PVID `01a29721-bf95-76a8-8029-20747be084c0`); temperature **0.2**;
  max_tokens **4096** per completion; context window **131072**.
  Identical for all arms.
- **Run order:** randomized; record seed in the run log.
- **Invalidation:** any post-hoc change to arms, metrics, thresholds,
  compliance gate, or decision rule invalidates the run.

## 1. Question

Does requiring independently recorded initial findings (discipline
convention, option b) — versus debate-from-start (option c) — preserve
minority evidence and reduce anchoring in Agora's shared-room forum, at
acceptable compute cost? (Sealed first round, option a, is a platform
change and is a conditional fourth arm, §2.)

## 2. Arms (compute-matched, ±10% tokens)

1. **Single-agent** — one seat, no debate.
2. **Independent-briefs (b)** — all seats post an initial brief before
   reading others' posts (discipline convention, same visible room).
3. **Debate-from-start (c)** — status quo; seats read and respond freely.
4. **Sealed-via-platform-change (a, CONDITIONAL)** — posts hidden until
   round end. **Blocked on a platform change** (shared-room visibility);
   v1 of this protocol runs arms 1–3 only. Arm 4 activates only after
   the platform change lands and is separately pre-registered.

## 3. Motions

≥10 pre-registered motions, stratified by shape: hidden-profile-shaped
(distributed evidence) and shared-evidence collaborative. Motion list
frozen at sign-off; no substitution mid-run.

## 4. Primary metrics (operational definitions — PROPOSED)

- **MES — minority-evidence survival:** fraction of evidence items that
  were minority-held in initial briefs and still cited in the synthesis.
- **SC — stance convergence:** share of seats whose final stance matches
  the majority stance, minus the same share in initial briefs
  (positive = convergence beyond the starting distribution).
- **CR — cost ratio:** median tokens per arm ÷ single-agent median tokens.
- **DER — discipline-effect ratio:** MES(arm 2) ÷ MES(arm 3) — the single
  number the ADR needs.

## 5. Compliance gate (arm 2 only)

<80% of seats produce a brief with no reference to earlier seats' content
→ arm-2 data **discarded** (not reinterpreted). Measured from the
transcript, as the adjudication did for debate-02 itself (zero cross-references).

## 6. Decision rule (pre-registered, from the adjudication)

- **Adopt (b)** if MES ≥20% AND SC ≥15% AND CR <1.5 (all three).
- **Reject** if any of the three fails.
- **DER < 0.3** → prioritize the platform change (arm 4) over convention.
- If (b) is adopted conditionally, the amendment is SHOULD for
  hidden-profile / distributed-evidence tasks, advisory for
  shared-evidence collaborative tasks, with sunset after 10 debates or
  ablation completion.

## 7. What this protocol does not decide

- Whether a MUST (not SHOULD) is enforceable in a shared room — the
  adjudication ruled it a protocol fiction without enforcement.
- The platform change for arm 4 (sealed rounds) — separate design work.
