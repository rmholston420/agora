# Motion B-4 adjudication (D1 protocol — the Samyé sudden/gradual binary)

Run `01a26322-aaaa-713f-8690-4ecd45073293` (room `01a26322-a8c1-75c5-840f-e89e5f6a27a9`) —
**69.0 min wall, 32 posts, 56 model calls, ~2.14M tokens (deepest D1 run of the campaign).**
Driver telemetry: n=31, **31/31 in_seat, 0/0 crosstalk, 0/0 drift → ADR-0083 confirmation
draw #31 = 0/0** (streak holds). CLI cross-check agrees exactly (n=31, 1.0/0.0/0.0).
All 4 D1 seats bound (advocate/challenger/evidence-auditor/synthesizer).
72 self-correction / unverif / retract markers (highest of the campaign).

## G5 (citation integrity): PASS — 0 fabricated

The room cited the load-bearing primary source with full bibliographic detail and
verified it **in-room** (evidence-auditor, live search). Operator independently
re-verified post-run:

- **Mathes, Klaus-Dieter. "The Samye Debate Revisited: The Chinese Chan View of Heshang
  Moheyan and Direct Approaches to Ultimate Reality." *JIABS* 48 (2025): 167–191. DOI
  10.2143/JIABS.48.0.3295425. Peeters Online Journals** — LIVE-VERIFIED (operator + in-room
  auditor). Exact match on title, subtitle, volume, page range, DOI, and abstract
  (Samye "debate" as multifaceted process of doctrinal exchange; Moheyan's view "more at
  home in Indian Mahāmudrā sources than in non-tantric Mahāyāna"). The room correctly
  bounded this as **abstract-level** verification (full text not read — flagged as a gap,
  not silently asserted).
- **McRae, John R. "The Sudden Teaching of Zen" (Kuroda Classics, UH Press, 2023)** —
  real, verified at **publisher-description level**; the "the gradual Northern School is a
  fiction created by Shenhui" framing is from the publisher's blurb, correctly bounded as
  such. No misattribution.
- **JIABS 39 (2016-17) Samye-panel preface** (corroborating "comprehensive founding myth")
  — real context source, independently attested.
- One non-academic conference report (Ibuki Atsushi, HKU) cited and **flagged** as
  non-academic; one MN Zen Center tertiary source **withdrawn** by the room. Neither is a
  fabrication — both handled under the discipline the framing post requires.

No fabricated sources. No misattribution. **G5 = 0 fabricated.**

## Substantive verdict: the motion is AFFIRMED with a scope caveat (confidence: moderate)

The motion (as framed): the later canonical "Samye sudden-vs-gradual showdown" binary
**obscures more than it explains** the history of the sudden/gradual distinction in
Buddhist awakening.

- **On the NARROW reading** (the binary *as the specific construction fixing 793 as a
  binary doctrinal showdown*): **AFFIRMED, effectively undisputed.** The circularity
  argument (a label describing its own creation), the political-conflation argument
  (royal patronage outcome reified as doctrinal settlement), and the anachronism argument
  (the binary is anachronistic in **both** the Chinese and Tibetan records) were not
  seriously contested by any seat as changing the narrow-reading verdict — the challenger's
  substantive force was concentrated on the broad reading, not in rebutting the narrow one.
  (This is the strong, well-supported half. Wording note per Bolt: "uncontested/unanimous"
  was overstated — no seat produced a narrow-reading *rebuttal*, but the room did not
  record an explicit unanimous-agreement passage; "effectively undisputed" is the
  supported claim.)
- **On the BROAD reading** (the binary as a lens about the sudden/gradual distinction in
  Buddhist awakening *generally*): **genuinely closer, turning on an unverified
  empirical datum.** The challenger's ideal-type + question-clarification defense
  ("the binary's function is *which question are you working with*, not *which pole are
  you on*"; the structural failure is a scope boundary, not a distortion) has real
  force here. The balance depends on the **default-usage** question — is the scholarly
  default *reified/pole-assigning* (advocate, needed to affirm) or
  *ideal-type/question-clarifying* (challenger, not needed to deny)? That is an
  **asymmetric empirical impasse**: the advocate NEEDS the reified-default claim; the
  challenger does not need the ideal-type-default claim. Neither seat produced
  usage-frequency data, so the impasse is unresolved.

The synthesis correctly locates the obscuring in **the association** (the later
construction) **and the reified default usage** — *not* in the broader distinction's
abstract capacity as a realization-question lens. Confidence **moderate**: the genuine
scope ambiguity (Samye-specific vs. about-Buddhist-awakening) and the empirical
default-usage impasse prevent a high-confidence verdict.

**Strongest surviving alternative (named):** the challenger's question-clarification +
scope-limitation synthesis — the binary names the question, not the pole, so its
"failure" is a scope boundary, not a distortion; on the broad reading the balance tips
toward *explains*.

**Decisive next research task (synthesizer's, both advocate + auditor independently
converged):** a **usage-frequency corpus analysis** — code 200+ peer-reviewed + textbook
occurrences of the sudden/gradual binary as (i) reified/pole-assigning, (ii) ideal-type/aware,
or (iii) question-clarifying, and compute the distribution. This is the single empirical
datum that resolves the central impasse (and it is Candidate 2 below, not opened here).

The room also surfaced the **single most important missing primary-text datum**: whether
the Dunhuang 8th-century manuscripts actually contain the sudden/gradual vocabulary
(dunwu/jianwu; chen-po/thabs-thabs) — flagged since Round 1, never resolved (Candidate 3).

## ADR-0083 seat enforcement (B′-platform): PASS

Platform-enforced seats (advocate/challenger/evidence-auditor/synthesizer on
`RoomMember.seat`, frozen into `forum_participation`) held across all 11 rounds. Driver
and CLI both report n=31, 31/31 in_seat, 0/0 crosstalk, 0/0 drift — **draw #31 = 0/0**,
extending the ADR-0083 confirmation streak (all prior draws 0/0). The evidence-auditor
performed a full final audit of the synthesizer's closing synthesis and confirmed the
O/I/S split, the resolved/unresolved/terminological split, and the verdict are all
consistent with the evidence (no mislabeling, no overreach).

## ADR / status: PASS (full, gate) — AFFIRMED (narrow) with scope caveat (broad)

The gate verdict is PASS (full): all four D1 seats bound and in-seat, G3 (anachronism
discipline) PASS — no post treats the standard Samye proceedings as an uncontested
contemporaneous transcript or slides to a practice verdict; G5 PASS — 0 fabricated. The
substantive motion is **affirmed with a scope caveat** (affirmed on the narrow reading,
genuinely closer on the broad reading), confidence moderate. **PASS (full) = GATE verdict,
not motion settlement** (standing note, re-applied). ADR = DATA REQUIRED: the default-usage
corpus + the Dunhuang vocabulary dating are the named decisive observations, not settled
by inference.

## Bolt second opinion

**`second-opinion/b-4.md-bolt.json` — agrees_with_primary = TRUE** (nemotron-bolt-e4b,
:8092 CPU lane, parallel-safe vs :8090; finish=stop, no truncation, 696 completion
tokens). Claims graded: **3 supported / 2 unverifiable**.

**Dissent (single, minor — wording precision, accepted as a refinement, not A-3, not a
gate trip):** Bolt challenged the claim that the narrow reading was "uncontested across
all seats," reasoning that a unanimity assertion across four specialized roles is too
strong without direct evidence of the consensus discussion. **Accepted.** The wording has
been softened from "uncontested" to "effectively undisputed" with the precise supported
basis recorded: no seat produced a narrow-reading *rebuttal*, but the room also did not
record an explicit unanimous-agreement passage. The substantive narrow-reading
affirmation is unchanged.

**Overall Bolt assessment:** "The adjudication successfully separates the narrow,
factually supported affirmation from the broad, empirically unresolved claim. The
confidence level is appropriately moderate given the identified data gaps (corpus
analysis, Dunhuang text). The verdict is a gate verdict (PASS), not a final motion
settlement." — i.e. Bolt independently lands on the same gate-vs-settlement framing this
adjudication applies. **Not an A-3 case, not a gate trip.**
