"""Pure role/phase action policy (spec §8.4, §14.3/§14.4, §12 — T3.1).

A pure function of ``(role, phase, action)``: no database, no clock, no
actor identity. The controller (T3.4) supplies the frozen run role and the
current run phase and applies the decision at commit time; the remaining
§8.4 checks (epoch/phase-generation freshness, ownership, reference
visibility, expected versions, resource availability) are state-dependent
and stay in the controller.

Denials are machine-readable stable codes with fixed messages that MUST NOT
leak hidden record contents (§8.4) — the policy never reads records, so a
denied ID cannot round-trip into an error message.

Spec notes honored here:
- §14.4 "Moderator" is the ``chair`` protocol role (6-agent debate adds the
  moderator; 5-agent debate frames via the operator).
- §14.4 "Claim owner" (resolution request) is role-gated to investigators
  (the only claim owners); the ownership itself is verified at commit time.
- §14.4 "Assigned investigators/reviewers" (research tools in CROSS_EXAM /
  FOLLOWUP) is role-gated here; assignment binding is a commit-time check.
- §14.5: publication is system-controlled — PUBLISH has no agent actions.
- "Operator commands are separately authenticated" — the operator role
  never acts through the model action schema.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import Any

from agora.core.actions import Action, ActionBatch

ALL_TOOLS = frozenset({"web_search", "fetch_url", "library_search", "read_passages"})
LIBRARY_ONLY = frozenset({"library_search", "read_passages"})


class Phase(enum.StrEnum):
    """§14.1 state machine. Pause/step/thermal hold are execution controls,
    NOT research phases (§14.1) — they are ``Room.status``, never a ``Phase``."""

    FRAMING = "FRAMING"
    INDEPENDENT = "INDEPENDENT"
    PUBLISH = "PUBLISH"
    CROSS_EXAM = "CROSS_EXAM"
    FOLLOWUP = "FOLLOWUP"
    SYNTHESIS = "SYNTHESIS"
    DONE = "DONE"
    AWAITING_OPERATOR = "AWAITING_OPERATOR"
    #: P9.4 / ADR-0039: the open-forum phase — a persistent, cadence-driven
    #: discussion phase with NO structured exit (deliberately absent from
    #: the §14.1 transition table; the operator closes the forum).
    OPEN_FORUM = "OPEN_FORUM"


class Role(enum.StrEnum):
    """Frozen run role (§14.2). Mirrors ``db.models.ProtocolRole``; core must
    not import db, so the controller maps across the boundary."""

    chair = "chair"
    investigator = "investigator"
    critic = "critic"
    auditor = "auditor"
    synthesizer = "synthesizer"
    operator = "operator"


#: Phases where NO agent acts — system-controlled or terminal (§14.3/§14.5).
SYSTEM_PHASES: frozenset[Phase] = frozenset({Phase.PUBLISH, Phase.DONE, Phase.AWAITING_OPERATOR})

#: Phases where an activated role may act (§14.4 "Activated role" row).
#: P9.4 / ADR-0039: OPEN_FORUM is an agent phase (members act on scheduled
#: wakes) but is deliberately NOT in the §14.1 transition table, so the
#: phase-exit driver never advances or closes it.
AGENT_PHASES: frozenset[Phase] = frozenset(
    {Phase.FRAMING, Phase.INDEPENDENT, Phase.CROSS_EXAM, Phase.FOLLOWUP, Phase.SYNTHESIS, Phase.OPEN_FORUM}
)


class Denial(enum.StrEnum):
    """Stable machine-readable denial codes (§8.4)."""

    #: Operator acts via separately-authenticated commands, never the action schema.
    operator_not_agent = "operator_not_agent"
    #: System-only phase (PUBLISH/DONE/AWAITING_OPERATOR): no agent actions.
    system_phase = "system_phase"
    #: The action family is never allowed in this phase (allowed set empty).
    phase_forbidden = "phase_forbidden"
    #: The phase allows the family, but not for this role.
    role_forbidden = "role_forbidden"
    #: tool_request names a tool outside the role/phase authorization set.
    tool_not_authorized = "tool_not_authorized"
    #: P9.7 / ADR-0042: consequential_action is NEVER allowed by the matrix —
    #: default-deny (SEC-7/SEC-8). Execution is possible only via the
    #: operator's exact-call approval, consumed atomically at the §7.1 seam
    #: (the controller intercepts this denial, like tool_not_authorized).
    consequential_not_authorized = "consequential_not_authorized"


@dataclass(frozen=True, slots=True)
class PolicyDecision:
    """Pure outcome for one (role, phase, action) check."""

    allowed: bool
    reason: Denial | None = None

    @property
    def message(self) -> str:
        if self.allowed:
            return "allowed"
        # Fixed strings only — no IDs, no record contents (§8.4).
        assert self.reason is not None
        return _DENIAL_MESSAGES[self.reason]


_DENIAL_MESSAGES: dict[Denial, str] = {
    Denial.operator_not_agent: "operator commands are separately authenticated, not model actions",
    Denial.system_phase: "no agent actions are valid in this phase",
    Denial.phase_forbidden: "this action family is not valid in the current phase",
    Denial.role_forbidden: "the frozen run role is not permitted this action in the current phase",
    Denial.tool_not_authorized: "the requested tool is not authorized for this role and phase",
    Denial.consequential_not_authorized: (
        "consequential actions are not authorized; operator pre-approval is required"
    ),
}


def _deny(reason: Denial) -> PolicyDecision:
    return PolicyDecision(allowed=False, reason=reason)


ALLOWED: PolicyDecision = PolicyDecision(allowed=True)


# --- §14.4 permission matrix (action family -> phase -> roles) ------------------


def _table(mapping: dict[Phase, frozenset[Role]]) -> dict[Phase, frozenset[Role]]:
    return mapping


FRAME_SUBMISSION: dict[Phase, frozenset[Role]] = _table({Phase.FRAMING: frozenset({Role.chair})})

#: Generic posts. INDEPENDENT posts are private until §14.5 publication
#: (visibility is system-controlled, not an action field).
#: P9.4 / ADR-0039: OPEN_FORUM is free discussion — every member role may
#: post (the structured-debate action surface does not apply to a forum).
GENERIC_POSTS: dict[Phase, frozenset[Role]] = _table(
    {
        Phase.FRAMING: frozenset({Role.chair}),
        Phase.INDEPENDENT: frozenset({Role.investigator}),
        Phase.CROSS_EXAM: frozenset({Role.investigator, Role.critic, Role.auditor}),
        Phase.FOLLOWUP: frozenset({Role.investigator, Role.critic, Role.auditor}),
        Phase.OPEN_FORUM: frozenset(
            {Role.investigator, Role.critic, Role.auditor, Role.chair, Role.synthesizer}
        ),
    }
)

CLAIM_PROPOSAL: dict[Phase, frozenset[Role]] = _table(
    {
        Phase.INDEPENDENT: frozenset({Role.investigator}),
        Phase.FOLLOWUP: frozenset({Role.investigator}),
    }
)

#: Own revision/withdrawal (ownership verified at commit time).
OWN_REVISION: dict[Phase, frozenset[Role]] = _table(
    {
        Phase.INDEPENDENT: frozenset({Role.investigator}),
        Phase.CROSS_EXAM: frozenset({Role.investigator}),
        Phase.FOLLOWUP: frozenset({Role.investigator}),
    }
)

CHALLENGE: dict[Phase, frozenset[Role]] = _table(
    {
        Phase.CROSS_EXAM: frozenset({Role.investigator, Role.critic, Role.auditor}),
        Phase.FOLLOWUP: frozenset({Role.critic, Role.auditor}),
    }
)

#: Auditor-only objection disposition (assess) — NOT available to owners.
ASSESS: dict[Phase, frozenset[Role]] = _table(
    {
        Phase.CROSS_EXAM: frozenset({Role.auditor}),
        Phase.FOLLOWUP: frozenset({Role.auditor}),
    }
)

#: Resolution request — claim owner (investigators are the only claim owners);
#: ownership verified at commit time.
RESOLUTION_REQUEST: dict[Phase, frozenset[Role]] = _table(
    {
        Phase.CROSS_EXAM: frozenset({Role.investigator}),
        Phase.FOLLOWUP: frozenset({Role.investigator}),
    }
)

SUBMIT_SYNTHESIS: dict[Phase, frozenset[Role]] = _table({Phase.SYNTHESIS: frozenset({Role.synthesizer})})

_FAMILY_TABLES: dict[str, dict[Phase, frozenset[Role]]] = {
    "submit_frame": FRAME_SUBMISSION,
    "publish_post": GENERIC_POSTS,
    "propose_claim": CLAIM_PROPOSAL,
    "revise_claim": OWN_REVISION,
    "withdraw_claim": OWN_REVISION,
    "challenge_claim": CHALLENGE,
    "assess": ASSESS,
    "request_objection_resolution": RESOLUTION_REQUEST,
    "submit_synthesis": SUBMIT_SYNTHESIS,
}


def authorized_tools(role: Role, phase: Phase) -> frozenset[str]:
    """§12 + §14.4 "Research tools" row. Defaults: investigator/critic/auditor
    -> all four tools; chair and synthesizer -> library/read only. Phase
    restrictions narrow those defaults; system phases authorize nothing."""
    if phase in SYSTEM_PHASES:
        return frozenset()
    if role is Role.operator:
        return frozenset()
    match phase:
        case Phase.FRAMING:
            return LIBRARY_ONLY if role is Role.chair else frozenset()
        case Phase.INDEPENDENT:
            return ALL_TOOLS if role is Role.investigator else frozenset()
        case Phase.CROSS_EXAM | Phase.FOLLOWUP:
            if role in (Role.investigator, Role.critic, Role.auditor):
                return ALL_TOOLS
            return frozenset()
        case Phase.SYNTHESIS:
            return LIBRARY_ONLY if role is Role.synthesizer else frozenset()
        case Phase.OPEN_FORUM:
            # ADR-0039: open participation — every member role may use the
            # research tools (a forum is discussion backed by evidence).
            return ALL_TOOLS
        case _:  # pragma: no cover - exhaustive by construction
            return frozenset()


def check_action(role: Role, phase: Phase, action: Action) -> PolicyDecision:
    """Pure §8.4 role/phase gate for one action (no state)."""
    if role is Role.operator:
        return _deny(Denial.operator_not_agent)
    if phase in SYSTEM_PHASES:
        return _deny(Denial.system_phase)
    if action.type in ("write_note", "yield"):
        # §14.4 "Activated role": any activated role in an agent phase.
        return ALLOWED
    if action.type == "consequential_action":
        # P9.7 / ADR-0042: NOT in the §14.4 matrix — default-DENY (SEC-7/SEC-8).
        # The controller intercepts this specific denial (like tool_not_authorized)
        # and runs the exact-call approval check; no phase/role authorizes it.
        return _deny(Denial.consequential_not_authorized)
    if action.type == "tool_request":
        if action.tool not in authorized_tools(role, phase):
            return _deny(Denial.tool_not_authorized)
        return ALLOWED
    family = _FAMILY_TABLES[action.type]
    allowed_roles = family.get(phase, frozenset())
    if not allowed_roles:
        return _deny(Denial.phase_forbidden)
    if role not in allowed_roles:
        return _deny(Denial.role_forbidden)
    return ALLOWED


def parse_batch(raw: object) -> tuple[ActionBatch | None, str | None]:
    """§8.3 structural parse: the ENTIRE batch must parse before any action
    executes. Returns ``(batch, None)`` or ``(None, "structural_rejection")``
    — on structural failure no per-action decision is produced (T-ACT-1: an
    invalid batch has no research effects).

    ADR-0052: a STRING input is JSON-decoded here (production passes the raw
    model string, not a pre-parsed dict). If the decode fails, a best-effort
    salvage (tail closer-run repair + unescaped-quote repair) is attempted
    ONCE; a salvaged batch is accepted only if it is fully schema-valid
    (salvage_action_batch applies the FULL ActionBatch model as the arbiter)
    — the repair never fabricates content. A dict input validates directly.
    """
    import json

    from pydantic import ValidationError

    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except (TypeError, ValueError):
            from agora.core.actions import salvage_action_batch

            salvaged = salvage_action_batch(raw)
            if salvaged is not None:
                return salvaged, None
            return None, "structural_rejection"
    try:
        return ActionBatch.model_validate(raw), None
    except (ValidationError, TypeError):
        return None, "structural_rejection"


def format_batch_error(batch_json: str, *, forum: bool = False, sdx: bool = False) -> str | None:
    """A compact, model-readable diagnosis of why ``batch_json`` failed
    structural validation (T8.2 live-run defect fix).

    The live 27B run closed partial when ``submit_synthesis`` emitted
    malformed JSON: the bounded repair loop re-sent the IDENTICAL request,
    so the model repeated the same error until the budget exhausted. This
    formatter turns the exact failure into the repair message: a JSON parse
    error gets the decoder's offset + context; a Pydantic rejection gets the
    per-field error lines. Returns ``None`` when the batch IS valid (nothing
    to feed back) — the caller must only use it on an invalid result.

    ADR-0066: ``forum=True`` validates against the FORUM wire schema
    (``ForumActionBatch``) — the §21.5 lockstep rule: the repair message
    must diagnose the schema the model was actually taught.

    ADR-SDX-018: ``sdx=True`` (with ``forum=True``) diagnoses against the
    SAME model the SDX dispatch validates with (``SdxForumActionBatch``,
    wire v4: stance family). Without it, the SDX repair prompt re-parses the
    batch against the 13-family v2 model and reports a VALID ``declare_stance``
    action as "does not match any of the expected tags" — telling the model to
    remove an action it was taught to emit. The structural error lines are the
    same Pydantic ``loc``/``msg`` pairs either way; the schema selection just
    has to match the validator (spec §21.5: probe/production/repair lockstep).
    """
    import json

    from pydantic import ValidationError

    if forum:
        from agora.core.forum_actions import ForumActionBatch, SdxForumActionBatch

        batch_model: type[ActionBatch | ForumActionBatch | SdxForumActionBatch] = (
            SdxForumActionBatch if sdx else ForumActionBatch
        )
    else:
        batch_model = ActionBatch
    try:
        raw = json.loads(batch_json)
    except (TypeError, ValueError) as exc:
        # JSONDecodeError carries the offset + a 30-char context window —
        # but the 27B's corruption sits MID-document (r7 forum rounds:
        # parse offsets 4.8k-7k chars into a 5-15k response), so the FIRST
        # 600 chars never contain the broken character. Anchor the context
        # window on the decoder's own position instead.
        pos = getattr(exc, "pos", None)
        if pos is not None:
            start = max(0, pos - 80)
            end = min(len(batch_json), pos + 80)
            context = (
                ("…" if start > 0 else "") + batch_json[start:end] + ("…" if end < len(batch_json) else "")
            )
            context_desc = f"Context around char {pos} (the broken spot): {context!r}."
        else:
            head = batch_json[:600] if len(batch_json) > 600 else batch_json
            context_desc = f"Start of the broken output (first {len(head)} chars): {head!r}."
        return (
            "Your previous response was NOT valid JSON and could not be parsed. "
            f"Parse error: {exc}. {context_desc} "
            "Almost always an UNESCAPED double quote inside a string value — "
            'escape every double quote inside strings (use \\") and never emit '
            "raw control characters. Re-emit ONE valid JSON object only — no "
            "markdown fences, no prose — matching the required action-batch schema."
        )
    try:
        batch_model.model_validate(raw)
        return None
    except ValidationError as exc:
        errs = exc.errors()[:8]
        lines = []
        for e in errs:
            loc = ".".join(str(x) for x in e["loc"])
            msg = e["msg"]
            # ADR-SDX-021: the 27B's dominant forum failure is a string
            # PAST a max_length cap (r7: 34/46 schema rejections are
            # string_too_long, mostly @rationale). "String should have at
            # most 600 characters" never tells the model how long IT was —
            # append the actual length so the repair can trim by a known
            # amount instead of guessing.
            if e["type"] in ("string_too_long", "string_too_short") and isinstance(e.get("input"), str):
                bound = e.get("ctx", {}).get("max_length") or e.get("ctx", {}).get("min_length")
                msg = f"{msg} (your value was {len(e['input'])} chars; cap is {bound})"
            lines.append(f"{loc}: {msg}")
        detail = "; ".join(lines) if lines else "invalid action batch"
        return (
            "Your previous response parsed as JSON but failed the action-batch schema: "
            f"{detail}. Fix those exact fields (keep the content, shorten "
            "over-long strings under their cap) and re-emit the whole batch as "
            "one valid JSON object."
        )


@dataclass(frozen=True, slots=True)
class BatchVerdict:
    """T-ACT-1 contract: structural failure -> rejected, NO per-action
    decisions (no effects). Structural success -> one decision per action,
    evaluated sequentially; a later semantic rejection does not roll back
    earlier accepted actions (they are independent decisions).

    ADR-0066: ``decisions`` is typed loosely (``Any``) because the forum
    family evaluates to :class:`agora.services.forum_controller.ForumDecision`
    (a ``DenialCode``-keyed twin of :class:`PolicyDecision`). Both decision
    types expose the same surface the audit machinery consumes (``.allowed``,
    ``.reason.value``, ``.message``); the research path is byte-identical.
    """

    structural: bool
    decisions: tuple[Any, ...]
    reason: str | None = None

    @property
    def accepted_count(self) -> int:
        return sum(1 for d in self.decisions if d.allowed)


def decide_batch(role: Role, phase: Phase, raw: object) -> BatchVerdict:
    """T-ACT-1: parse-then-evaluate, all-or-nothing at the structural layer."""
    batch, err = parse_batch(raw)
    if batch is None:
        return BatchVerdict(structural=False, decisions=(), reason=err)
    return BatchVerdict(
        structural=True,
        decisions=tuple(check_action(role, phase, a) for a in batch.actions),
    )
