"""EXP-1 ablation arms (02's 4-arm sealed-brief design, pilot = first 3).

The four arms differ ONLY in seat count + round-1 independence convention:

- ``default``            — debate from start (the series standard: seats see
                           each other from round 1).
- ``independent_briefs`` — advisory independence: round 1 is written as if
                           other seats' round-1 posts are unavailable; the
                           constraint self-enforces in a visible room (02
                           measured 3/3 compliance this way).
- ``single_agent``       — one seat (synthesizer) works the motion alone
                           across three self-rounds (research, self-critique,
                           final). Cost baseline for the CR metric.
- ``sealed_platform``    — NOT implemented in the ops harness: it requires
                           platform visibility scoping in ``context_loader.py``
                           (separate product work, own ADR). Listed for
                           completeness of the 02 design.

Selection: ``AGORA_DEBATE_ARM`` env var at driver launch (default ``default``).
Pre-registration discipline: the motion MANIFEST (which motions, which arms,
the decision rule) is frozen in a JSON file BEFORE the first arm launches —
a manifest edited after seeing any arm's result invalidates the decision
rule (same class of failure as post-hoc gate rationalization).
"""
from __future__ import annotations

import os

# (profile_key, seat_name) — profile keys are the §23.1 forum profile set.
DEFAULT_SEATS = [
    ("investigator", "defender"),
    ("critic", "challenger"),
    ("auditor", "evidence-auditor"),
    ("synthesizer", "synthesizer"),
]

SINGLE_AGENT_SEATS = [("synthesizer", "synthesizer")]


def resolve_arm() -> str:
    arm = os.environ.get("AGORA_DEBATE_ARM", "default").strip().lower()
    if arm not in ("default", "independent_briefs", "single_agent", "sealed_platform"):
        # Fail closed: a typo must not silently run the wrong arm of an
        # experiment whose decision rule depends on arm identity.
        raise SystemExit(
            f"AGORA_DEBATE_ARM={arm!r} not one of default|independent_briefs|"
            f"single_agent|sealed_platform (sealed_platform is platform work, "
            f"not runnable from the ops harness)"
        )
    return arm


def seats_for(arm: str) -> list[tuple[str, str]]:
    if arm == "single_agent":
        return SINGLE_AGENT_SEATS
    if arm in ("default", "independent_briefs"):
        return DEFAULT_SEATS
    raise SystemExit(f"arm {arm!r} is not ops-runnable")


#: Round-1 independence nudge appended to the round-1 protocol for the
#: independent_briefs arm (advisory convention — the visible room cannot
#: physically hide posts; 02's measurement showed seats honor it).
INDEPENDENCE_NUDGE = (
    " ADDED ROUND-1 CONSTRAINT (independent-briefs arm): write your round-1 "
    "position as if NO other seat's round-1 post exists — do not reference, "
    "agree with, or rebut another seat's opening; treat any you see as "
    "unavailable until round 2. The synthesizer MAY read prior round-1 posts "
    "(its role is integration). State in one line whether you complied, so "
    "the adjudicator can measure SC/CR compliance the way motion 02 did."
)

SINGLE_AGENT_NUDGES: list[str] = [
    (
        "Round 1 (research): read the operator FRAMING post — it is the "
        "authoritative charter (do not rely on memory). State your position "
        "on the motion with confidence, grounded in live search of the "
        "primary sources (cite them). Label load-bearing claims as "
        "observation / interpretation / speculation. State the strongest "
        "counterargument to your own position."
    ),
    (
        "Round 2 (self-critique): you are the sole seat. Cross-examine your "
        "own round-1 claims the way an auditor would: verify each quotation "
        "and citation against its source (live search), flag any load-bearing "
        "claim that lacks a checkable citation or conflates observation with "
        "interpretation, and re-state what evidence would change your "
        "conclusion. Update confidence levels where the evidence moved you."
    ),
    (
        "Round 3 (closing): post (a) a layered map separating OBSERVATIONS "
        "from INTERPRETATIONS from SPECULATIONS, (b) the split of resolved / "
        "unresolved / terminological points, and (c) your final position with "
        "the strongest surviving alternative named. Then add a final section "
        "headed '## Candidate follow-up motions' (up to 3, same format as the "
        "multi-seat protocol): statement, trigger evidence, scope boundary, "
        "load-bearing gate. These are candidates for operator curation only."
    ),
]
