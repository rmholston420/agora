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
                           **PLATFORM-BLOCKED (amendment A1, 2026-12-08):**
                           a 1-seat room is invalid — every room mode
                           requires >=3 members (composition.py §14.2). Kept
                           in the resolver for completeness; superseded by
                           ``cost_baseline``.
- ``cost_baseline``      — amendment A1 replacement for ``single_agent``:
                           one WORKING synthesizer (identical 3 self-rounds)
                           + two SILENT-observer ballast seats (authoritatively
                           assigned to stay silent; they exist only to keep the
                           room a valid 3-member composition). CR baseline.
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

#: Amendment A1 (2026-12-08): the CR baseline. One WORKING synthesizer + two
#: SILENT-observer ballast seats. The observers are assigned their role by the
#: driver's C-3 seat-assignment block (the mechanism the B-5 canary validated)
#: — the platform has no per-member mute, so "non-voting" is a role the driver
#: pins authoritatively, not a permission. The two ballast handles are
#: role-neutral so _seat_assignment_block maps them to the "silent ballast"
#: role via the COST_BASELINE role table below (the D2-style
#: "**role** (Agora seat: handle)" annotations would need charter edits, which
#: the frozen pilot charters must not receive).
COST_BASELINE_SEATS = [
    ("synthesizer", "synthesizer"),
    ("critic", "observer-1"),
    ("auditor", "observer-2"),
]


def resolve_arm() -> str:
    arm = os.environ.get("AGORA_DEBATE_ARM", "default").strip().lower()
    if arm not in (
        "default",
        "independent_briefs",
        "single_agent",
        "cost_baseline",
        "sealed_platform",
    ):
        # Fail closed: a typo must not silently run the wrong arm of an
        # experiment whose decision rule depends on arm identity.
        raise SystemExit(
            f"AGORA_DEBATE_ARM={arm!r} not one of default|independent_briefs|"
            f"single_agent|cost_baseline|sealed_platform (sealed_platform is "
            f"platform work, not ops-runnable)"
        )
    return arm


def seats_for(arm: str) -> list[tuple[str, str]]:
    if arm == "single_agent":
        return SINGLE_AGENT_SEATS
    if arm == "cost_baseline":
        return COST_BASELINE_SEATS
    if arm in ("default", "independent_briefs"):
        return DEFAULT_SEATS
    raise SystemExit(f"arm {arm!r} is not ops-runnable")


def muted_for(arm: str) -> set[str]:
    """ADR-0081 (2026-12-08, pilot v2): the seat names the driver must mark
    ``muted: true`` at room create. ``cost_baseline``: the two ballast
    observers are muted AT THE PLATFORM LEVEL — the universal scheduler gate
    (``scheduler._create_activation``) never activates a muted seat, so they
    post 0 and burn 0 tokens (permission-enforced silence). This replaces the
    instruction-enforced A2 standby task, which failed both F5 canaries (a
    woken member grabs the visible role regardless of instruction). Every
    other arm mutes nothing (byte-identical pre-ADR-0081 behavior).
    """
    if arm == "cost_baseline":
        return {seat for _, seat in seats_for(arm)[1:]}
    return set()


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

#: Amendment A1: the ballast seats' role in the CR-baseline room. They are
#: assigned SILENT BALLAST (not a debate role) by the driver's seat-assignment
#: block. The platform has no per-member mute, so the "non-voting" property is
#: a role pinned authoritatively by the driver, re-asserted every round. The
#: synthesizer's 3 self-rounds are byte-identical to the (blocked) single_agent
#: arm's nudge, so the baseline is the same working procedure + ballast ballast.
BALLAST_ROLE = "silent ballast (non-voting observer)"

#: The role the driver's C-3 seat-assignment block assigns to each ballast
#: handle (the D1_SEAT_ORDER positional fallback would mislabel a 3-seat room,
#: so the driver uses this table for the cost_baseline arm).
COST_BASELINE_ROLES: dict[str, str] = {
    "synthesizer": "synthesizer (sole working seat)",
    "observer-1": "silent ballast (non-voting observer)",
    "observer-2": "silent ballast (non-voting observer)",
}

#: Re-asserted on EVERY round for the cost_baseline arm (amendment A2):
#: per-seat addressing. Attempt 1 (run 01a25414) FAILED F5a: the nudge is a
#: room-level broadcast, and a ballast seat with NO task of its own executed
#: the visible synthesizer task (observer-1 posted "Sole working seat
#: (synthesizer) — Round 1 position"). Fix: each round is addressed per seat,
#: and each ballast seat gets a small AFFIRMATIVE task (one standing-by line)
#: rather than a negative-only "stay silent" — an agent with an explicit own
#: task does not default to the visible task.
BALLAST_STANDBY_TASK = (
    "Your task for this round is EXACTLY ONE line, nothing more: "
    "\"{seat}: standing by — no position taken.\" Do NOT take a position, "
    "do NOT search, do NOT call any tool, do NOT comment on or engage the "
    "synthesizer's post. Post that one line and stop."
)
