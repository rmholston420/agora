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
- ``deep``               — 2026-12-12 operator-requested "deepest" research
                           debate (origin-debate series): SIX working seats
                           (three model advocates + linguistics/history
                           auditor + archaeogenetics auditor + synthesis
                           judge) across a SIX-nudge protocol (five rounds +
                           final synthesis). Composed as an ``open_forum``
                           room (ADR-0039: 3-6 members, any role mix), so it
                           is compositionally valid with NO backend change.
                           Every seat is UNIQUE (advocate-a/b/c are distinct
                           bound seats), which is what the ADR-0083
                           B'-platform identity channel requires — the three
                           advocates share the ``investigator`` enum role but
                           carry distinct seats, so they can tell themselves
                           apart. Select with ``AGORA_DEBATE_ARM=deep`` +
                           ``AGORA_DEBATE_SEAT_ENFORCE=1``. The default
                           4-seat / 3-round path is byte-identical (the
                           33/33 seat streak is untouched).

Selection: ``AGORA_DEBATE_ARM`` env var at driver launch (default ``default``).
Pre-registration discipline: the motion MANIFEST (which motions, which arms,
the decision rule) is frozen in a JSON file BEFORE the first arm launches —
a manifest edited after seeing any arm's result invalidates the decision
rule (same class of failure as post-hoc gate rationalization).
"""

from __future__ import annotations

import hashlib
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

#: 2026-12-12 operator "deepest" research-debate arm (origin-debate series).
#: Six WORKING seats, each a UNIQUE bound seat (the ADR-0083 identity channel
#: requires uniqueness — see the module docstring). The three advocates share
#: the ``investigator`` enum role (a valid open_forum mix, ADR-0039) but carry
#: DISTINCT seats, so they can tell themselves apart in a visible room.
#: (enum role, unique seat)
DEEP_SEATS = [
    ("investigator", "advocate-a"),
    ("investigator", "advocate-b"),
    ("investigator", "advocate-c"),
    ("auditor", "linguistics-auditor"),
    ("auditor", "archaeogenetics-auditor"),
    ("synthesizer", "judge"),
]

#: The six-nudge protocol (five rounds + final synthesis). Matches the
#: operator's origin-debate dossier round structure EXACTLY: independent
#: openings -> shared evidence ledger -> cross-examination -> adversarial
#: tests of the strongest rival -> revised models -> judge synthesis.
#: The round-1 nudge has the driver's authoritative seat-assignment block
#: prepended (debate_session.main), same as the default arm.
DEEP_NUDGES: list[str] = [
    (
        "Round 1 (independent opening models): the room's MOTION, its scope, "
        "the six seats, the evidence discipline, and the round protocol are in "
        "the operator FRAMING post above — read it first; it is the "
        "authoritative charter (do not rely on memory). Each of the THREE "
        "ADVOCATES states its initial model of the question, the evidence for "
        "it, and its OWN weakest necessary assumption — written as if the "
        "other seats' openings do not yet exist. The TWO AUDITORS each post "
        "the domain checklist they will hold the debate to (linguistics/"
        "history: forms, sound correspondences, source chronology, translation "
        "provenance, ethnonym usage; archaeogenetics/archaeology: sample "
        "attribution, calibrated dates, source proxies, model "
        "non-uniqueness, sampling bias). The JUDGE posts the adjudication "
        "framework: the competing models, the pre-committed discriminating "
        "tests, and the explicit inference limits (which conclusions a single "
        "source, sample, or haplogroup CANNOT support). Consensus is NOT "
        "required; no winner is assumed."
    ),
    (
        "Round 2 (shared evidence ledger): build ONE shared ledger. Every "
        "advocate adds its load-bearing claims as ledger entries, EACH: claim "
        "/ source (author, year, DOI, precise passage or table) / evidence "
        "class / observation (what is actually measured) / inference (what "
        "history is drawn from it) / date (sample date vs event date vs "
        "source-composition date kept separate) / dependence (shared samples "
        "or reused translations) / at least one alternative / confidence with "
        "a reason / the test that could move it. The TWO AUDITORS verify "
        "quotations and citations against live primary sources (use web "
        "search) and REJECT or quarantine any entry whose citation is "
        "untraceable or conflates observation with interpretation. The JUDGE "
        "confirms which entries survive and which are quarantined."
    ),
    (
        "Round 3 (cross-examination): cross-examine the WEAKEST INFERENCE "
        "BRIDGE, not the weakest seat. Each advocate attacks the rival model's "
        "load-bearing bridge that it judges weakest, and must state what "
        "evidence would change its own conclusion. The linguistics/history "
        "auditor checks forms, sound correspondences, chronology, and "
        "source-independence across the ledger. The archaeogenetics auditor "
        "checks sample attribution, calibrated dates, source proxies, model "
        "non-uniqueness (an admixture coefficient is a model output, not a "
        "genealogy), and sampling bias. Every seat re-states what would "
        "materially change its position."
    ),
    (
        "Round 4 (adversarial tests): each advocate must now test the "
        "STRONGEST version of its RIVAL's model — steelman it, then attempt "
        "to falsify it with a concrete discriminating test (an observable "
        "that one model predicts and the other does not). An advocate that "
        "cannot produce such a test says so explicitly. The auditors rule on "
        "whether each proposed test is actually discriminating (predicts "
        "different outcomes for different models) or merely generic. The JUDGE "
        "tracks which claims SURVIVED the strongest adversarial pass and which "
        "collapsed."
    ),
    (
        "Round 5 (revised models): each seat posts its REVISED position, "
        "naming exactly what changed since round 1, what did NOT change, and "
        "why — claims that changed only under a citation, not under "
        "pressure, are retracted or downgraded. The two auditors post their "
        "final domain assessments (which ledger entries are sound, which "
        "remain quarantined, and the domain's most load-bearing unresolved "
        "item). No new claims are introduced this round — only revisions of "
        "what was already argued."
    ),
    (
        "FINAL (synthesis — the JUDGE posts, then every seat signs off). "
        "MANDATORY AND DISTINCT FROM ANY EARLIER ADJUDICATION: if the JUDGE "
        "has already posted an adjudication or framework in a prior round, or "
        "has said 'I yield' / 'the session is complete', that does NOT satisfy "
        "this deliverable — the JUDGE must STILL post the layered map, the "
        "inference ladder, and the next-discriminating-observation in response "
        "to THIS nudge now. A mid-run 'I yield' is not session closure; the "
        "final synthesis is the closing deliverable and is posted here. The "
        "JUDGE posts (a) a layered map separating the ROBUST conclusions "
        "(survived the strongest adversarial pass, citation-verified) from "
        "FAVORED interpretations (better-supported but not settled) from "
        "UNRESOLVED alternatives (the discriminating tests that would settle "
        "them, each as a concrete observation); (b) an explicit INFERENCE "
        "LADDER — for the debate's central question, which levels are "
        "supported (individual / close ancestry / wider group / founding "
        "lineage / exact locality / language / name), which are not, and why "
        "each step above a supported level is NOT established; (c) the single "
        "most valuable NEXT discriminating observation for each unresolved "
        "item. The JUDGE does NOT declare a winner if the evidence does not "
        "discriminate — 'present evidence does not discriminate between the "
        "models' is a valid, expected result when accompanied by the concrete "
        "discriminating test. Historical probabilities are NEVER assigned. "
        "Each advocate then posts one line confirming its final position; "
        "each auditor one line confirming its final domain assessment. Then "
        "the JUDGE adds a final section headed '## Candidate follow-up "
        "motions' (up to 3, same format as the multi-seat protocol): "
        "statement, trigger evidence, scope boundary, load-bearing gate — "
        "candidates for operator curation only."
    ),
]


#: The seat that receives a per-seat standing brief (EXP REQ 02). The
#: brief rides the ADR-0083 seat-identity channel: visible only to this
#: member's activations, never in the shared framing post.
#: The protocol role that receives the EXP REQ 02 auditor brief. Matched on
#: the seat tuple's enum_role (e.g. "auditor"), NOT on the resolved seat
#: label: the charter-derived label varies by motion ("experimental-
#: reviewer", "linguistics-auditor", ...) and a label match silently
#: injects the brief into nobody (smoke 01a2a490, 2026-12-23).
AUDITOR_ROLE = "auditor"
#: RoomMemberIn.seat_brief cap (schemas.py) — a brief above this is a
#: freeze violation, not a truncation candidate.
MAX_SEAT_BRIEF_CHARS = 8000


def load_auditor_brief(path: str) -> tuple[str, str]:
    """Read a per-seat auditor brief file; return ``(text, sha256_hex)``.

    Fail-closed (EXP REQ 02 freeze discipline): a missing/unreadable
    file, an empty brief, or one over the schema cap aborts BEFORE any
    GPU minute is spent — the manipulation must never silently degrade
    to a shared-framing run.
    """
    try:
        with open(path) as f:
            text = f.read().strip()
    except OSError as exc:
        raise SystemExit(f"AGORA_DEBATE_AUDITOR_BRIEF_FILE={path!r} unreadable: {exc}") from exc
    if not text:
        raise SystemExit(f"AGORA_DEBATE_AUDITOR_BRIEF_FILE={path!r} is empty")
    if len(text) > MAX_SEAT_BRIEF_CHARS:
        raise SystemExit(f"auditor brief {path!r} is {len(text)} chars (> {MAX_SEAT_BRIEF_CHARS} cap)")
    return text, hashlib.sha256(text.encode()).hexdigest()


def resolve_arm() -> str:
    arm = os.environ.get("AGORA_DEBATE_ARM", "default").strip().lower()
    if arm not in (
        "default",
        "independent_briefs",
        "single_agent",
        "cost_baseline",
        "sealed_platform",
        "deep",
    ):
        # Fail closed: a typo must not silently run the wrong arm of an
        # experiment whose decision rule depends on arm identity.
        raise SystemExit(
            f"AGORA_DEBATE_ARM={arm!r} not one of default|independent_briefs|"
            f"single_agent|cost_baseline|sealed_platform|deep (sealed_platform is "
            f"platform work, not ops-runnable)"
        )
    return arm


def seats_for(arm: str) -> list[tuple[str, str]]:
    if arm == "single_agent":
        return SINGLE_AGENT_SEATS
    if arm == "cost_baseline":
        return COST_BASELINE_SEATS
    if arm == "deep":
        return DEEP_SEATS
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
    '"{seat}: standing by — no position taken." Do NOT take a position, '
    "do NOT search, do NOT call any tool, do NOT comment on or engage the "
    "synthesizer's post. Post that one line and stop."
)
