"""ADR-0078 (behavioral-diversity spec v2 §7/§8/§16/§30): the inference-profile
sampling lattice + the honest runtime-capability gate.

Pure, DB-free tests pinning the load-bearing invariants:

* **CFG-002/003 + §3.9** — ``model_settings_for`` emits a lattice field ONLY
  when it is set; a profile with a NULL lattice (every existing profile) maps
  to EXACTLY the pre-lattice 4-key wire payload (byte-identical).
* **CFG-006** — the fingerprint is a stable function of the SET configuration:
  a NULL lattice keeps the pre-lattice byte-identical fingerprint (so a
  profile's §21.5 capability report + dispatch gate keep matching), and a
  set lattice field CHANGES the fingerprint (a new config is distinguishable).
* **Honest classification (§8/§16, never acceptance-based)** — the live probe
  proved :8090 returns HTTP 200 for every nonstandard field, so a control is
  ``forwarded`` (a native sampler we sent) or ``unverified`` (on the wire, no
  evidence it is consumed) — NEVER silently ``verified`` without behavioral
  proof. Template kwargs are never assumed forwarded.
* **Fail-closed gate (§30)** — a profile that REQUIRES a control to be
  verified blocks dispatch (``BLOCKED_RUNTIME_CAPABILITY``) unless a recorded
  verification exists; the default verified set is empty, so a declared
  requirement is never a silent pass; an empty requirement (existing
  profiles) always passes.
"""

from __future__ import annotations

from agora.api.model_profiles import _PROFILE_FIELDS, _fingerprint
from agora.db.models import ModelProfileVersion, OutputMode
from agora.llm.sampling import (
    FORWARDED_NATIVE_CONTROLS,
    classify_sampling_support,
    resolve_dispatch,
)
from agora.runtime.context_loader import model_settings_for

# The 4 keys every profile has ALWAYS sent (pre-lattice). A NULL-lattice
# profile must map to EXACTLY these — byte-identical to pre-ADR-0078.
_LEGACY_KEYS = frozenset({"temperature", "top_p", "max_tokens", "output_mode"})


def _profile(**overrides: object) -> ModelProfileVersion:
    base: dict = {
        "id": "v1",
        "profile_id": "p1",
        "version": "1",
        "endpoint": "http://127.0.0.1:9/v1",
        "model_id": "fake",
        "temperature": 0.4,
        "top_p": 1.0,
        "input_limit": 32_000,
        "output_limit": 2048,
        "output_mode": OutputMode.chat,
        "fingerprint": "fp",
    }
    base.update(overrides)
    return ModelProfileVersion(**base)  # type: ignore[arg-type]


# --- model_settings_for: emit-only-when-set (CFG-002/003, §3.9) -------------


def test_null_lattice_is_byte_identical_to_pre_lattice_payload():
    # Every existing profile has a NULL lattice — its outbound request must be
    # EXACTLY the 4-key shape it always was (spec §3.9: never assert a setting
    # that was not requested).
    s = model_settings_for(_profile())
    assert sorted(s.keys()) == sorted(_LEGACY_KEYS)
    assert s == {"temperature": 0.4, "top_p": 1.0, "max_tokens": 2048, "output_mode": "chat"}


def test_each_lattice_field_is_emitted_only_when_set():
    p = _profile(top_k=40, min_p=0.05, repeat_penalty=1.05, presence_penalty=0.1)
    s = model_settings_for(p)
    assert s["top_k"] == 40
    assert s["min_p"] == 0.05
    assert s["repeat_penalty"] == 1.05
    assert s["presence_penalty"] == 0.1
    # the fields NOT set stay ABSENT (not emitted as None / 0)
    assert "frequency_penalty" not in s
    assert "seed" not in s
    assert "chat_template_kwargs" not in s


def test_template_kwargs_and_seed_are_emitted_when_set():
    p = _profile(seed=7, chat_template_kwargs={"enable_thinking": False, "reasoning_effort": "low"})
    s = model_settings_for(p)
    assert s["seed"] == 7
    assert s["chat_template_kwargs"] == {"enable_thinking": False, "reasoning_effort": "low"}


def test_template_kwargs_dict_is_defensively_copied():
    # The outbound settings must not share a mutable reference with the row.
    p = _profile(chat_template_kwargs={"enable_thinking": True})
    s = model_settings_for(p)
    s["chat_template_kwargs"]["enable_thinking"] = False  # mutate the copy
    assert p.chat_template_kwargs == {"enable_thinking": True}


# --- _fingerprint: stable on the SET config (CFG-006) -----------------------


def _fp_fields(profile: ModelProfileVersion) -> dict:
    # The same field-extraction the create/patch paths pass to _fingerprint
    # (output_mode resolved to its .value; lattice columns as-is).
    fields = {k: getattr(profile, k) for k in _PROFILE_FIELDS}
    fields["output_mode"] = profile.output_mode.value
    return fields


def test_null_lattice_fingerprint_is_byte_identical_to_pre_lattice():
    # The pre-lattice fingerprint hashed the 7 legacy fields. A NULL-lattice
    # profile must hash to EXACTLY that value (its capability report + gate
    # keep matching — CFG-006 / the §21.5 stability contract).
    p = _profile()
    legacy_raw = ":".join(
        f"{k}={getattr(p, k) if k != 'output_mode' else p.output_mode.value}"
        for k in sorted(
            ("endpoint", "model_id", "temperature", "top_p", "input_limit", "output_limit", "output_mode")
        )
    )
    import hashlib

    expected = hashlib.sha256(legacy_raw.encode("utf-8")).hexdigest()[:32]
    assert _fingerprint(_fp_fields(p)) == expected


def test_set_lattice_field_changes_the_fingerprint():
    base = _fingerprint(_fp_fields(_profile()))
    assert _fingerprint(_fp_fields(_profile(top_k=40))) != base
    assert _fingerprint(_fp_fields(_profile(min_p=0.05))) != base
    assert _fingerprint(_fp_fields(_profile(seed=7))) != base
    assert _fingerprint(_fp_fields(_profile(chat_template_kwargs={"enable_thinking": True}))) != base


def test_fingerprint_is_canonical_for_dict_and_list_order():
    # A chat_template_kwargs dict (or required list) must hash the same
    # regardless of key order — the fingerprint is a function of the SET
    # configuration, not its serialization order.
    a = _fingerprint(_fp_fields(_profile(chat_template_kwargs={"a": 1, "b": 2})))
    b = _fingerprint(_fp_fields(_profile(chat_template_kwargs={"b": 2, "a": 1})))
    assert a == b


def test_lattice_fields_are_in_the_fingerprint_field_set():
    for name in (
        "top_k",
        "min_p",
        "repeat_penalty",
        "presence_penalty",
        "frequency_penalty",
        "seed",
        "chat_template_kwargs",
        "required_verified_controls",
    ):
        assert name in _PROFILE_FIELDS, f"lattice field {name} missing from _PROFILE_FIELDS"


# --- classify_sampling_support: honest, never acceptance-based --------------


def test_native_samplers_are_forwarded_not_verified():
    # Sent (forwarded) — but NEVER claimed to affect output without proof.
    st = classify_sampling_support({"temperature": 0.4, "top_p": 0.9, "top_k": 40, "min_p": 0.05})
    assert st["temperature"] == "forwarded"
    assert st["top_p"] == "forwarded"
    assert st["top_k"] == "forwarded"
    assert st["min_p"] == "forwarded"


def test_template_kwargs_default_to_unverified_not_forwarded():
    # A template kwarg we have not confirmed is NEVER assumed forwarded.
    st = classify_sampling_support({"chat_template_kwargs": {"enable_thinking": True}})
    assert st["chat_template_kwargs.enable_thinking"] == "unverified"


def test_template_kwarg_forwarded_only_when_template_declares_it():
    st = classify_sampling_support(
        {"chat_template_kwargs": {"enable_thinking": True}},
        template_support=["enable_thinking"],
    )
    assert st["chat_template_kwargs.enable_thinking"] == "forwarded"


def test_verified_evidence_upgrades_to_verified():
    st = classify_sampling_support({"top_k": 40}, verified=["top_k"])
    assert st["top_k"] == "verified"
    # template kwarg verified by either the bare name or the full dotted name
    st2 = classify_sampling_support(
        {"chat_template_kwargs": {"enable_thinking": True}},
        verified=["chat_template_kwargs.enable_thinking"],
    )
    assert st2["chat_template_kwargs.enable_thinking"] == "verified"


def test_server_rejection_is_unsupported():
    # A live probe that saw the server REJECT the key -> unsupported (never
    # claimed to work).
    st = classify_sampling_support({"top_k": 40, "min_p": 0.05}, server_accepts={"top_k": False})
    assert st["top_k"] == "unsupported"
    assert st["min_p"] == "forwarded"  # not rejected


def test_unset_controls_are_not_classified():
    # A NULL lattice field is not requested -> not classified at all.
    st = classify_sampling_support({"temperature": 0.4})
    assert "top_k" not in st
    assert "min_p" not in st


def test_forwarded_native_set_covers_the_lattice():
    assert {"top_k", "min_p", "repeat_penalty", "presence_penalty", "frequency_penalty", "seed"} <= (
        FORWARDED_NATIVE_CONTROLS
    )


# --- resolve_dispatch: the fail-closed gate (§30) ---------------------------


def test_empty_requirement_always_allowed():
    # Existing profiles (NULL required_verified_controls) never block.
    d = resolve_dispatch({"temperature": 0.4}, required=[])
    assert d.allowed is True
    assert d.blocking == ()
    assert d.machine_reason == ""


def test_required_unverified_control_blocks():
    d = resolve_dispatch({"top_k": 40}, required=["top_k"])
    assert d.allowed is False
    assert d.blocking == ("top_k",)
    assert d.machine_reason.startswith("BLOCKED_RUNTIME_CAPABILITY")


def test_required_verified_control_allows():
    d = resolve_dispatch({"top_k": 40}, required=["top_k"], verified=["top_k"])
    assert d.allowed is True
    assert d.blocking == ()


def test_template_kwarg_requirement_blocks_until_verified():
    st_settings = {"chat_template_kwargs": {"enable_thinking": True}}
    d = resolve_dispatch(st_settings, required=["chat_template_kwargs.enable_thinking"])
    assert d.allowed is False
    d2 = resolve_dispatch(
        st_settings,
        required=["chat_template_kwargs.enable_thinking"],
        verified=["chat_template_kwargs.enable_thinking"],
    )
    assert d2.allowed is True


def test_a_required_control_not_in_the_settings_still_blocks():
    # Failing closed: if a control is required but is not even in the outbound
    # settings (not requested), it is not verified -> block (no silent pass).
    d = resolve_dispatch({"temperature": 0.4}, required=["top_k"])
    assert d.allowed is False
    assert "top_k" in d.blocking


def test_partial_verification_blocks_the_unverified_remainder():
    d = resolve_dispatch(
        {"top_k": 40, "min_p": 0.05},
        required=["top_k", "min_p"],
        verified=["top_k"],
    )
    assert d.allowed is False
    assert d.blocking == ("min_p",)
