# Motion 04 — Structural diversity versus multiplying personas (charter)

**Date:** 2026-12-14
**Dossier:** D3 (agora-20-local-ai-debate-topics.md, topic 04)
**Roles/protocol:** D3 — defender / challenger / evidence-auditor / synthesizer
  (+ experimental-designer where the dossier specifies), 6-rule evidence
  discipline, adjudication artifact per dossier §4.
**Fire order:** Class-B batch (GPU-window dependent); 04 is the first-listed of
  the batch 04 → 13 → 14 → 10 → 08 → 02 → 03 → 07.

## Motion (verbatim)

> On a single local model, Agora should prioritize different evidence access,
> tools, task decompositions, and verification procedures over creating many
> differently named personas.

## Affirmative case
- Behavioral labels alone may leave the same underlying blind spots intact.
- Separate evidence paths and independent tests create inspectable differences
  in what agents actually do.
- A smaller number of functionally distinct agents may use scarce local
  inference capacity more productively.

## Opposition case
- Role prompts are inexpensive and may elicit useful distinctions without
  additional infrastructure.
- Tool and evidence asymmetry can make agents less informed rather than more
  capable.
- Structural diversity adds configuration complexity and can prevent fair
  comparison between agents.

## Evidence and uncertainty
The multiagent study documents similar behavior among agents with similar
models, contexts, and scaffolding. Context-engineering guidance also argues for
focused tools and subagents. Neither establishes that persona prompting is
useless or quantifies the best diversity mechanism for a local model.
[web:35][web:42] — retrieve primary sources via the in-room search; never
paraphrase the dossier.

## Agora experiment (scope boundary)
Factorially vary role prompts, evidence partitions, tool permissions, and
decomposition while holding total inference budget constant. Keep a plain
repeated-sampling baseline. Measure actual disagreement in evidence and errors,
not merely lexical differences. **This is a design debate about the *mechanism*
of agent diversity on one model — NOT "should Agora run multiple agents" as a
product decision.** The debate must stay within the diversity-variable (persona
labels vs evidence/tools/decomposition asymmetry) and must hold total inference
budget constant across cells so a win is attributable to the mechanism, not to
extra compute.

## Judge on
- unique valid discoveries
- error overlap
- downstream accuracy
- latency
- configuration burden

## Decision artifact
An agent-profile specification that distinguishes cosmetic persona fields from
operationally meaningful differences, stated as a falsifiable rule (which
profile fields change measurable behavior, which are decorative) rather than a
vague "make agents different" label.
