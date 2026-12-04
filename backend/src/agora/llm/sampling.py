"""Sampling-control support classification (behavioral-diversity spec v2 §8/§16/§30, ADR-0078).

The spec is emphatic (and the live llama.cpp probe confirms): **accepting a
key does not establish that it affects the model.** A llama.cpp
OpenAI-compatible server returns HTTP 200 for ``top_k``/``min_p``/penalties/
``chat_template_kwargs`` even when a given template does not consume them. So
the capability gate **cannot be acceptance-based**; it must classify each
requested control honestly and fail closed.

Four mutually-exclusive, honest statuses per requested control:

* ``unsupported`` — the runtime rejects the key (probe 400/422) or the
  installed template does not recognize the kwarg. Never claimed to work.
* ``verified``     — behavioral evidence exists that the control affects
  output (operator-recorded probe / rendered-prompt confirmation).
* ``forwarded``    — the control is a recognized native sampler the runtime
  forwards to the wire (llama.cpp contract), OR a template kwarg the template
  declares it consumes. Asserted SENT, NOT asserted to have changed output.
* ``unverified``   — on the wire but no evidence it is consumed / affects
  output (the default for any template kwarg we have not confirmed).

``required_verified_controls`` on a profile is the fail-closed gate: a profile
that REQUIRES a control to be ``verified`` blocks dispatch
(``BLOCKED_RUNTIME_CAPABILITY``) unless that control's status is ``verified``.
With the default (empty) verified set, ANY declared requirement blocks —
nothing is ever claimed working without proof. Profiles with no requirement
(empty/NULL) pass, so existing profiles are unaffected (CFG-004/005).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

#: The four honest statuses (spec §34 records one per control).
SUPPORTED = "verified"
FORWARDED = "forwarded"
UNVERIFIED = "unverified"
UNSUPPORTED = "unsupported"

#: Native sampling keys the llama.cpp OpenAI-compatible server forwards as
#: top-level request fields. ``temperature``/``top_p``/``max_tokens`` are the
#: contract Agora already sends; the rest are the §7 lattice additions. Being
#: here means "forwarded" (sent) by default — NOT "verified" (affects output).
FORWARDED_NATIVE_CONTROLS: frozenset[str] = frozenset(
    {
        "temperature",
        "top_p",
        "max_tokens",
        "top_k",
        "min_p",
        "repeat_penalty",
        "presence_penalty",
        "frequency_penalty",
        "seed",
    }
)

#: A template kwarg that is present in the request but whose status depends on
#: the installed template — classified per-key from ``template_support`` /
#: ``verified`` / ``server_accepts`` (never assumed forwarded).
CHAT_TEMPLATE_KWARGS = "chat_template_kwargs"


def _requested_template_kwargs(settings: dict[str, Any]) -> dict[str, Any]:
    val = settings.get(CHAT_TEMPLATE_KWARGS)
    return val if isinstance(val, dict) else {}


def classify_sampling_support(
    settings: dict[str, Any],
    *,
    verified: Iterable[str] = (),
    template_support: Iterable[str] = (),
    server_accepts: dict[str, bool] | None = None,
) -> dict[str, str]:
    """Classify every requested sampling control into one honest status.

    ``settings`` is the EFFECTIVE (outbound) request settings. ``verified`` is
    the set of control names with recorded behavioral evidence (default empty).
    ``template_support`` is the set of template kwargs the installed template
    declares it consumes. ``server_accepts`` maps a top-level key to whether a
    live probe saw the server accept it (``False`` -> ``unsupported``); ``None``
    (no probe) leaves native samplers at their contract default (``forwarded``)
    and template kwargs at ``unverified``.
    """
    verified_set = frozenset(verified)
    template_set = frozenset(template_support)
    accepts = server_accepts  # None = no probe evidence

    status: dict[str, str] = {}

    # Native top-level samplers (temperature/top_p/max_tokens + lattice).
    for key, val in settings.items():
        if key == CHAT_TEMPLATE_KWARGS:
            continue
        if val is None:
            continue  # not set -> not requested -> not classified
        if key in verified_set:
            status[key] = SUPPORTED
        elif accepts is not None and accepts.get(key) is False:
            status[key] = UNSUPPORTED
        elif key in FORWARDED_NATIVE_CONTROLS:
            status[key] = FORWARDED
        else:
            # A top-level key we do not recognize as a native sampler: sent, but
            # no evidence the runtime honors it.
            status[key] = UNVERIFIED

    # Template kwargs: a separate, template-dependent control class. Never
    # assumed forwarded — each is verified / forwarded(template-consumed) /
    # unverified / unsupported depending on the recorded evidence.
    for kname in _requested_template_kwargs(settings):
        full = f"{CHAT_TEMPLATE_KWARGS}.{kname}"
        if kname in verified_set or full in verified_set:
            status[full] = SUPPORTED
        elif accepts is not None and accepts.get(full) is False:
            status[full] = UNSUPPORTED
        elif kname in template_set or full in template_set:
            status[full] = FORWARDED
        else:
            status[full] = UNVERIFIED

    return status


@dataclass(frozen=True)
class DispatchDecision:
    """The fail-closed sampling-control gate outcome for one dispatch.

    ``allowed`` is True iff every name in ``required`` is classified
    ``verified``. ``blocking`` lists the required controls that are NOT
    verified (the fail-closed reason). ``status`` is the full per-control
    classification for recording / telemetry (spec §34).
    """

    allowed: bool
    blocking: tuple[str, ...] = field(default=())
    status: dict[str, str] = field(default_factory=dict)

    @property
    def machine_reason(self) -> str:
        if self.allowed:
            return ""
        return f"BLOCKED_RUNTIME_CAPABILITY: unverified required control(s): {', '.join(self.blocking)}"


def resolve_dispatch(
    settings: dict[str, Any],
    required: Iterable[str],
    *,
    verified: Iterable[str] = (),
    template_support: Iterable[str] = (),
    server_accepts: dict[str, bool] | None = None,
) -> DispatchDecision:
    """Fail-closed gate: allow dispatch only if every REQUIRED control is
    behaviorally ``verified``.

    A profile with an empty ``required`` list (existing profiles — NULL
    ``required_verified_controls``) always passes, so this is a no-op for them
    (CFG-004). A profile that requires e.g. ``chat_template_kwargs.enable_thinking``
    to be verified blocks until the operator records that evidence — with the
    default empty ``verified`` set it ALWAYS blocks, so a required control can
    never be a silent pass (CFG-005, spec §30).
    """
    required_list = [r for r in (required or ())]
    status = classify_sampling_support(
        settings,
        verified=verified,
        template_support=template_support,
        server_accepts=server_accepts,
    )
    blocking = tuple(r for r in required_list if status.get(r) != SUPPORTED)
    return DispatchDecision(allowed=not blocking, blocking=blocking, status=status)


# ---------------------------------------------------------------------------
# ADR-0079: verification-record → verified-set resolution (lane/model transfer).
#
# A control is only "verified" for a profile version when a stored record
# (1) has verdict `verified`, (2) is keyed to that version, and (3) was
# measured on the SAME lane + model the version dispatches to. Effect is a
# property of the served endpoint + model, not of the field name — a top_k
# A/B on :8092 proves nothing about :8090. These helpers are the single
# tested source of that rule, shared by the API (lane_match display) and the
# workflow gate (verified-set construction).
# ---------------------------------------------------------------------------


def normalize_lane(url: str) -> str:
    """Canonical lane form for transfer comparison: scheme+host+port, no
    credentials, no path, no trailing slash, lowercase. ``http://H:1/v1`` and
    ``http://H:1`` are the SAME lane (the path is the operator's choice of
    OpenAI-compat mount, not a different endpoint)."""
    url = (url or "").strip()
    if "://" in url:
        scheme, _, rest = url.partition("://")
    else:
        scheme, _, rest = "http", "://", url
    rest = rest.split("@")[-1]  # strip credentials
    hostport = rest.split("/", 1)[0].lower().rstrip("/")
    return f"{scheme.lower()}://{hostport}"


def lane_matches(record_lane: str, target_endpoint: str) -> bool:
    return bool(target_endpoint) and normalize_lane(record_lane) == normalize_lane(target_endpoint)


def model_matches(record_model: str, target_model: str) -> bool:
    return bool(target_model) and (record_model or "").strip().lower() == (target_model or "").strip().lower()


def record_opens_gate(
    record: dict[str, Any],
    *,
    profile_version_id: str,
    target_endpoint: str,
    target_model: str,
) -> bool:
    """True iff this stored verification record contributes to the given
    version's verified-set: verdict is `verified`, keyed to the version, and
    measured on a lane/model matching the version's dispatch target."""
    if record.get("verdict") != "verified":
        return False
    if record.get("profile_version_id") != profile_version_id:
        return False
    if not lane_matches(record.get("lane", ""), target_endpoint):
        return False
    return model_matches(record.get("model", ""), target_model)


def verified_controls_from_records(
    records: Iterable[dict[str, Any]],
    *,
    profile_version_id: str,
    target_endpoint: str,
    target_model: str,
) -> frozenset[str]:
    """The set of control names verified FOR this version on this lane/model
    (the ``verified`` input for :func:`resolve_dispatch`). Empty when no
    record qualifies — the ADR-0078 fail-closed default, preserved."""
    return frozenset(
        r["control"]
        for r in records
        if record_opens_gate(
            r,
            profile_version_id=profile_version_id,
            target_endpoint=target_endpoint,
            target_model=target_model,
        )
    )
