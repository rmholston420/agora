# ADR-SDX-014 — A model-fabricated citation degrades to a visible, support-less post (not a dead workflow)

**Status:** Accepted (T-SDX-50 live soak, 2026-11-30)
**Supersedes:** the "a missing passage raises" behavior of
`quote_verifier.verify_quote_for_passage` on the agent action paths

## Context

The T-SDX-50 live soak (loopback `:8090`, run
`ba92457d-0fbb-474b-a858-db45eda26d1c`) produced **two** `failed/workflow
dead` activations with one identical signature (DBOS
`dbos.workflow_status.status = ERROR`, empty `error`, `recovery_attempts=1`):

```
run_activation → commit_batch_step → _forum_apply_post
  → quote_verifier.verify_quote_for_passage
    → select(Passage).scalar_one()  →  sqlalchemy.exc.NoResultFound
```

In both occurrences the model's `publish_post` batch carried a
`citations` entry whose `passage_id` does not exist in the corpus — a
hallucinated reference (the prompt forbids it: "passage_id UUIDs (never
invent one)", but the 27B model invented one regardless). The verifier's
deliberate "raise loud" design (documented as a guard against silently
recording an unverifiable citation) is correct for an *operator-submitted*
citation, but on the **model action path** the `NoResultFound` escaped the
durable DBOS step → workflow ERROR → `reconcile_dead` reaped the activation
as `failed/workflow dead`. Each dead activation had a **succeeded twin**
for the same agent, so no data was lost and the room kept converging — but
the agent's substantive claim was silently discarded: the whole post was
uncommitted, not just the bad citation.

The same latent shape existed at all four research call sites
(`controller.py`: post citations ×1, claim evidence links ×2, synthesis
evidence ×1) — same `verify_quote_for_passage` call, same FK constraint on
`PostCitation.passage_id` / `EvidenceLink.passage_id` (a missing passage
could not even be written as a `not_found` row).

## Decision

A **missing** passage is a model error, not an integrity failure: the
applier now guards with `quote_verifier.passage_exists()` and **skips** the
citation (the post stays visible; the link contributes no support — exactly
§13.1's "nonmatching links remain visible but contribute no support"
semantics, applied to a missing passage instead of a mismatched quote).
`verify_quote_for_passage` keeps its raise-loud contract for
operator/operator-service callers; its docstring now states that agent
action paths MUST guard first.

Changed call sites (all four + the forum path):
- `services/forum_controller.py` `_forum_apply_post` (the soak's crash)
- `services/controller.py` post citations, claim evidence (v1), claim
  evidence (revise)

Behavior for a valid citation is byte-identical (no path change when the
passage exists). A batch mixing one real + one fabricated citation commits
the post with exactly the real citation stored verified.

## Consequences

- A model citation mistake can no longer kill a durable activation; the
  worst case is a visible claim with reduced support — which is what §13.1
  already treats as the normal non-match case.
- `PostCitation.passage_id` remains a hard FK (operator paths still fail
  loud on a missing reference; the corpus is the citation authority).
- The deterministic moderation `fabricated_citation` signal (S4) remains the
  detection layer for *mismatched* quotes; a *missing* passage no longer
  reaches it (there is no citation row to signal against) — acceptable: the
  visible post is the audit trail, and the §13.1 mode column stays truthful
  for every stored citation.
- Minor residual noted in the T-SDX-50 report (D5): `close_session` leaves
  `room.status=running` with no active run — cosmetic status lag, tracked
  for a follow-up, not fixed here (the reconcile-detached pass tolerates
  it; the room is never eligible for dispatch while `active_run_id` is NULL).

## Evidence

- `tests/integration/test_forum_execution_soc66.py::test_forum_publish_post_fabricated_citation_does_not_kill_activation`
  (real durable worker path, fake model: post visible, real citation stored
  `exact_match`, fabricated id skipped, activation `completed`).
- `test_forum_execution_soc66.py` 4/4, `test_controller.py` +
  `test_publication_t61.py` + `test_research_publication_soc8.py` 318/318,
  `test_evidence_t56.py` 12/12, ruff + mypy clean.
- Soak forensics: worker log tracebacks 15:12:12 / 16:48; DBOS
  `workflow_status` rows for `act:01a22e15-…` and `act:01a22e6c-…`.
