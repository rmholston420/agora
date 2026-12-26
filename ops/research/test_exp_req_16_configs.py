"""Tests for the EXP REQ 16 compute-matched config definitions."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from exp_req_16_configs import CONFIGS, extra_argv_for  # noqa: E402
from exp_req_16_multiconfig import CONFIGS as MULTICONFIG_CONFIGS  # noqa: E402


def test_three_configs_in_order():
    assert CONFIGS == ("config_a", "config_b", "config_c")


def test_multiconfig_shares_config_identity():
    assert MULTICONFIG_CONFIGS is CONFIGS


def test_config_a_is_profile_default():
    assert extra_argv_for("config_a") == ()


def test_reasoning_axis_only():
    assert extra_argv_for("config_b") == ("--reasoning", "high")
    assert extra_argv_for("config_c") == ("--reasoning", "low")


def test_unknown_config_fails_closed():
    import pytest

    with pytest.raises(ValueError, match="unknown EXP REQ 16 config"):
        extra_argv_for("config_d")
