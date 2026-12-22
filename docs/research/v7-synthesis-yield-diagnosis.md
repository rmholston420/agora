# Synthesis-yield diagnosis — §23 v7 on mu_d

Date: 2026-12-21 23:20 EST. Evidence from the packaged DB
(`agora-app-postgres`, role `agora`) and `backend/src/agora/`.
Sampled run: `01a29b57-a8e3-7974-8167-e36741891eee` (v7, panel arm,
completed/`synthesis_complete`, 0 artifacts). Comparator:
`01a21141-fe24-7696-8404-8e4ed922c360` (older, 4 synthesis artifacts).

## What happened

All 9 v7 runs terminate `synthesis_complete` with ~no synthesis.
The tool layer is healthy (last 3h: web_search 196 ok, library_search
53 ok, fetch_url 19 ok / 1 failed). The collapse is three stacked
causes, in order of the run:

### 1. Investigators/auditors never fetch — no passages, no claims

Every activation in the sampled run spent all 4 decisions on
`web_search` (18 ok) and `library_search` (6 ok); **zero fetch_url,
zero posts, zero claims**. The context bundle confirms the model was
instructed correctly ("only fetch_url creates citable passages …
propose_claim with that passage as evidence"), and d1 hits *did* carry
fetchable URLs (aclanthology.org, mdpi.com, oadoi.org). The model
re-searched with narrower queries instead of fetching a hit it held.

This is **systemic, not mu_d-specific**: the older comparator run's
first investigator also searched 4× and never fetched. History-wide
fetch_url is 172 ok / 113 failed (40% `machine_reason: "empty"` —
JS-heavy pages extract no text), and Tavily-era runs fetched only
1–4×/run, the same order as v7. The "successful" older run's
synthesis was an explicit **evidence-gap synthesis from model
knowledge** ("No in-room claims were proposed … Literature references
are recalled from training data"), not evidence-backed findings.
Search quality (off-topic / URL-less hits, empty snippets on
aclanthology results) makes re-searching feel rational to the model.

### 2. The synthesizer searches instead of submitting — v7-specific

The sampled run's synthesizer activation (completed, 4 decisions)
emitted only `tool_request`s. Its reasoning, verbatim in spirit:
"permitted actions library_search, read_passages … maybe only tool
requests allowed? But schema allows o…". Root cause: the run-frame
field `permitted_actions` is **not an action whitelist** — it is
`authorized_tools(role, phase)` (context_loader.py:1117), i.e. tool
names only. The action schema (separate section) documents
`submit_synthesis`. Qwen3.8-27B read through and submitted on d1 in
the comparator; mu_d conflated the two lists, saw no submit_synthesis
in `permitted_actions`, and burned its budget searching for evidence
to synthesize that did not exist. Even the correct empty-context
behaviour (gap synthesis) never happened.

### 3. Phase-exit closes green anyway

`_synthesis_rejected` (phase_exit.py:252) only flags a failed
synthesis via (a) a `validation_error` outcome row or (b) a
**failed** synthesizer activation. A synthesizer that *completes*
having never called `submit_synthesis` matches neither fingerprint,
so `_close(fallback=False)` → `synthesis_complete` → DONE. The run
looks successful in every aggregate while containing nothing.

## Fixes (ranked)

1. **Rename/annotate `permitted_actions`** in the run frame to
   `authorized_tools` (or add an explicit line: "These are *tools*.
   The action schema lists all actions; in SYNTHESIS phase the
   action is `submit_synthesis` — submit a gap synthesis if no
   claims exist, do not search."). One-line context change; unblocks
   mu_d synthesis immediately. Verify with a single-run probe.
2. **Phase-exit fingerprint**: treat a SYNTHESIS-phase run with a
   completed synthesizer activation and **zero** `submit_synthesis`
   attempts (no artifact, no validation_error, no tool_request-only
   completion) as `rejected_synthesis` → fallback. Closes the
   third §18.3 hole; degenerate runs stop closing green.
3. **Fetch discipline**: the 4-decision cap plus re-searching is the
   trap. Either (a) prompt-level: "fetch the best hit from your first
   search before searching again", or (b) structural: reserve the
   last decision for fetch/post. Also worth testing whether
   fetch failure guidance (`machine_reason: empty`) should steer to
   a different hit rather than a new query.
4. **Search distribution**: Forage URL-less drops and empty snippets
   feed the re-search loop, but Tavily runs showed the same fetch
   rates — deprioritize until 1–3 land.

## Verdict

v7's zero yield is **not a provider outage and not a search
failure**. It is (a) a long-standing fetch-discipline gap that makes
every synthesis evidence-free, (b) a prompt-clarity bug that mu_d
tripped on and Qwen3.8-27B did not, and (c) a phase-exit blind spot
that labels the result green. A re-fire without fix 1 is wasted
GPU time; a mu_d-vs-Tavily A/B without fix 1 measures the same
bug twice.
