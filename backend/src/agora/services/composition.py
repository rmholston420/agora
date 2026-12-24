"""Room/run composition validation (spec §14.2, ADR-0003; T2.2).

"Unsupported compositions fail room/run validation rather than silently
omitting review" (§14.2). The validator returns a stable, machine-readable
list of issues (wire: `details.issues`) — an empty list means the composition
is valid.

Role vocabulary (ADR-0003): `auditor` and `critic` are distinct roles.

| Mode        | Valid compositions (member counts)                        |
|-------------|-----------------------------------------------------------|
| research    | 3: inv, aud, syn · 4: 2 inv, aud, syn · 5: 3 inv, aud, syn |
|             | 6: 4 inv, aud, syn  (investigators 1-4, exactly 1 auditor,  |
|             | exactly 1 synthesizer, no critic, no chair)                |
| debate      | 5: 2 inv, critic, aud, syn · 6: + chair (moderator)        |
| open_forum  | 3-6 members, ANY role mix, no mandatory roles (ADR-0039)  |
| independent | NOT a valid room mode (§14 has no such composition)        |
"""

from __future__ import annotations

from dataclasses import dataclass

from agora.db.models import ProtocolRole, RoomMode


@dataclass(frozen=True)
class MemberSpec:
    agent_id: str
    role: ProtocolRole
    stance: str | None = None
    #: ADR-0081: carried like `stance` for persistence; composition validation
    #: is role/stance-based and does not inspect mute.
    muted: bool = False
    #: ADR-0083 (B′-platform): carried like `stance` for persistence;
    #: composition validation is role/stance-based and does not inspect the
    #: seat label (the seat is a per-member debate identity, not a role).
    seat: str | None = None
    #: ADR-0083 extension (EXP REQ 02): per-seat standing brief, carried
    #: like `seat` for persistence; rendered only for the bound member.
    seat_brief: str | None = None


def _counts(members: list[MemberSpec]) -> dict[ProtocolRole, int]:
    out: dict[ProtocolRole, int] = {}
    for m in members:
        out[m.role] = out.get(m.role, 0) + 1
    return out


def validate_composition(
    mode: RoomMode, members: list[MemberSpec], *, single_seat: bool = False
) -> list[str]:
    """Return stable issue strings; empty list = valid composition (§14.2).

    ``single_seat`` (EXP REQ 08/02 ``single_agent`` arm) permits a
    1-member ``open_forum`` room — the only mode with no mandatory
    roles. It never relaxes research/debate floors.
    """
    if mode is RoomMode.independent:
        return ["mode 'independent' is not a valid room composition (§14.2)"]

    if not members:
        return ["room has no members"]

    counts = _counts(members)
    issues: list[str] = []
    total = len(members)

    if mode is RoomMode.research:
        if not 3 <= total <= 6:
            issues.append(f"research requires 3-6 members (got {total})")
        if counts.get(ProtocolRole.investigator, 0) < 1:
            issues.append("research requires at least one investigator")
        if counts.get(ProtocolRole.investigator, 0) > 4:
            issues.append("research supports at most 4 investigators (6 members)")
        if counts.get(ProtocolRole.auditor, 0) != 1:
            issues.append("research requires exactly one auditor (review role)")
        if counts.get(ProtocolRole.synthesizer, 0) != 1:
            issues.append("research requires exactly one synthesizer")
        if counts.get(ProtocolRole.critic, 0) > 0:
            issues.append("research has no critic role (critic is debate-only)")
        if counts.get(ProtocolRole.chair, 0) > 0:
            issues.append("research has no moderator role (framing is the operator's)")
    elif mode is RoomMode.open_forum:
        # P9.4 / ADR-0039: an open forum is open participation — 3-6 members,
        # ANY role mix, no mandatory roles (no framing obligation, no
        # required auditor/synthesizer). Single-seat rooms (EXP REQ 02
        # single_agent arm) are permitted only on explicit request.
        if single_seat and total == 1:
            pass
        elif not 3 <= total <= 6:
            issues.append(f"open_forum requires 3-6 members (got {total})")
    else:  # debate
        if not 5 <= total <= 6:
            issues.append(f"debate requires 5-6 members (got {total})")
        if counts.get(ProtocolRole.investigator, 0) != 2:
            issues.append("debate requires exactly two investigators")
        if counts.get(ProtocolRole.critic, 0) != 1:
            issues.append("debate requires exactly one critic")
        if counts.get(ProtocolRole.auditor, 0) != 1:
            issues.append("debate requires exactly one auditor")
        if counts.get(ProtocolRole.synthesizer, 0) != 1:
            issues.append("debate requires exactly one synthesizer")
        if counts.get(ProtocolRole.chair, 0) > 1:
            issues.append("debate supports at most one moderator")

    # Duplicate agents in a single room membership.
    seen: set[str] = set()
    for m in members:
        if m.agent_id in seen:
            issues.append(f"agent {m.agent_id} is listed twice")
        seen.add(m.agent_id)

    # Stances are assigned only when explicitly supplied (and are debate-
    # oriented); research investigators carry no stance by default.
    for m in members:
        if m.stance is not None and m.role is not ProtocolRole.investigator:
            issues.append(f"stance may only be assigned to investigators (got {m.role.value})")

    return issues


def framing_actor(mode: RoomMode, members: list[MemberSpec]) -> str:
    """§14.2 Framing column: research -> 'operator'; debate -> 'moderator'
    when a chair is present, else 'operator'."""
    if mode is RoomMode.research:
        return "operator"
    if any(m.role is ProtocolRole.chair for m in members):
        return "moderator"
    return "operator"
