"""Context builder — exact rendered requests (spec §10.1–§10.4, T3.3).

Pure, deterministic construction of the model-visible message list plus
its manifest. No database access: the caller (controller, T3.4) hands in
ONLY visibility-filtered inputs (T1.5 visibility runs BEFORE this builder
— §10.3). The builder cannot see peer work; it only ever sees what the
caller is allowed to show.

Guarantees enforced here:

* **§10.1 ordered context** — nine sections in fixed order; untrusted
  content is wrapped in escaped delimiters (a source text containing the
  closing delimiter cannot terminate its wrapper).
* **§10.2 exact persistence** — `content_hash` = sha256 of the exact
  serialized model-visible messages; the manifest hash covers the
  manifest (without the model-visible hash, to avoid a cycle). Secrets
  are never inputs to this module.
* **§10.3 isolation/selection** — deterministic allocation (notes 10%,
  claims/objections 25%, posts 30%, evidence 30%, tool results 5%) with
  deterministic reallocation of unused budget; critical tool results are
  reserved, never dropped silently; exclusion metadata is operator-only
  (manifest) and never enters the model-visible messages.
* **§10.4 token safety** — ``input + max_output + margin <= capacity``;
  fixed content that cannot fit is REJECTED (not silently truncated);
  estimates are marked estimated and never advertised as exact.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import TypeVar

from agora.core.errors import DomainError, ErrorCode

T_Item = TypeVar("T_Item")

RENDERER_VERSION = "r1"

#: §10.3 suggested remaining-input allocation (applied after fixed
#: sections). Keys are section names; sum is 1.0.
SECTION_RATIOS: Mapping[str, float] = {
    "notes": 0.10,
    "claims": 0.25,
    "posts": 0.30,
    "evidence": 0.30,
    "tools": 0.05,
}

#: Deterministic reallocation order for unused budget (excluding tools:
#: the tool reservation is preserved, §10.3).
_REALLOC_ORDER = ("notes", "claims", "posts", "evidence")

#: Escaped-delimiter scheme. A raw CLOSER can never appear in content:
#: every backslash is doubled and every closer character is prefixed with
#: a backslash, so `content.replace` of the closer string is a no-op on
#: escaped text. The controller remains authoritative (§10.1) — the
#: wrapper is presentation, not enforcement.
_CLOSER = "⟩"
_OPEN = "⟨"


def escape_data(text: str) -> str:
    """Escape untrusted text so it cannot terminate its data wrapper."""
    return text.replace("\\", "\\\\").replace(_CLOSER, "\\") + _CLOSER


def wrap_data(label: str, ident: str, text: str) -> str:
    """One wrapped untrusted datum (escaped structured field, §10.1)."""
    return f"{_OPEN}{label}:{ident}>{escape_data(text)}"


def estimate_tokens(text: str) -> int:
    """Conservative character-based estimate: 4 chars/token ceiling."""
    return math.ceil(len(text) / 4)


@dataclass(frozen=True)
class NoteItem:
    id: str
    content: str


@dataclass(frozen=True)
class ClaimItem:
    id: str
    version: str
    title: str
    text: str
    status: str = "open"


@dataclass(frozen=True)
class ObjectionItem:
    id: str
    target_claim_id: str
    text: str


@dataclass(frozen=True)
class PostItem:
    id: str
    kind: str  # message | frame | evidence | citation | nudge
    author_role: str
    text: str


@dataclass(frozen=True)
class PassageItem:
    source_version_id: str
    text: str
    #: Focus window (char offsets) preserved under truncation (§10.4:
    #: passage truncation preserves the referenced portion when possible).
    focus_offset: int | None = None
    focus_length: int | None = None
    #: The passage ROW id (§13.1 / §16.2). Rendered in the evidence section
    #: so a model can cite a passage already in context: `CitationRef` and
    #: `EvidenceRef` require the passage id, and without it in the rendered
    #: request no model (fake or live) could cite what it was granted.
    #: Optional for existing call sites; the loader always supplies it.
    id: str | None = None


@dataclass(frozen=True)
class ToolResultItem:
    tool_name: str
    result_text: str


@dataclass(frozen=True)
class ContextInputs:
    """Visibility-filtered inputs for ONE activation/decision/repair.

    The caller guarantees isolation (T1.5): `claims`, `posts`,
    `passages`, `notes` contain ONLY what this principal may see.
    `operator_free_text` (run frame) is wrapped as data even though the
    frame itself is trusted structure (§10.1 row 2).
    """

    platform_instructions: str
    role_instructions: str
    action_schema: str
    run_frame: Mapping[str, object]
    permitted_actions: Sequence[str] = ()
    resource_summary: Mapping[str, object] = field(default_factory=dict)
    operator_free_text: str | None = None
    assignment: str | None = None
    wake_reasons: Sequence[str] = ()
    notes: Sequence[NoteItem] = ()
    claims: Sequence[ClaimItem] = ()
    objections: Sequence[ObjectionItem] = ()
    posts: Sequence[PostItem] = ()
    passages: Sequence[PassageItem] = ()
    tool_results: Sequence[ToolResultItem] = ()
    repair_feedback: str | None = None
    #: Operator-only exclusion metadata (never model-visible, §10.3).
    excluded: Sequence[Mapping[str, object]] = ()


@dataclass(frozen=True)
class ContextBundleOut:
    """Exact rendered request + manifest (persisted before dispatch,
    INV-12 / §10.2). `messages` is the model-visible request exactly as
    dispatched; `manifest` is the full record (model-visible portion +
    operator-only portion)."""

    messages: list[dict[str, str]]
    manifest: dict[str, object]
    content_hash: str
    manifest_hash: str
    token_count: int
    token_estimated: bool
    renderer_version: str = RENDERER_VERSION

    @property
    def model_visible_text(self) -> str:
        return "\n".join(m["content"] for m in self.messages)


def serialize_messages(messages: Sequence[Mapping[str, str]]) -> str:
    """Canonical serialization of the model-visible request."""
    return json.dumps(list(messages), sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def content_hash_of(messages: Sequence[Mapping[str, str]]) -> str:
    return hashlib.sha256(serialize_messages(messages).encode("utf-8")).hexdigest()


def manifest_hash_of(manifest: Mapping[str, object]) -> str:
    """Hash of the manifest with the model-visible hash field removed
    (avoids a self-referential cycle)."""
    m = {k: v for k, v in manifest.items() if k != "content_hash"}
    blob = json.dumps(m, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _truncate_to_chars(text: str, max_chars: int) -> tuple[str, bool]:
    if len(text) <= max_chars:
        return text, False
    return text[:max_chars], True


def _truncate_passage(p: PassageItem, max_chars: int) -> tuple[str, bool]:
    """Truncate preserving the referenced (focus) portion when possible
    (§10.4). Citation verification still uses the full stored passage."""
    if len(p.text) <= max_chars:
        return p.text, False
    if p.focus_offset is not None and p.focus_length:
        lo = max(0, p.focus_offset - max_chars // 2)
        hi = min(len(p.text), lo + max_chars)
        lo = max(0, hi - max_chars)
        return p.text[lo:hi], True
    return _truncate_to_chars(p.text, max_chars)


def _fixed_sections(i: ContextInputs) -> tuple[str, list[dict[str, object]]]:
    """§10.1 rows 1–2: trusted configuration + trusted structure.
    Operator free text is wrapped as DATA inside the trusted frame."""
    frame = {
        "objective": i.run_frame.get("objective"),
        "phase": i.run_frame.get("phase"),
        "mode": i.run_frame.get("mode"),
        # Authorized *tool* names only (authorized_tools(role, phase)) —
        # NOT an action whitelist: action types (post, submit_synthesis, …)
        # are listed in the action-schema section. The old key
        # "permitted_actions" made models treat this list as the allowed
        # actions and never emit submit_synthesis (§23 v7 synthesis-yield
        # diagnosis).
        "authorized_tools": list(i.permitted_actions),
        "resources": dict(i.resource_summary),
    }
    # Forum-session trusted structure (SRC-1.0 ADR-0066 D3): the actionable
    # forum surface (thread/proposal/ballot IDs + state) and the agent's
    # frozen duty lines are trusted server structure, not peer content.
    for key in ("forum", "role_duties"):
        if i.run_frame.get(key):
            frame[key] = i.run_frame[key]
    # SDX T3.3/T3.4 (spec §12.2): trusted standing sections — the agent's own
    # priors (own counts + room aggregates only) and the intervention-shaping
    # record (dashboard priority order + selection reasons). Plain trusted
    # text/metadata: never wrapped as untrusted peer data.
    for key in ("sdx_priors", "sdx_frame"):
        if i.run_frame.get(key):
            frame[key] = i.run_frame[key]
    # SDX S4 (spec §8.3): the moderation-review case section — trusted server
    # structure (case/signal metadata + author case count) plus the wrapped
    # untrusted post bodies. Absent for non-review activations.
    if i.run_frame.get("sdx_review"):
        frame["sdx_review"] = i.run_frame["sdx_review"]
    if i.operator_free_text is not None:
        frame["operator_note"] = wrap_data("operator-note", "frame", i.operator_free_text)
    meta: list[dict[str, object]] = [
        {"order": 1, "name": "instructions", "trusted": True, "tokens": 0},
        {"order": 2, "name": "run_frame", "trusted": True, "tokens": 0},
    ]
    return (
        "# Platform instructions\n"
        f"{i.platform_instructions}\n\n"
        "# Role instructions\n"
        f"{i.role_instructions}\n\n"
        "# Action schema\n"
        f"{i.action_schema}\n\n"
        "# Run frame\n"
        f"{json.dumps(dict(frame), sort_keys=True, ensure_ascii=False)}",
        meta,
    )


def _data_sections(
    i: ContextInputs, budgets: Mapping[str, int]
) -> tuple[str, list[dict[str, object]], list[str]]:
    """§10.1 rows 3–9: server structure + untrusted data (wrapped).

    `budgets` maps section name -> char budget for that section's
    untrusted content. Truncation metadata is recorded per section."""
    parts: list[str] = []
    meta: list[dict[str, object]] = []
    truncation: list[dict[str, object]] = []

    def section(order: int, name: str, body: str, records: list[str]) -> None:
        parts.append(f"## {name}\n{body}" if body else f"## {name}\n(none)")
        meta.append(
            {
                "order": order,
                "name": name,
                "trusted": False,
                "records": records,
                "tokens": estimate_tokens(body),
            }
        )

    # Row 3: assignment + wake reasons (server structure; content untrusted).
    a_body = []
    if i.assignment is not None:
        a_body.append(wrap_data("assignment", "frame", i.assignment))
    for k, reason in enumerate(i.wake_reasons, start=1):
        a_body.append(wrap_data(f"wake-{k}", "frame", reason))
    section(3, "assignment", "\n".join(a_body), [])

    # Row 4: private notes (fallible self-authored data).
    n_body, n_records, n_trunc = _fit_items(
        i.notes,
        budgets.get("notes", 0),
        lambda it: (it.id, it.content),
        "note",
    )
    section(4, "notes", n_body, n_records)
    truncation.extend(n_trunc)

    # Row 5: claims + objections (untrusted peer data).
    c_body = []
    c_records = []
    c_trunc: list[dict[str, object]] = []
    for it in i.claims:
        t, _tr = _truncate_to_chars(it.text, max(1, budgets.get("claims", 0) // max(1, len(i.claims))))
        header = wrap_data("claim", it.id, f"{it.title} [v={it.version} status={it.status}]")
        c_body.append(f"{header}\n{t}")
        c_records.append(f"{it.id}@{it.version}")
        if _tr:
            c_trunc.append({"section": "claims", "id": it.id, "field": "text"})
    for obj in i.objections:
        t, _tr = _truncate_to_chars(obj.text, max(1, budgets.get("claims", 0) // max(1, len(i.objections))))
        c_body.append(wrap_data("objection", obj.id, f"target={obj.target_claim_id} :: {t}"))
        c_records.append(obj.id)
    section(5, "claims", "\n".join(c_body), c_records)
    truncation.extend(c_trunc)

    # Row 6: posts (untrusted peer data).
    p_body, p_records, p_trunc = _fit_items(
        i.posts,
        budgets.get("posts", 0),
        lambda it: (it.id, it.text),
        "post",
        author=lambda it: it.author_role,
        kind=lambda it: it.kind,
    )
    section(6, "posts", p_body, p_records)
    truncation.extend(p_trunc)

    # Row 7: evidence passages (untrusted source data; focus-preserving
    # truncation, §10.4).
    e_body = []
    e_records = []
    e_trunc: list[dict[str, object]] = []
    per = max(1, budgets.get("evidence", 0) // max(1, len(i.passages)))
    for pas in i.passages:
        t, tr = _truncate_passage(pas, per)
        # The ident is the passage ROW id when the loader supplied one: that
        # is the id `CitationRef.passage_id` / `EvidenceRef.passage_id`
        # require, so the model can cite exactly what it was granted. Without
        # it (call sites that never set `id`), fall back to the source
        # version id (the previous rendering).
        ident = pas.id or pas.source_version_id
        e_body.append(f"{wrap_data('passage', ident, t)}")
        e_records.append(ident)
        if tr:
            e_trunc.append({"section": "evidence", "id": ident, "focus_preserved": True})
    section(7, "evidence", "\n".join(e_body), e_records)
    truncation.extend(e_trunc)

    # Row 8: current tool results (untrusted data; RESERVED — never
    # dropped silently; overflow is a hard error, §10.3).
    t_body = []
    t_records = []
    for tr_item in i.tool_results:
        t_body.append(wrap_data(f"tool:{tr_item.tool_name}", tr_item.tool_name, tr_item.result_text))
        t_records.append(tr_item.tool_name)
    tool_text = "\n".join(t_body)
    if estimate_tokens(tool_text) * 4 > max(budgets.get("tools", 0), 0) and i.tool_results:
        raise DomainError(
            ErrorCode.validation_error,
            "tool results do not fit the reserved budget; refuse dispatch",
            details={
                "section": "tools",
                "needed_chars": len(tool_text),
                "budget_chars": budgets.get("tools", 0),
            },
        )
    section(8, "tool_results", tool_text, t_records)

    # Row 9: bounded repair feedback (server validation structure; trusted
    # text — no escaping, unlike the untrusted data rows above). T8.5: filled
    # from the activation's latest rejected submit_synthesis (§18.2 reasons)
    # so the model re-emits informed, not blind.
    if i.repair_feedback is not None:
        section(9, "repair", i.repair_feedback, [])
    meta.append({"order": 9, "name": "repair", "trusted": True, "tokens": 0})
    records_all: list[str] = []
    records_all.extend(n_records)
    records_all.extend(c_records)
    records_all.extend(p_records)
    records_all.extend(e_records)
    records_all.extend(t_records)
    return "\n\n".join(p for p in parts if p), meta, records_all


def _fit_items[T_Item](
    items: Sequence[T_Item],
    budget_chars: int,
    render: Callable[[T_Item], tuple[str, str]],
    label: str,
    *,
    author: Callable[[T_Item], str] | None = None,
    kind: Callable[[T_Item], str] | None = None,
) -> tuple[str, list[str], list[dict[str, object]]]:
    """Fit a list of text items into a char budget, truncating items
    evenly (deterministic). Returns (body, record_ids, truncation)."""
    per = max(1, budget_chars // max(1, len(items)))
    body_parts: list[str] = []
    records: list[str] = []
    trunc: list[dict[str, object]] = []
    for it in items:
        ident, text = render(it)
        t, tr = _truncate_to_chars(text, per)
        attrs = ""
        if author is not None:
            attrs = f" author={author(it)}"
        if kind is not None:
            attrs += f" kind={kind(it)}"
        body_parts.append(wrap_data(label + attrs, ident, t))
        records.append(ident)
        if tr:
            trunc.append({"section": label, "id": ident, "field": "text"})
    return "\n".join(body_parts), records, trunc


def build_context_bundle(
    i: ContextInputs,
    *,
    tested_context_capacity: int,
    max_output_tokens: int,
    safety_margin_tokens: int,
) -> ContextBundleOut:
    """Build the exact rendered request + manifest (§10.1–§10.4).

    Raises ``budget_denied`` when the FIXED content alone cannot fit the
    window, and ``validation_error`` when reserved tool results overflow.
    """
    fixed_text, fixed_meta = _fixed_sections(i)
    fixed_tokens = estimate_tokens(fixed_text)
    available = tested_context_capacity - max_output_tokens - safety_margin_tokens
    if fixed_tokens + max_output_tokens + safety_margin_tokens > tested_context_capacity:
        raise DomainError(
            ErrorCode.budget_denied,
            "fixed context content does not fit the tested window",
            details={
                "fixed_tokens": fixed_tokens,
                "capacity": tested_context_capacity,
                "max_output": max_output_tokens,
                "margin": safety_margin_tokens,
            },
        )
    remaining = max(0, available - fixed_tokens)

    # §10.3 allocation + deterministic reallocation of unused budget.
    # `remaining` is a TOKEN budget (estimate_tokens uses a 4 chars/token
    # ceiling), but the section renderers consume CHARACTER budgets — convert
    # here so allocation and consumption share one unit. The final
    # `token_count + max_output + margin <= capacity` check below stays
    # conservative (it re-estimates the rendered text in tokens).
    _CH_PER_TOK = 4
    budgets = {name: int(ratio * remaining * _CH_PER_TOK) for name, ratio in SECTION_RATIOS.items()}
    # Two passes: sections that under-use their budget give the remainder
    # to the next section in fixed order (tools are never reallocated).
    needs = {
        "notes": sum(len(n.content) for n in i.notes),
        "claims": sum(len(c.text) + len(o.text) for c in i.claims for o in i.objections),
        "posts": sum(len(p.text) for p in i.posts),
        "evidence": sum(len(p.text) for p in i.passages),
    }
    for _ in range(len(_REALLOC_ORDER)):
        for name in _REALLOC_ORDER:
            if budgets[name] < needs[name]:
                continue
            surplus = budgets[name] - needs[name]
            if surplus <= 0:
                continue
            # Give the surplus to the first section still short.
            for other in _REALLOC_ORDER:
                if other == name:
                    continue
                deficit = needs[other] - budgets[other]
                if deficit > 0:
                    give = min(surplus, deficit)
                    budgets[other] += give
                    budgets[name] -= give
                    surplus -= give
                    if surplus == 0:
                        break
                if surplus == 0:
                    break

    data_text, data_meta, record_ids = _data_sections(i, budgets)
    system_text = fixed_text
    user_text = data_text

    messages = [
        {"role": "system", "content": system_text},
        {"role": "user", "content": user_text},
    ]
    token_count = fixed_tokens + estimate_tokens(user_text)
    if token_count + max_output_tokens + safety_margin_tokens > tested_context_capacity:
        # Should not happen (allocation is bounded) — refuse, never
        # silently shrink the safety margin (§10.4).
        raise DomainError(
            ErrorCode.budget_denied,
            "allocation exceeded the tested window",
            details={"input_tokens": token_count, "capacity": tested_context_capacity},
        )

    section_meta = [m for m in fixed_meta] + [m for m in data_meta]
    manifest: dict[str, object] = {
        "renderer_version": RENDERER_VERSION,
        "sections": section_meta,
        "truncation": _truncations_from(data_meta),
        "token": {
            "input": token_count,
            "max_output": max_output_tokens,
            "margin": safety_margin_tokens,
            "capacity": tested_context_capacity,
            "estimated": True,
        },
        "operator_only": {"excluded": [dict(e) for e in i.excluded]},
        "cache_identity": {
            "platform": len(i.platform_instructions),
            "role": len(i.role_instructions),
            "records": len(record_ids),
        },
    }
    content_hash = content_hash_of(messages)
    manifest["content_hash"] = content_hash
    return ContextBundleOut(
        messages=messages,
        manifest=manifest,
        content_hash=content_hash,
        manifest_hash=manifest_hash_of(manifest),
        token_count=token_count,
        token_estimated=True,
        renderer_version=RENDERER_VERSION,
    )


def _truncations_from(meta: Sequence[Mapping[str, object]]) -> list[dict[str, object]]:
    out: list[dict[str, object]] = []
    for m in meta:
        tokens = m.get("tokens", 0)
        # Truncation markers are attached by the section builders via the
        # records list; surface the token budget vs usage for the inspector.
        out.append({"section": m.get("name"), "tokens": tokens})
    return out
