"""§21.5 T8.6: production APPLIES the validated output mode.

The capability probe SELECTS a constrained output mode (json_schema /
json_object / prompted), but until T8.6 the dispatch path never read
``selected_mode`` — every request went out as unconstrained ``prompted``.
These tests pin the production seam:

* ``mode_response_format`` — the SINGLE source of the mode->envelope mapping
  (probe request builder AND production both call it, so they can't drift).
* ``_model_settings_with_mode`` — the dispatch-side application: it starts
  from the profile's §6.2 sampling settings and adds the validated
  ``response_format`` (or leaves them unchanged for ``prompted``/``None``).
"""

from agora.llm.capability_tests import MODE_ORDER, mode_response_format
from agora.runtime.workflow import _model_settings_with_mode

# --- mode_response_format (single-source mapping) -------------------------


def test_json_schema_maps_to_grammar_envelope():
    env = mode_response_format("json_schema")
    assert env is not None  # narrowing + assert (json_schema is selectable)
    assert env["type"] == "json_schema"
    assert env["json_schema"]["name"] == "action_batch"
    assert env["json_schema"]["strict"] is True
    # The discriminated-union schema is embedded (this is exactly what the
    # llama.cpp grammar converter fails to parse on this server — hence the
    # probe reports it unsupported and falls through to json_object).
    assert env["json_schema"]["schema"]["title"] == "ActionBatch"
    assert "discriminator" in env["json_schema"]["schema"]["properties"]["actions"]["items"]


def test_json_object_maps_to_json_mode_envelope():
    assert mode_response_format("json_object") == {"type": "json_object"}


def test_prompted_maps_to_none():
    # prompt-constrained: the schema is in the system prompt; no native field.
    assert mode_response_format("prompted") is None


def test_mode_order_is_production_aligned():
    # Selectable order: strongest content-path mode first. tool_call is
    # deliberately EXCLUDED — the production gateway parses the batch from
    # `content`, never `tool_calls`, so it could not apply a tool_call
    # selection without a separate parse path (§21.5 fidelity: never select
    # a mode the dispatch path cannot apply).
    assert MODE_ORDER == ("json_schema", "json_object", "prompted")
    assert "tool_call" not in MODE_ORDER


# --- _model_settings_with_mode (production application) --------------------


def test_json_object_adds_response_format_preserving_sampling():
    base = {"temperature": 0.3, "top_p": 0.9, "output_mode": "chat", "top_k": 40}
    out = _model_settings_with_mode(base, "json_object")
    assert out["response_format"] == {"type": "json_object"}
    # §6.2 sampling settings preserved verbatim.
    assert out["temperature"] == 0.3
    assert out["top_p"] == 0.9
    assert out["output_mode"] == "chat"


def test_json_schema_adds_grammar_envelope():
    out = _model_settings_with_mode({}, "json_schema")
    assert out["response_format"]["type"] == "json_schema"
    assert out["response_format"]["json_schema"]["name"] == "action_batch"


def test_prompted_leaves_settings_unchanged():
    base = {"temperature": 0.3}
    assert _model_settings_with_mode(base, "prompted") == base


def test_none_selected_mode_leaves_settings_unchanged():
    # No usable capability report — the §21.5 gate closes dispatch anyway;
    # the settings path must be a no-op (today's unconstrained behavior).
    base = {"temperature": 0.3}
    assert _model_settings_with_mode(base, None) == base


def test_helper_does_not_mutate_the_base_settings_dict():
    base = {"temperature": 0.3}
    _model_settings_with_mode(base, "json_object")
    assert "response_format" not in base
