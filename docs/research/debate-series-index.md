# Agora Research Debate Series — Master Index

Forty-one motions across four dossiers, run as Agora evidence-governed
forums (primary on :8090, second opinion on :8092 Bolt). Each motion:
forum debate → adjudication artifact → Bolt evidence-auditor diff → final
artifact under `docs/research/adjudications/`.

## Dossiers

| Doss. | File | Motions | Domain |
|-------|------|---------|--------|
| D1 | `agora-research-debate-topics.md` | 15 | IE origins (5), Buddhism (5), agentic architecture (5) |
| D2 | `agora-ane-i1-debate-dossier.md` | 6 | ANE ancestry (3), Y-DNA I/I1 (3) |
| D3 | `agora-20-local-ai-debate-topics.md` | 20 | architecture, RAG, GUI/UX, coding, Python |

## Per-dossier protocols (authoritative for their motions)

- **D1:** 5 roles (defender / challenger / evidence auditor / synthesizer /
  experimental designer) + 6-rule evidence discipline + adjudication artifact
  format, all in the dossier's §4. Suggested opening: IE-1, B-1, A-2.
- **D2:** 5 roles (advocate / alternative-advocate / methods auditor /
  contextual auditor / adjudicator) + 10 rules + rounds A–F + 5-dimension
  scoring rubric (evidence fidelity 30 / model discrimination 25 /
  methodological control 20 / cross-disciplinary discipline 15 /
  updating 10), plus a citation-integrity gate (invented sample or source →
  correction before scoring). Suggested opening: I-2, then ANE-1.
- **D3:** run contract → sealed opening briefs → evidence exchange →
  source/experiment audit → conditional synthesis (with ADR status) →
  compute-matched protocol ablation. Reproducibility contract table
  (model/hardware/agent/data/resources/outcomes/reliability) applies to all.

## Execution pipeline (per motion)

1. Seed the forum room: motion verbatim + scope + evidence packet + the
   dossier's roles/rules/rounds mapped into the room charter; SearXNG live
   so members retrieve primary sources (never paraphrase the dossier).
2. Forum runs on :8090 (3 members; the dossier's auditor/verifier role is a
   4th seat when the dossier specifies 4+ roles).
3. Adjudication artifact per the dossier's format → `adjudications/<id>.md`.
4. `ops/research/second_opinion_bolt.py --motion <ID> --artifact <file>`
   → `second-opinion/<id>-bolt.json` (CPU lane, parallel-safe).
5. Final artifact merges the Bolt diff (agreement/dissent) → commit.

## Suggested series order

Opening sequence (one per dossier, interleaved): **IE-1 → I-2 → 02**
(D1/D2/D3 openers — integration of heterogeneous evidence, the freshest
published model [McColl 2026], and the process-integrity meta-test).
Then: B-1 → ANE-1 → 04 → A-2 → ANE-2 → 05 → A-3 → ANE-3 → 15 → A-4 → I-1 → 03
→ A-5 → I-3 → 13 → … (alternating dossier, following each dossier's
suggested sequence within itself).

Status: queued behind r15 close + ADR-0078/0079 settings verification.
