"""§23.1 baselines — the three comparison arms.

> Compare **single investigator plus synthesis**, **independent panel without
> discussion**, and the **full Agora protocol** under *identical resource
> ceilings* and *evidence policies*.

Composition is constrained (§14.2): research requires 3–6 members with EXACTLY
one auditor and one synthesizer and 1–4 investigators, so a literal "one
investigator plus synthesizer" room is invalid. Each arm is therefore expressed
as a *membership shape* (how many investigators) plus *discussion phase-caps*
(``cross_exam`` / ``followup`` rounds), and every arm for a topic inherits the
topic's single budget so the ceilings are identical by construction:

- ``solo``               — one investigator, no discussion rounds.
- ``panel_no_discussion``— a panel (two investigators), no discussion rounds.
- ``full``               — the full protocol: panel + cross-exam + follow-up.

Debate is inherently a fixed 5-member panel with discussion baked in, so a
debate topic has a single arm (``full``); "debate without discussion" is a
contradiction and is not offered.
"""

from __future__ import annotations

from dataclasses import dataclass

#: Harness-default discussion caps when an arm leaves them unset (== the
#: production default, so ``full`` runs the full protocol).
FULL_DISCUSSION_CAPS: dict[str, int] = {"cross_exam": 2, "followup": 2}

NO_DISCUSSION_CAPS: dict[str, int] = {"cross_exam": 0, "followup": 0}

# Research membership shapes (auditor + synthesizer are structural, exactly one
# each — §14.2). Only the investigator count varies between arms.
_SOLO_RESEARCH: tuple[str, ...] = ("investigator", "auditor", "synthesizer")
_PANEL_RESEARCH: tuple[str, ...] = (
    "investigator",
    "investigator",
    "auditor",
    "synthesizer",
)
_FULL_DEBATE: tuple[str, ...] = (
    "investigator",
    "investigator",
    "critic",
    "auditor",
    "synthesizer",
)


@dataclass(frozen=True)
class Arm:
    """One §23.1 comparison arm (membership shape + discussion caps)."""

    key: str
    label: str
    members: tuple[str, ...]
    phase_caps: dict[str, int] | None

    @property
    def investigator_count(self) -> int:
        return self.members.count("investigator")


def _arm(key: str, label: str, members: tuple[str, ...], caps: dict[str, int] | None) -> Arm:
    return Arm(key=key, label=label, members=members, phase_caps=dict(caps) if caps else None)


def arms_for(mode: str) -> tuple[Arm, ...]:
    """Return the comparison arms for a room mode.

    Research yields three arms (§23.1); debate yields a single full-protocol
    arm (the debate protocol is the full protocol with discussion).
    """
    if mode == "research":
        return (
            _arm("solo", "Single investigator + synthesis", _SOLO_RESEARCH, NO_DISCUSSION_CAPS),
            _arm(
                "panel_no_discussion", "Independent panel, no discussion", _PANEL_RESEARCH, NO_DISCUSSION_CAPS
            ),
            _arm("full", "Full Agora protocol", _PANEL_RESEARCH, FULL_DISCUSSION_CAPS),
        )
    if mode == "debate":
        return (_arm("full", "Full Agora debate protocol", _FULL_DEBATE, FULL_DISCUSSION_CAPS),)
    raise ValueError(f"arms_for: unsupported mode {mode!r}")


def arm_by_key(arms: tuple[Arm, ...], key: str) -> Arm:
    for a in arms:
        if a.key == key:
            return a
    raise KeyError(f"unknown arm {key!r} (have: {', '.join(a.key for a in arms)})")
