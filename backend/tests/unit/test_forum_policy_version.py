"""SOC 5.3 / ADR-0076 unit tests: the PURE policy validator.

``soc.validate_policy`` is pure (no DB, no clock, no settings): it starts
from the §4.1 default table, applies the operator's overrides, and enforces
known keys, exact types, nonnegative ints, and the fraction arity rules
(0 < first <= second). Table of cases per the acceptance spec.
"""

from __future__ import annotations

import pytest

from agora.core import social as soc


def test_empty_overrides_returns_full_defaults():
    policy = soc.validate_policy({})
    assert policy == soc.default_policy()
    # A fresh copy — mutating the result must not touch the default table.
    policy["session_max_tokens"] = 1
    assert soc.default_policy()["session_max_tokens"] == 50_000


def test_single_int_override_applied_and_others_default():
    policy = soc.validate_policy({"session_max_tokens": 12345})
    assert policy["session_max_tokens"] == 12345
    # Un-overridden fields keep the §4.1 defaults.
    assert policy["session_max_activations"] == soc.ForumPolicyDefaults.session_max_activations
    assert policy["auto_renew"] is soc.ForumPolicyDefaults.auto_renew


def test_bool_override():
    policy = soc.validate_policy({"auto_renew": True, "sealed_first_stance": True})
    assert policy["auto_renew"] is True
    assert policy["sealed_first_stance"] is True


def test_unknown_key_rejected():
    with pytest.raises(ValueError, match="unknown policy field"):
        soc.validate_policy({"not_a_field": 1})


def test_string_for_int_rejected():
    with pytest.raises(ValueError, match="type mismatch"):
        soc.validate_policy({"session_max_tokens": "12345"})


def test_bool_for_int_rejected():
    # bool is a subclass of int — it must NOT satisfy an int field.
    with pytest.raises(ValueError, match="type mismatch"):
        soc.validate_policy({"session_max_activations": True})


def test_int_for_bool_rejected():
    with pytest.raises(ValueError, match="type mismatch"):
        soc.validate_policy({"auto_renew": 1})


def test_negative_int_rejected():
    with pytest.raises(ValueError, match=r"must be >= 0"):
        soc.validate_policy({"session_max_tokens": -1})
    with pytest.raises(ValueError, match=r"must be >= 0"):
        soc.validate_policy({"ballot_min_participation": -3})


def test_fraction_accepts_list_and_normalizes_to_tuple():
    policy = soc.validate_policy({"ballot_approval_fraction": [3, 4]})
    assert policy["ballot_approval_fraction"] == (3, 4)
    assert isinstance(policy["ballot_approval_fraction"], tuple)


def test_fraction_accepts_tuple():
    policy = soc.validate_policy({"proposal_vote_rationale_chars": (20, 500)})
    assert policy["proposal_vote_rationale_chars"] == (20, 500)


def test_fraction_zero_numerator_rejected():
    with pytest.raises(ValueError, match=r"0 < first <= second"):
        soc.validate_policy({"ballot_approval_fraction": (0, 3)})


def test_fraction_numerator_gt_denominator_rejected():
    with pytest.raises(ValueError, match=r"0 < first <= second"):
        soc.validate_policy({"ballot_approval_fraction": (5, 3)})


def test_fraction_wrong_arity_rejected():
    with pytest.raises(ValueError, match=r"\(int, int\) pair"):
        soc.validate_policy({"ballot_approval_fraction": (2,)})
    with pytest.raises(ValueError, match=r"\(int, int\) pair"):
        soc.validate_policy({"proposal_vote_rationale_chars": (1, 2, 3)})


def test_fraction_bool_element_rejected():
    with pytest.raises(ValueError, match=r"\(int, int\) pair"):
        soc.validate_policy({"ballot_approval_fraction": (True, 3)})


def test_fraction_negative_element_rejected():
    with pytest.raises(ValueError, match=r"\(int, int\) pair"):
        soc.validate_policy({"ballot_approval_fraction": (1, -3)})


def test_rationale_chars_equal_is_allowed():
    # 0 < first <= second — equality is permitted.
    policy = soc.validate_policy({"proposal_vote_rationale_chars": (10, 10)})
    assert policy["proposal_vote_rationale_chars"] == (10, 10)


def test_min_distinct_families_null_and_int_accepted_negative_rejected():
    # Default is null: null is a no-op; a nonnegative int is accepted.
    assert soc.validate_policy({"min_distinct_families": None})["min_distinct_families"] is None
    assert soc.validate_policy({"min_distinct_families": 4})["min_distinct_families"] == 4
    with pytest.raises(ValueError, match="null or a nonnegative int"):
        soc.validate_policy({"min_distinct_families": -1})
    with pytest.raises(ValueError, match="null or a nonnegative int"):
        soc.validate_policy({"min_distinct_families": "4"})


def test_all_fields_overridden_roundtrip():
    d = soc.default_policy()
    overrides = {
        "session_max_tokens": 7,
        "ballot_approval_fraction": [1, 2],
        "min_distinct_families": 2,
    }
    policy = soc.validate_policy(overrides)
    # Full table: 35 fields, defaults preserved + 3 overridden.
    assert set(policy) == set(d)
    assert policy["session_max_tokens"] == 7
    assert policy["ballot_approval_fraction"] == (1, 2)
    assert policy["min_distinct_families"] == 2
    for k, v in d.items():
        if k not in overrides:
            assert policy[k] == v


def test_non_dict_overrides_rejected():
    with pytest.raises(ValueError, match="must be a dict"):
        soc.validate_policy(["session_max_tokens"])  # type: ignore[arg-type]


def test_canonical_policy_sha256_is_deterministic():
    p1 = soc.validate_policy({"session_max_tokens": 12345})
    p2 = soc.validate_policy({"session_max_tokens": 12345})
    sha1 = soc.canonical_policy_sha256(p1)
    sha2 = soc.canonical_policy_sha256(p2)
    assert sha1 == sha2
    assert len(sha1) == 64
    # Different policy -> different hash.
    p3 = soc.validate_policy({"session_max_tokens": 12346})
    assert soc.canonical_policy_sha256(p3) != sha1
