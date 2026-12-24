import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from exp_req_08.leg2_prestage import build_prestage, policy_version_payload, validate  # noqa: E402


def test_prestage_shape_and_frozen_values():
    payload = build_prestage()
    assert payload["room"]["single_seat"] is True
    assert len(payload["room"]["members"]) == 1
    assert payload["room"]["members"][0]["role"] == "investigator"
    assert [pv["arm"] for pv in payload["policy_versions"]] == ["P0", "P1", "P2"]
    assert all(pv["budget"]["ceiling_tokens"] == 5_000_000 for pv in payload["policy_versions"])
    assert all(pv["trigger"]["post_count_gte"] == 12 for pv in payload["policy_versions"])


def test_validate_accepts_prestage():
    assert validate(build_prestage()) == []


def test_validate_rejects_wrong_ceiling():
    payload = build_prestage()
    payload["policy_versions"][0]["budget"]["ceiling_tokens"] = 1_000
    assert validate(payload)


def test_unknown_arm_rejected():
    try:
        policy_version_payload("P9")
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError for unknown arm")
