"""SOC-10 (10d) standing gate: event-catalog completeness.

Implements the §10d acceptance (SOC-10 packet §10d / L186-187): "event-catalog
completeness" is a STANDING gate, not a one-time audit. Two directions of the
§7.5 catalog guarantee:

1. **Every catalog key instantiates.** Each key in ``EVENT_PAYLOAD_MODELS``
   instantiates its typed payload model from a fixture dict — the model is real
   and internally consistent, not a placeholder.

2. **Every emitted type is cataloged.** Every ``event_type=`` LITERAL emitted
   anywhere under ``src/agora`` is a catalog key, with one frozen allowlist of
   emissions that live OUTSIDE the room-event catalog *by design* (config-plane
   lifecycle markers, internal phase/closure protocol events, membership).
   This is the guardrail: it FAILS the moment a new room-event emission type is
   added without a matching ``EVENT_PAYLOAD_MODELS`` entry.

The literal scan is AST-based (not regex): it captures both the ``event_type=
"..."`` keyword form and the ``{"event_type": "..."}`` dict form, and only
LITERAL string values (dynamic ``event_type=et`` bindings are a separate,
hand-audited surface — the room-event emitters derive them from the same
catalog). Non-literal and empty placeholder (``config_scope=True``) values are
recorded but not asserted against the catalog.
"""

from __future__ import annotations

import ast
import datetime
import enum
import pathlib
import re
import typing
from typing import Any

import pytest

import agora.core.events as ev
from agora.core.events import EVENT_PAYLOAD_MODELS

SRC_ROOT = pathlib.Path(__file__).resolve().parents[2] / "src" / "agora"

# Emits a room-id-less / config-plane or internal-protocol event type that is
# deliberately NOT a §7.5 room-event catalog entry. Kept as an EXACT set: if a
# source refactors one of these away, or a new one appears, this test fails and
# forces a conscious review (either add the type to EVENT_PAYLOAD_MODELS, or —
# if it is genuinely outside the room-event catalog — document it here).
NON_ROOM_EVENT_ALLOWLIST: frozenset[str] = frozenset(
    {
        # Config-plane lifecycle (no room; emitted from the /api config routes).
        "config.agent_created",
        "config.agent_updated",
        "config.model_profile_created",
        "config.model_profile_updated",
        "config.capability_test_accepted",
        # ADR-0079: a sampling-control verification record written for a model
        # profile version — config-plane (room_id="" + config_scope), the
        # evidence-write surface that opens the ADR-0078 fail-closed gate.
        "config.model_control_verified",
        # SDX S1 (AGORA-EXT-SDX-1.0 §4.1): operator-declared lineage
        # fingerprint for a model profile version — config-plane (room_id=""
        # + config_scope), not a room-stream event.
        "config.model_profile_lineage_set",
        # Config-plane approval audit (ADR-0071 G5: a §15.6 audited permission
        # weakening — a GlobalAuditEvent, not a room event).
        "config.agent_permission_weakening_approved",
        # Internal run-protocol markers (state transitions; not room-stream events).
        "phase.seeded",
        "phase.transitioned",
        "run.closure",
        # Room membership bookkeeping (member add/remove on the room row).
        "room.member_added",
        "room.member_removed",
    }
)


# --- (1) every catalog key instantiates from a fixture dict --------------------


def test_catalog_is_nonempty_and_unique() -> None:
    assert len(EVENT_PAYLOAD_MODELS) >= 90, "catalog unexpectedly shrank"
    # Each model is a distinct, non-bare _Payload subclass.
    for et, model in EVENT_PAYLOAD_MODELS.items():
        assert isinstance(model, type), et
        assert issubclass(model, ev.BaseModel), et


@pytest.mark.parametrize("event_type", sorted(EVENT_PAYLOAD_MODELS))
def test_every_catalog_key_instantiates_from_fixture(event_type: str) -> None:
    model = EVENT_PAYLOAD_MODELS[event_type]
    fixture = _fixture(model)
    # Round-trips through the model's own validation (extra=forbid, frozen).
    instance = model.model_validate(fixture)
    assert isinstance(instance, model)
    # And re-validates the model's own dump (self-consistency).
    assert model.model_validate(instance.model_dump()) is not None


# --- (2) every emitted literal is a catalog key ---------------------------------


def _emit_literals() -> dict[str, list[str]]:
    """Map each literal ``event_type`` string to its [file:line] emission sites."""
    found: dict[str, list[str]] = {}

    def _record(value: str, where: str) -> None:
        # The empty string is the "no room event" sentinel (``event_type=""``
        # + ``config_scope=True`` on a config-plane effect) — not an emission.
        if isinstance(value, str) and value:
            found.setdefault(value, []).append(where)

    for path in sorted(SRC_ROOT.rglob("*.py")):
        rel = path.relative_to(SRC_ROOT)
        tree = ast.parse(path.read_text(), str(rel))
        for node in ast.walk(tree):
            # event_type="..." as a keyword argument.
            if (
                isinstance(node, ast.keyword)
                and node.arg == "event_type"
                and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, str)
            ):
                _record(node.value.value, f"{rel}:{node.lineno}")
            # {"event_type": "..."} inside a dict literal.
            if isinstance(node, ast.Dict):
                for key, val in zip(node.keys, node.values, strict=True):
                    if (
                        isinstance(key, ast.Constant)
                        and key.value == "event_type"
                        and isinstance(val, ast.Constant)
                        and isinstance(val.value, str)
                    ):
                        _record(val.value, f"{rel}:{node.lineno}[dict]")
    return found


def test_every_emitted_literal_is_cataloged_or_allowlisted() -> None:
    emitted = _emit_literals()
    catalog = set(EVENT_PAYLOAD_MODELS)
    emitted_literals = set(emitted)

    # The guardrail: no emitted literal may be a room-event type missing from
    # the catalog. Anything outside the catalog must be in the frozen allowlist.
    uncataloged = emitted_literals - catalog
    unknown = uncataloged - NON_ROOM_EVENT_ALLOWLIST
    assert not unknown, (
        "emitted event types missing from EVENT_PAYLOAD_MODELS and not in the "
        "non-room allowlist — add a catalog entry (with a payload model) or, if "
        "genuinely outside the §7.5 room-event catalog, document it in "
        f"NON_ROOM_EVENT_ALLOWLIST: {sorted(unknown)}"
    )

    # Allowlist hygiene: every allowlist entry must actually still be emitted
    # (a stale entry would silently mask a real regression) — and none may
    # collide with the catalog.
    assert not (NON_ROOM_EVENT_ALLOWLIST & catalog), (
        f"allowlist entries that are ALSO cataloged (redundant): {sorted(NON_ROOM_EVENT_ALLOWLIST & catalog)}"
    )
    stale = NON_ROOM_EVENT_ALLOWLIST - emitted_literals
    assert not stale, f"allowlist entries no longer emitted in src/ (prune them): {sorted(stale)}"

    # The partition is exact: every non-catalog literal is allowlisted and vice
    # versa, so a new uncataloged emission fails this gate immediately.
    assert uncataloged == NON_ROOM_EVENT_ALLOWLIST, (
        f"non-catalog emissions drifted from the allowlist: "
        f"emitted={sorted(uncataloged)} allowlist={sorted(NON_ROOM_EVENT_ALLOWLIST)}"
    )


def test_catalog_covers_the_room_event_families() -> None:
    """Sanity: the room-stream families the SOC slices emit are all cataloged
    (guards against the allowlist being used to hide a room-event type)."""
    catalog = set(EVENT_PAYLOAD_MODELS)
    for et in (
        "forum.session_started",
        "forum.session_closed",
        "proposal.created",
        "ballot.opened",
        "research.launched",
        "research.publication_approved",
        "research.result_published",
        "budget.scope_reserved",
        "budget.scope_settled",
        "budget.scope_exhausted",
    ):
        assert et in catalog, et


# --- fixture synthesizer (ported from tests/unit/test_contracts.py) -------------


def _fixture(model: type) -> dict[str, Any]:
    """Build a valid payload dict for any catalog model by filling required
    fields with plausible values of the right type (inspecting pydantic
    metadata, since ``field.annotation`` strips Annotated constraints)."""
    data: dict[str, Any] = {}
    for name, field in model.model_fields.items():
        if field.is_required():
            data[name] = _fill(field)
    return model.model_validate(data).model_dump()


def _fill(field) -> Any:
    ann = field.annotation
    origin = typing.get_origin(ann)
    args = typing.get_args(ann)
    meta = getattr(field, "metadata", None) or ()
    patterns = [str(m.pattern) for m in meta if hasattr(m, "pattern") and m.pattern]
    if any("7[0-9a-f]" in pat for pat in patterns):
        return _uuid7()
    for pat in patterns:
        if pat.startswith("^(") and pat.endswith(")$"):
            return pat[2:-2].split("|")[0]
        if (
            pat.startswith("^")
            and pat.endswith("$")
            and "0-9a-f" not in pat
            and re.fullmatch(r"^[A-Za-z0-9_-]+\$", pat)
        ):
            return pat[1:-1]
    if ann is bool:
        return True
    if ann is int:
        ge = [m.ge for m in meta if hasattr(m, "ge") and m.ge is not None]
        return max(ge) if ge else 1
    if ann is float:
        ge = [m.ge for m in meta if hasattr(m, "ge") and m.ge is not None]
        le = [m.le for m in meta if hasattr(m, "le") and m.le is not None]
        lo = max(ge) if ge else 0.0
        hi = min(le) if le else None
        if hi is not None and lo > hi:
            return hi
        return lo
    if ann is datetime.datetime:
        return datetime.datetime(2026, 1, 2, 3, 4, 5, tzinfo=datetime.UTC)
    if ann is str:
        lens = [m.min_length for m in meta if getattr(m, "min_length", None)]
        return "x" * max(12, max(lens) if lens else 0)
    if origin is typing.Annotated or (origin is None and isinstance(ann, tuple)):
        return _fill_scalar(args[0] if args else str)
    if origin is dict:
        return {"k": 1.0}
    if origin is list:
        item = args[0] if args else str
        return [_fill_scalar(item)]
    if isinstance(ann, type) and issubclass(ann, ev.BaseModel):
        return _fixture(ann)
    if isinstance(ann, type) and issubclass(ann, enum.Enum):
        return next(iter(ann)).value
    return "x" * 12


def _fill_scalar(ann: Any) -> Any:
    if isinstance(ann, type) and issubclass(ann, enum.Enum):
        return next(iter(ann)).value
    return "x" * 12


def _uuid7() -> str:
    # A canonical uuid7-shaped string satisfying the catalog pattern.
    return "018f3c0a-1234-7def-8abc-000000000000"
